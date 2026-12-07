"""Run the Label Research Agent on the work queue: read each (analog, field) still to do and append unapproved
evidence rows to data/reference/analog_evidence.csv for review.

Usage: python -m analog_finder.research [--scenario torevia] [--analogs ID ...] [--fields F ...] [--limit N]
                                        [--redo] [--dry-run] [--source-url URL] [--max-cost USD]

Without GEMINI_API_KEY the model is FakeLLM, so nothing is written (a dry run). A run report goes to
data/raw/research/runs/<timestamp>.csv, with each analog's cost and the run's. --max-cost stops before the next analog
once the run has cost that much (one analog can go past it).

Each analog's rows, report lines and logs are written as soon as it's read, so a run that stops keeps what it read,
and the next run picks up the rest (written items wait for review, so the queue skips them). A reader that fails is
reported as `failed` and the run goes on; Gemini refusing twice with 429 (quota used up) stops the run.

Spec: analog_finder/docs/components/extract.md
"""
import argparse
import csv
import sys
from datetime import datetime, timezone

import pandas as pd

from analog_finder import io, llm as llm_mod
from analog_finder.research import extract, queue, verify
from analog_finder.research.sources import default_gate
from pipeline.common import RAW

LABEL_FIELDS = ("line_of_therapy", "dosing_frequency")
REPORT_COLS = ["analog_id", "field", "outcome", "reason", "detail"]


def _quarter_start(q):
    """'2011Q1' -> '2011-01-01'."""
    q = str(q)
    return f"{q[:4]}-{(int(q[-1]) - 1) * 3 + 1:02d}-01" if len(q) == 6 and q[4] == "Q" else ""


def analogs_for(ids, tables, approved, orig):
    """extract.Analog for each id, from analogs.csv, analog_features and approved launch dates."""
    a = tables["analogs"].set_index("analog_id")
    f = tables["analog_features"].set_index("analog_id")
    out = {}
    for i in ids:
        launch = ""
        if approved is not None and i in approved.index and isinstance(approved.loc[i, "launch_date"], str):
            d = approved.loc[i, "launch_date"].strip()
            launch = d if len(d) == 10 else f"{d[:7]}-01" if len(d) >= 7 else ""
        launch = launch or _quarter_start(f.loc[i, "launch_quarter"]) or str(a.loc[i, "approval date"])[:10]
        out[i] = extract.Analog(i, str(a.loc[i, "brand name"]), str(orig.get(i, "")), str(a.loc[i, "indication"]),
                                str(a.loc[i, "approval date"])[:10], launch)
    return out


def existing_keys(evidence):
    return set(zip(evidence.analog_id, evidence.field, evidence.value, evidence.quote))


def spent(llm):
    """USD the model has cost so far (0 for a stand-in without usage records)."""
    return getattr(llm, "cost", 0) or 0


def cost_row(analog_id, usage):
    """A run-report row with the cost and use of these calls."""
    usd = sum(u.cost_usd or 0 for u in usage)
    tokens = sum(u.input_tokens + u.cached_tokens + u.tool_tokens for u in usage)
    out = sum(u.output_tokens + u.thinking_tokens for u in usage)
    queries = sum(u.search_queries for u in usage)
    return [analog_id, "", "cost", f"{usd:.4f} USD",
            f"{len(usage)} calls, {tokens} tokens in, {out} out (incl. thinking), {queries} search queries"]


