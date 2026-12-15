"""Backtest one past launch: pretend it's the target, let the finder pick its analogs from the rest of the pool, and
compare the predicted curve with what actually happened and with the typical-drug curve. (App page "Backtest".)

It is one row of the leave-one-out evaluation (evaluate.py), shown in full: the same target (the analog's own
indication, ATC class, route group and dosage form; no evidence), the same filters with the analog held out, the same
scoring with the config's embedder and weights, the top 5 auto-confirmed, and the same error (mean absolute gap in
share of peak over Q0-Q12). So a backtest's errors equal that analog's row in `python -m analog_explorer.evaluate`.

Usage: python -m analog_explorer.backtest caplyta_oral [--scenario torevia]

Spec: analog_explorer/docs/components/backtest.md
"""
import argparse
import sys
import warnings
from dataclasses import dataclass

import pandas as pd

from analog_explorer import evaluate, io
from analog_explorer.finder import curve, embed, filters, loop, rerank, score


@dataclass
class Backtest:
    analog_id: str
    name: str
    target: object
    scores: pd.DataFrame        # the score table for the held-out target
    candidates: pd.DataFrame
    confirmed: list             # the top 5, auto-confirmed
    weights: pd.DataFrame
    predicted: pd.DataFrame     # uptake_curve table (Q0-Q20) from the confirmed analogs
    actual: pd.Series           # the held-out analog's share of peak, Q0-Q20 (NaN where provisional or missing)
    typical: pd.DataFrame       # typical_curve table, the held-out analog left out
    error_finder: float         # mean absolute gap over Q0-Q12 (evaluate's measure)
    error_typical: float
    peak_confirmed: bool        # False: the held-out analog's own share of peak is an upper bound


def choices(tables):
    """The analogs a backtest can score: usable, with all of Q0-Q12 (evaluate.held_out_ids), sorted by name."""
    ids = evaluate.held_out_ids(evaluate.actual_curves(tables))
    names = tables["candidate_pool"].set_index("analog_id").brand_name
    return sorted(ids, key=lambda a: (str(names.get(a, a)).lower(), a))


def run(analog_id, tables, cfg, embedder=None, cache=None):
    """Backtest `analog_id`. embedder: a fitted-on-demand embedder object to reuse (default: the config's)."""
    if analog_id not in set(choices(tables)):
        raise ValueError(f"{analog_id} can't be backtested: it isn't usable or lacks a full Q0-Q12 curve")
    target = evaluate.target_for(analog_id, tables)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # "fewer than 2 x top_k candidates" is expected for small pools
        cands = filters.candidates(tables, target, cfg["filters"], holdout=analog_id, top_k=cfg["top_k"])
    emb = embed.embed(cands, None, target, tables["analog_features"],
                      embedder or embed.get_embedder(cfg["embedder"], cfg), cache, use_evidence=False)
    s = rerank.rerank(score.score(cands, emb, None, target, cfg["weights"], use_evidence=False), target, cands)
    q = loop.CandidateQueue(s, "backtest", top_k=cfg["top_k"])
    q.auto_confirm()
    w = curve.weights(q.confirmed, s)
    upper = set(cands.analog_id[cands.peak_not_confirmed])
    predicted = curve.uptake_curve(w, tables["launch_curves"], upper)

    lc = tables["launch_curves"]
    mine = lc[(lc.analog_id == analog_id) & ~lc.provisional.astype(bool)]
    actual = mine.set_index("q_since_launch").share_of_peak.reindex(list(curve.QUARTERS))
    typical = curve.typical_curve(tables, target.route_group, exclude=[analog_id])

    q3 = evaluate.QUARTERS
    err_f = evaluate.mean_abs_error(actual.reindex(q3), predicted.set_index("quarter").weighted_share_of_peak.reindex(q3))
    err_t = evaluate.mean_abs_error(actual.reindex(q3), typical.set_index("quarter").typical_share_of_peak.reindex(q3))
    feats = tables["analog_features"].set_index("analog_id")
    return Backtest(analog_id, target.name or analog_id, target, s, cands, list(q.confirmed), w, predicted, actual,
                    typical, err_f, err_t, bool(feats.peak_confirmed.get(analog_id, True)))


def main(argv=None, out=sys.stdout):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("analog_id")
    p.add_argument("--scenario", default="torevia", help="whose config (weights, embedder) to use")
    a = p.parse_args(argv)
    cfg = io.load_config(a.scenario)
    tables = io.load_tables(cfg["paths"]["processed"])
    b = run(a.analog_id, tables, cfg, cache=embed.EmbeddingCache(cfg["paths"]["cache"]))
    names = b.candidates.set_index("analog_id").drug_name
    sim = b.scores.set_index("analog_id").similarity
    print(f"Backtest: {b.name} ({b.analog_id}), held out; the recommender picked:", file=out)
    for x in b.confirmed:
        print(f"  {names[x]:<20} similarity {sim[x]:.2f}", file=out)
    print(f"Mean gap in share of peak, Q0-Q12: recommender {b.error_finder:.3f}, typical drug {b.error_typical:.3f} "
          f"({'recommender closer' if b.error_finder < b.error_typical else 'typical drug closer'})", file=out)


if __name__ == "__main__":
    main()
