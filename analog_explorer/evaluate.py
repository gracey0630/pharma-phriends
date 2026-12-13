"""Evaluation harness: does the finder predict a held-out launch better than a "typical drug" guess? (plan step 8)

Leave one out: each usable analog with all of Q0-Q12 becomes the target, the finder picks 5 analogs from the rest of
its route group (filters -> embed -> score -> auto-confirm the top 5 -> weighted curve), and the error is the mean
absolute gap between the predicted and actual share of peak over Q0-Q12. Lower is better.

Methods: the hybrid score with each embedder asked for (TF-IDF, RxBERT; scoring.yaml weights), and structured only
(text weight 0). With two embedders, the table also gives the paired difference of each from the config default.
Baselines (no matching), from the other usable analogs in the same route group: the all-analog median and the ATC 4
class median (at least 3 others in the class, else the all-analog median).

Usage: python -m analog_explorer.evaluate [--embedders tfidf rxbert] [--analogs ID ...] [--out CSV]

Spec: analog_explorer/docs/components/evaluate.md
"""
import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from analog_explorer import io
from analog_explorer.finder import curve, embed, filters, loop, rerank, score
from analog_explorer.finder.target import Target
from pipeline.checks import usable

QUARTERS = list(range(0, 13))  # Q0-Q12, the first 3 years
MIN_CLASS = 3  # others in the ATC 4 class needed for a class median (as in the EDA)
EMBEDDER_NAMES = {"tfidf": "TF-IDF", "rxbert": "RxBERT"}
EVIDENCE_SUFFIX = "_evidence"  # a method that also matches on approved label reads (step 15)
BASELINES = ["atc4_median", "all_analog_median"]
LABELS = {"structured_only": "Structured only (ATC class)", "atc4_median": "ATC 4 median (baseline)",
          "all_analog_median": "All-analog median (baseline)",
          **{f"{e}_hybrid": f"{n} hybrid" for e, n in EMBEDDER_NAMES.items()},
          **{f"{e}_hybrid{EVIDENCE_SUFFIX}": f"{n} hybrid + label reads" for e, n in EMBEDDER_NAMES.items()}}
REFERENCE = "all_analog_median"
EDA_BASELINE = 0.18
ADOPT_MARGIN = 0.01  # a new default must improve the median error by at least this, interval excluding 0 (spec)


# --- inputs -----------------------------------------------------------------------------------------------

def actual_curves(tables):
    """Share of peak, one row per usable analog, one column per quarter Q0-Q12 (NaN where provisional or missing)."""
    f = tables["analog_features"]
    ids = f.analog_id[usable(f)]
    lc = tables["launch_curves"]
    lc = lc[lc.analog_id.isin(ids) & ~lc.provisional.astype(bool) & lc.q_since_launch.isin(QUARTERS)]
    return lc.pivot(index="analog_id", columns="q_since_launch", values="share_of_peak").reindex(
        index=pd.Index(sorted(ids), name="analog_id"), columns=QUARTERS)


def held_out_ids(actual):
    """The analogs evaluated: usable, with a value in every quarter Q0-Q12."""
    return list(actual.index[actual.notna().all(axis=1)])


def _first(label):
    return filters.codes(label).split("; ")[0] if isinstance(label, str) else ""


READ_FIELDS = {"line_of_therapy": "line_of_therapy", "dosing_frequency": "dosing_frequency",
               "n_competitors": "n_competitors_at_launch"}  # Target attribute -> evidence field (the scored reads)


def own_reads(analog_id, evidence):
    """{Target attribute: value} from the analog's own approved reads (line of therapy, dosing, # competitors at
    launch): what a forecaster knows at launch from the label and the market. Empty without evidence."""
    if evidence is None or analog_id not in evidence.index:
        return {}
    row, out = evidence.loc[analog_id], {}
    for attr, field in READ_FIELDS.items():
        v = row.get(field)
        if isinstance(v, str) and v.strip():
            if attr == "n_competitors":
                try:
                    out[attr] = float(v)
                except ValueError:
                    continue
            else:
                out[attr] = v.strip()
    return out