def run(items, analogs, gate, llm, fda=None, source_url=None, existing=frozenset(), generic_entry=None,
        max_cost=None, cache_dir=None, logs=None, search_cache_dir=None, on_analog=None, progress=None):
    """Read every queue item; returns (rows to write, report rows). Label fields share one model call per analog.

    max_cost: stop before the next analog once the model has cost this much (USD); the items left are reported as
    not read. Each analog's cost is a report row (outcome `cost`), and so is the run's (analog_id `(run)`).
    logs: a dict that gains the competitor reader's logs, `competitors` (every name) and `searches` (queries and
    links, never fetched). cache_dir: where label checks are cached; search_cache_dir: where search answers are.
    on_analog(rows, report, logs): called with each analog's part as soon as it's read (and last with the run's
    cost row), so the caller can write it then. A reader that raises is reported `failed` and the run goes on;
    llm.QuotaExhausted stops it (the items left are `not read`). progress: called with a line of text as each analog
    starts and after each step of the competitor reader."""
    rows, report = [], []
    usage = getattr(llm, "usage", None)
    stop = None  # why the run stopped early: (reason, detail)
    for analog_id, group in items.groupby("analog_id", sort=False):
        if stop is None and max_cost is not None and spent(llm) >= max_cost:
            stop = ("--max-cost reached", f"{spent(llm):.4f} of {max_cost} USD spent")
        if stop:
            part = [[analog_id, f, "not read", *stop] for f in group.field]
            report += part
            if on_analog:
                on_analog([], part, {})
            continue
        start = len(usage) if usage is not None else 0
        a, fields = analogs[analog_id], list(group.field)
        if progress:
            progress(f"[{analog_id}] reading {', '.join(fields)}")
        results, part_rows, part = [], [], []
        label = [f for f in fields if f in LABEL_FIELDS]
        readers = []
        if label:
            readers.append((label, lambda: extract.read_label(a, gate, llm, label)))
        if "launch_date" in fields:
            readers.append((["launch_date"], lambda: extract.read_launch_date(a, gate, llm, source_url)))
        if "n_competitors_at_launch" in fields:
            fda = fda or verify.DrugsFDA()
            readers.append((["n_competitors_at_launch"], lambda: extract.read_competitors(
                a, gate, llm, fda, generic_entry, cache_dir, search_cache_dir=search_cache_dir, progress=progress)))
        for read_fields, read in readers:
            if stop:
                part += [[analog_id, f, "not read", *stop] for f in read_fields]
                continue
            try:
                results.append(read())
            except llm_mod.QuotaExhausted as e:
                stop = ("Gemini quota used up", str(e))
                part += [[analog_id, f, "not read", *stop] for f in read_fields]
            except Exception as e:  # one analog's error doesn't end the run
                part += [[analog_id, f, "failed", type(e).__name__, str(e)[:300]] for f in read_fields]
        part_logs = {"competitors": [], "searches": []}
        for res in results:
            part_logs["competitors"] += res.log
            part_logs["searches"] += res.searches
            for r in res.rows:
                if (r["analog_id"], r["field"], r["value"], r["quote"]) in existing:
                    part.append([analog_id, r["field"], "skipped", "same value and quote already in the file", ""])
                    continue
                part_rows.append(r)
                part.append([analog_id, r["field"], "written", r["quote_check"], r["notes"]])
            part += [[analog_id, f, "skipped", why, detail] for f, why, detail in res.skipped]
        if usage is not None:
            part.append(cost_row(analog_id, usage[start:]))
        rows += part_rows
        report += part
        if logs is not None:
            for k, v in part_logs.items():
                logs.setdefault(k, []).extend(v)
        if on_analog:
            on_analog(part_rows, part, part_logs)
    if usage is not None:
        report.append(cost_row("(run)", usage))
        if on_analog:
            on_analog([], [report[-1]], {})
    return rows, report


LOG_COLS = {"competitors": extract.COMPETITOR_LOG_COLS, "searches": extract.SEARCH_LOG_COLS}


def write_report(report, out_dir=None, logs=None, path=None):
    """Append report rows to the run report, <timestamp>.csv (a new one when `path` is None), and each non-empty log
    next to it (<timestamp>-competitors.csv, <timestamp>-searches.csv); headers on first write. Returns the path."""
    if path is None:
        out_dir = out_dir or RAW / "research" / "runs"
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.csv"
    _append_csv(path, REPORT_COLS, report)
    for name, entries in (logs or {}).items():
        if entries:
            _append_csv(path.with_name(f"{path.stem}-{name}.csv"), LOG_COLS[name], entries)
    return path


def _append_csv(path, cols, entries):
    new = not path.exists()
    with path.open("a", newline="") as fh:
        if entries and isinstance(entries[0], dict):
            w = csv.DictWriter(fh, cols, extrasaction="ignore")
            if new:
                w.writeheader()
        else:
            w = csv.writer(fh)
            if new:
                w.writerow(cols)
        w.writerows(entries)