def target_for(analog_id, tables, evidence=None):
    """A Target built from an analog's own data: indication text, first ATC 4 code (ATC 3 and area derived from it),
    route group, dosage form, and with `evidence` its own approved reads (own_reads). Built directly: the scenario
    check would reject an analog with no ATC."""
    f = tables["analog_features"].set_index("analog_id").loc[analog_id]
    a = tables["analogs"].set_index("analog_id").loc[analog_id]
    name = tables["candidate_pool"].set_index("analog_id").brand_name.get(analog_id, analog_id)
    atc4 = _first(f.class_narrow)
    atc3 = atc4[:4] if atc4 else _first(f.class_broad)
    area = atc4[:1] if atc4 else _first(f.therapeutic_area)[:1]
    text = lambda v: "" if pd.isna(v) else str(v).strip()  # noqa: E731
    return Target(name=text(name), indication_text=text(a["indication"]), atc4=atc4, atc3=atc3, area=area,
                  route_group=f.route_group, dosage_form=text(a["dosage form"]), **own_reads(analog_id, evidence))


# --- predictions ------------------------------------------------------------------------------------------

def mean_abs_error(actual, predicted):
    """Mean absolute gap over the quarters both have (the EDA's measure)."""
    gap = np.abs(np.asarray(actual, float) - np.asarray(predicted, float))
    return float(np.nanmean(gap)) if np.isfinite(gap).any() else np.nan


def baselines(analog_id, actual, features):
    """{all_analog_median, atc4_median} predictions (Series over Q0-Q12) from the other usable analogs in the same
    route group, plus whether the ATC 4 median fell back to the all-analog median."""
    f = features.set_index("analog_id")
    route = f.route_group
    others = actual.index[(actual.index != analog_id) & (actual.index.map(route) == route[analog_id])]
    overall = actual.loc[others].median()
    atc4 = _first(f.class_narrow[analog_id])
    same = [a for a in others if atc4 and _first(f.class_narrow[a]) == atc4]
    fallback = len(same) < MIN_CLASS
    return {"all_analog_median": overall,
            "atc4_median": overall if fallback else actual.loc[same].median()}, fallback


def methods(embedders, evidence=False):
    """The finder's methods; with evidence, each hybrid again with label reads (`<e>_hybrid_evidence`)."""
    return ([f"{e}_hybrid" for e in embedders] + ["structured_only"]
            + ([f"{e}_hybrid{EVIDENCE_SUFFIX}" for e in embedders] if evidence else []))


def method_weights(weights, embedders=("tfidf",)):
    """{method: (embedder, weights)}. Structured only ignores the text, so it uses the first embedder's run."""
    out = {f"{e}_hybrid": (e, dict(weights)) for e in embedders}
    out["structured_only"] = (embedders[0], {**weights, "text": 0.0})
    return out


def finder_predictions(analog_id, tables, cfg, embedders=("tfidf",), cache=None, embedder_objects=None,
                       evidence=None):
    """{method: (prediction over Q0-Q12 or None, top 5 analog_ids)}. None when the method has nothing to rank on
    (structured only for a target with no ATC class). cache: an EmbeddingCache, so a fixed model (RxBERT) encodes
    each text once across all holdouts. embedder_objects: {name: embedder}, reused across holdouts.
    evidence: approved reads (io.load_approved_evidence); given, each hybrid runs again with them on both sides, the
    held-out target's own reads included (`<e>_hybrid_evidence`), as the finder does with use_evidence on."""
    target = target_for(analog_id, tables)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # "fewer than 2 x top_k candidates" is expected for small pools
        cands = filters.candidates(tables, target, cfg["filters"], holdout=analog_id, top_k=cfg["top_k"])
    objects = embedder_objects or {}
    runs = {method: (e, weights, target, None, False) for method, (e, weights) in
            method_weights(cfg["weights"], embedders).items()}
    if evidence is not None:
        with_reads = target_for(analog_id, tables, evidence)
        runs.update({f"{e}_hybrid{EVIDENCE_SUFFIX}": (e, dict(cfg["weights"]), with_reads, evidence, True)
                     for e in embedders})
    embs, out = {}, {}
    for method, (e, weights, tgt, ev, use_ev) in runs.items():
        if (e, use_ev) not in embs:
            embs[e, use_ev] = embed.embed(cands, ev, tgt, tables["analog_features"],
                                          objects.get(e) or embed.get_embedder(e, cfg), cache, use_evidence=use_ev)
        s = rerank.rerank(score.score(cands, embs[e, use_ev], ev, tgt, weights, use_evidence=use_ev), tgt, cands)
        queue = loop.CandidateQueue(s, "evaluate", top_k=cfg["top_k"])
        queue.auto_confirm()
        top = queue.confirmed
        if s.set_index("analog_id").similarity.reindex(top).isna().any():
            out[method] = (None, top)
            continue
        uc = curve.uptake_curve(curve.weights(top, s), tables["launch_curves"])
        out[method] = (uc.set_index("quarter").weighted_share_of_peak.reindex(QUARTERS), top)
    return out


# --- run ----------------------------------------------------------------------------------------------------

def run(tables, cfg, analogs=None, embedders=None, progress=None, cache=None, evidence=None):
    """Per-analog errors: one row per held-out analog, an `error_<method>` column per method and baseline, plus
    `atc4_fallback`, `structured_fallback`, a top-5 list per method, `route_group` and `peak_confirmed`.
    embedders: names (default: config["embedder"]); cache: EmbeddingCache for fixed models (default: none).
    evidence: approved reads; given, the `_evidence` methods run too and `n_own_reads` counts the held-out analog's
    own scored reads (0-3). Without it every method matches on profile text and ATC class only, whatever config
    `use_evidence` says (the comparison is explicit: `--evidence`)."""
    actual = actual_curves(tables)
    ids = held_out_ids(actual)
    if analogs:
        unknown = sorted(set(analogs) - set(ids))
        if unknown:
            raise ValueError(f"not evaluated (not usable, or missing a quarter in Q0-Q12): {unknown}")
        ids = [a for a in ids if a in set(analogs)]
    embedders = list(embedders or [cfg["embedder"]])
    objects = {e: embed.get_embedder(e, cfg) for e in embedders}  # one model load per run
    features = tables["analog_features"].set_index("analog_id")
    rows = []
    for i, a in enumerate(ids, 1):
        base, atc4_fallback = baselines(a, actual, tables["analog_features"])
        row = {"analog_id": a, "route_group": features.route_group[a],
               "peak_confirmed": bool(features.peak_confirmed[a]), "atc4_fallback": atc4_fallback}
        if evidence is not None:
            row["n_own_reads"] = len(own_reads(a, evidence))
        try:
            preds = finder_predictions(a, tables, cfg, embedders, cache, objects, evidence)
        except filters.FilterError as e:  # nothing else in its route group
            preds, row["skipped"] = {}, str(e)
        for method in methods(embedders, evidence is not None):
            pred, top = preds.get(method, (None, []))
            if method == "structured_only":
                row["structured_fallback"] = pred is None and bool(preds)
                if row["structured_fallback"]:
                    pred = base[REFERENCE]  # no class to match on: the guess without matching
            row[f"error_{method}"] = mean_abs_error(actual.loc[a], pred) if pred is not None else np.nan
            row[f"top5_{method}"] = "; ".join(top)
        for b in BASELINES:
            row[f"error_{b}"] = mean_abs_error(actual.loc[a], base[b])
        rows.append(row)
        if progress:
            progress(i, len(ids))
    errors = pd.DataFrame(rows)
    if "skipped" not in errors:
        errors["skipped"] = ""
    errors["skipped"] = errors.skipped.fillna("")
    return errors


def _ci(values, rng, n_boot):
    idx = rng.integers(0, len(values), size=(n_boot, len(values)))
    return np.percentile(np.median(values[idx], axis=1), [2.5, 97.5])


def _methods_in(errors):
    return [c[len("error_"):] for c in errors.columns if c.startswith("error_") and c[len("error_"):] not in BASELINES]


def summarize(errors, n_boot=2000, seed=0):
    """One row per method and baseline, for all evaluated analogs and for those with a confirmed peak: median error
    (95% bootstrap interval), mean error, paired median difference from the all-analog median (95% interval; < 0 =
    better), share of analogs better than it, and fallbacks."""
    e = errors[errors.skipped == ""]
    rows = []
    for subset, d in [("all", e), ("peak confirmed", e[e.peak_confirmed])]:
        ref = d[f"error_{REFERENCE}"].to_numpy(float)
        for m in _methods_in(errors) + BASELINES:
            v = d[f"error_{m}"].to_numpy(float)
            rng = np.random.default_rng(seed)
            lo, hi = _ci(v, rng, n_boot) if len(v) else (np.nan, np.nan)
            row = {"subset": subset, "method": LABELS[m], "analogs": len(v),
                   "median_error": np.median(v) if len(v) else np.nan, "ci_low": lo, "ci_high": hi,
                   "mean_error": v.mean() if len(v) else np.nan}
            if m != REFERENCE and len(v):
                diff = v - ref
                dlo, dhi = _ci(diff, np.random.default_rng(seed), n_boot)
                row.update(vs_all_analog=np.median(diff), vs_ci_low=dlo, vs_ci_high=dhi,
                           share_better=float((v < ref).mean()))
            row["fallbacks"] = int(d.atc4_fallback.sum()) if m == "atc4_median" else (
                int(d.structured_fallback.sum()) if m == "structured_only" else 0)
            rows.append(row)
    return pd.DataFrame(rows)