def main(argv=None, out=sys.stdout, gate=None, llm=None, fda=None, evidence_path=None):
    ap = argparse.ArgumentParser(prog="python -m analog_finder.research", description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="torevia", help="sets the queue order (default torevia)")
    ap.add_argument("--analogs", nargs="+", metavar="ANALOG_ID")
    ap.add_argument("--fields", nargs="+", choices=queue.FIELDS)
    ap.add_argument("--limit", type=int, default=5, help="analogs to read this run (default 5; 0 = all)")
    ap.add_argument("--redo", action="store_true", help="also read items already waiting for review")
    ap.add_argument("--dry-run", action="store_true", help="print the rows, write nothing")
    ap.add_argument("--source-url", help="launch date from this page (one analog; an approved source)")
    ap.add_argument("--max-cost", type=float, metavar="USD",
                    help="stop before the next analog once the run has cost this much (prices: config/llm_prices.yaml)")
    args = ap.parse_args(argv)
    if args.source_url and (not args.analogs or len(args.analogs) != 1):
        ap.error("--source-url needs exactly one --analogs")
    if args.max_cost is not None and args.max_cost <= 0:
        ap.error("--max-cost must be more than 0")

    cfg = io.load_config(args.scenario)
    evidence_path = evidence_path or cfg["paths"]["reference"] / "analog_evidence.csv"
    q = queue.for_scenario(args.scenario, fields=args.fields, analogs=args.analogs)
    if args.source_url:
        q = q[q.field == "launch_date"]
    if not args.redo:
        q = q[q.status == "todo"]
    if args.limit:
        q = q[q.analog_id.isin(q.analog_id.drop_duplicates().head(args.limit))]
    if q.empty:
        print("Nothing to read (every item asked for is approved or waiting for review; --redo reads those too).",
              file=out)
        return [], []

    llm = llm or llm_mod.get_llm()
    if args.max_cost is not None and llm.name != "fake" and not getattr(llm, "priced", False):
        ap.error(f"--max-cost: no price for {llm.name} in analog_finder/config/llm_prices.yaml")
    dry = args.dry_run or llm.name == "fake"
    tables = io.load_tables(cfg["paths"]["processed"], ["analogs", "analog_features"])
    evidence = io.load_evidence(cfg["paths"]["reference"])
    analogs = analogs_for(q.analog_id.unique(), tables,
                          io.load_approved_evidence(cfg["paths"]["reference"]),
                          q.drop_duplicates("analog_id").set_index("analog_id").orig_application)
    generic = None
    if "n_competitors_at_launch" in set(q.field):
        fda = fda or verify.DrugsFDA()
        generic = verify.GenericEntry(tables["analogs"], fda, verify.MedicaidGenerics())
    print(f"{len(q)} item(s) for {q.analog_id.nunique()} analog(s); model {llm.name}", file=out)
    report_path = None

    def mark(report):
        return [[a, f, "not written (dry run)" if o == "written" else o, why, d] for a, f, o, why, d in report]

    def on_analog(part_rows, part, part_logs):  # written as soon as each analog is read
        nonlocal report_path
        if dry:
            part = mark(part)
        elif part_rows:
            extract.append_rows(part_rows, evidence_path)
        for r in part:
            print("  " + "  ".join(str(x) for x in r if x != ""), file=out, flush=True)
        report_path = write_report(part, logs=part_logs, path=report_path)

    rows, report = run(q, analogs, gate or default_gate(), llm, fda, args.source_url, existing_keys(evidence),
                       generic, args.max_cost, cfg["paths"]["cache"] / "competitor_labels", None,
                       cfg["paths"]["cache"] / "competitor_searches", on_analog,
                       lambda msg: print(f"  {msg}", file=out, flush=True))
    if dry:
        report = mark(report)
        why = "no GEMINI_API_KEY, so the model is FakeLLM" if llm.name == "fake" else "--dry-run"
        print(f"Nothing written ({why}).", file=out)
    elif rows:
        print(f"Appended {len(rows)} row(s) to {evidence_path} (approved=false). Review them, then run "
              "`python -m pipeline.labels --check`.", file=out)
    if hasattr(llm, "usage"):
        cap = f" (cap {args.max_cost:.2f} USD)" if args.max_cost is not None else ""
        price = "" if getattr(llm, "priced", False) or llm.name == "fake" else ", no price in llm_prices.yaml"
        print(f"Run cost: {spent(llm):.4f} USD{cap}{price}", file=out)
    print(f"Run report: {report_path}", file=out)
    return rows, report


if __name__ == "__main__":
    main()