def compare(errors, method, against, n_boot=2000, seed=0):
    """Paired comparison of two methods on the same analogs (the adoption rule for a new default): median of the
    per-analog differences `method - against` (< 0 = method better), its 95% bootstrap interval, the share of
    analogs where `method` is better, and whether it meets the margin (improves by >= 0.01, interval excludes 0)."""
    d = errors[errors.skipped == ""]
    diff = (d[f"error_{method}"] - d[f"error_{against}"]).to_numpy(float)
    lo, hi = _ci(diff, np.random.default_rng(seed), n_boot)
    med = float(np.median(diff))
    return {"method": method, "against": against, "median_diff": med, "ci_low": lo, "ci_high": hi,
            "share_better": float((diff < 0).mean()), "meets_margin": bool(med <= -ADOPT_MARGIN and hi < 0)}


def evidence_bar(errors, method, n_boot=2000, seed=0):
    """The step 15 bar (decisions.md 2026-12-11): on the held-out analogs with at least one approved read of their
    own, does matching on label reads make the average error worse? Paired `<method>_evidence - <method>` (> 0 =
    worse with reads): mean and median difference with 95% bootstrap intervals, share better / worse, and
    `worse` (the mean difference is above 0) and `clear` (its interval excludes 0)."""
    d = errors[(errors.skipped == "") & (errors.n_own_reads > 0)]
    on, off = d[f"error_{method}{EVIDENCE_SUFFIX}"].to_numpy(float), d[f"error_{method}"].to_numpy(float)
    diff = on - off
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    mlo, mhi = np.percentile(diff[idx].mean(axis=1), [2.5, 97.5])
    dlo, dhi = np.percentile(np.median(diff[idx], axis=1), [2.5, 97.5])
    return {"method": method, "analogs": len(diff), "mean_off": float(off.mean()), "mean_on": float(on.mean()),
            "mean_diff": float(diff.mean()), "mean_ci_low": mlo, "mean_ci_high": mhi,
            "median_diff": float(np.median(diff)), "median_ci_low": dlo, "median_ci_high": dhi,
            "share_better": float((diff < 0).mean()), "share_worse": float((diff > 0).mean()),
            "worse": bool(diff.mean() > 0), "clear": bool(mlo > 0 or mhi < 0)}


def print_evidence_bar(bar, out=sys.stdout):
    print(f"\nLabel reads on vs off ({LABELS[bar['method']]}; paired, the {bar['analogs']} held-out analogs with an "
          f"approved read of their own): mean error {bar['mean_off']:.3f} off, {bar['mean_on']:.3f} on; difference "
          f"{bar['mean_diff']:+.3f} (95% interval {bar['mean_ci_low']:+.3f} to {bar['mean_ci_high']:+.3f}), median "
          f"{bar['median_diff']:+.3f} ({bar['median_ci_low']:+.3f} to {bar['median_ci_high']:+.3f}); better on "
          f"{bar['share_better']:.0%}, worse on {bar['share_worse']:.0%}.", file=out)
    direction = "worse" if bar["worse"] else "not worse"
    clear = "the interval excludes 0" if bar["clear"] else "within noise: the interval includes 0"
    print(f"Bar (decisions.md 2026-12-11, read 2026-12-13): the average error is {direction} with label reads "
          f"({clear}).", file=out)


# --- CLI ----------------------------------------------------------------------------------------------------

def _fmt(x, nd=3):
    return "" if x != x else f"{x:.{nd}f}"


def print_summary(summary, errors, out=sys.stdout, comparisons=(), bar=None):
    skipped = errors[errors.skipped != ""]
    print(f"\nLeave-one-out over {len(errors) - len(skipped)} analogs, Q0-Q12 (error = mean gap in share of peak; "
          "lower is better)", file=out)
    for subset, d in summary.groupby("subset", sort=False):
        print(f"\n[{subset}: {d.analogs.iloc[0]} analogs]", file=out)
        print(f"  {'method':<30}{'median':>8}  {'95% interval':>13}{'mean':>8}  {'vs all-analog':>14}"
              f"  {'95% interval':>15}{'better':>8}{'fallback':>10}", file=out)
        for r in d.itertuples(index=False):
            vs = getattr(r, "vs_all_analog", np.nan)
            vs_ci = ("" if vs != vs else f"{r.vs_ci_low:+.3f} to {r.vs_ci_high:+.3f}")
            better = getattr(r, "share_better", np.nan)
            print(f"  {r.method:<30}{_fmt(r.median_error):>8}  {_fmt(r.ci_low)}-{_fmt(r.ci_high):<7}"
                  f"{_fmt(r.mean_error):>8}  {('' if vs != vs else f'{vs:+.3f}'):>14}  {vs_ci:>15}"
                  f"{('' if better != better else f'{better:.0%}'):>8}{(r.fallbacks or ''):>10}", file=out)
    for c in comparisons:
        verdict = "meets" if c["meets_margin"] else "does not meet"
        print(f"\n{LABELS[c['method']]} vs {LABELS[c['against']]} (paired, all analogs): median difference "
              f"{c['median_diff']:+.3f} (95% interval {c['ci_low']:+.3f} to {c['ci_high']:+.3f}), better on "
              f"{c['share_better']:.0%}; {verdict} the adoption margin (>= {ADOPT_MARGIN} better, interval below 0).",
              file=out)
    base = summary[(summary.subset == "all") & (summary.method == LABELS[REFERENCE])].median_error.iloc[0]
    print(f"\nMeasuring-tool check: all-analog median {base:.3f} (EDA: {EDA_BASELINE}).", file=out)
    if len(skipped):
        print(f"Skipped {len(skipped)}: " + "; ".join(f"{r.analog_id} ({r.skipped})" for r in skipped.itertuples()),
              file=out)
    if bar is not None:
        print_evidence_bar(bar, out)
        print("Hybrid methods without \"+ label reads\" match on profile text and ATC class only. Medicaid (SDUD) "
              "only.", file=out)
    else:
        print("Matching on profile text and ATC class only (--evidence adds the label-reads comparison, step 15). "
              "Medicaid (SDUD) only.", file=out)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="python -m analog_explorer.evaluate", description=__doc__.splitlines()[0])
    ap.add_argument("--analogs", nargs="+", metavar="ANALOG_ID", help="evaluate only these analogs")
    ap.add_argument("--embedders", nargs="+", choices=list(EMBEDDER_NAMES), default=None,
                    help="text embedders to compare (default: config/scoring.yaml embedder)")
    ap.add_argument("--out", type=Path, default=None,
                    help="per-analog errors CSV (default: data/cache/evaluation/errors.csv)")
    ap.add_argument("--evidence", action="store_true",
                    help="also match on approved label reads (each hybrid again, the held-out analog's own reads "
                         "included) and test the step 15 bar")
    ap.add_argument("--boot", type=int, default=2000, help="bootstrap resamples")
    ap.add_argument("--seed", type=int, default=0)
    return ap.parse_args(argv)


def main(argv=None, tables=None, out=sys.stdout):
    args = parse_args(argv)
    cfg = io.load_config()
    tables = tables if tables is not None else io.load_tables(cfg["paths"]["processed"])

    def progress(i, n):
        if i % 25 == 0 or i == n:
            print(f"  {i}/{n} held out", file=sys.stderr)

    embedders = args.embedders or [cfg["embedder"]]
    cache = embed.EmbeddingCache(cfg["paths"]["cache"])
    evidence = io.load_approved_evidence(cfg["paths"]["reference"]) if args.evidence else None
    errors = run(tables, cfg, args.analogs, embedders, progress, cache, evidence)
    summary = summarize(errors, args.boot, args.seed)
    default = f"{cfg['embedder']}_hybrid"
    comparisons = [compare(errors, f"{e}_hybrid", default, args.boot, args.seed)
                   for e in embedders if f"{e}_hybrid" != default and default in _methods_in(errors)]
    bar = None
    if evidence is not None and default in _methods_in(errors) and (errors.n_own_reads > 0).any():
        bar = evidence_bar(errors, default, args.boot, args.seed)
    print_summary(summary, errors, out, comparisons, bar)
    path = args.out or cfg["paths"]["cache"] / "evaluation" / "errors.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    errors.to_csv(path, index=False)
    print(f"Per-analog errors: {path}", file=out)
    return errors, summary


if __name__ == "__main__":
    main()
