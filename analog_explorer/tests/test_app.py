"""The app (steps 12-14): every page runs headless on temp copies of the team's files, and the finder and curve pages
do what the CLI does. Offline; uses data/processed/ and the Torevia scenario, like the CLI. Review page: test_review.py.
"""
import shutil
from pathlib import Path

import pandas as pd
import pytest

from analog_explorer.app import demo

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "data" / "reference" / "analog_evidence.csv"
# The worked Torevia session (Nuplazid rejected; Rexulti, Vraylar, Caplyta, Latuda, Lybalvi confirmed), replayed by the
# CLI with evidence on (decisions.md 2026-12-11). data/scenarios/torevia/ is no longer committed: the app starts empty.
COMMITTED = Path(__file__).resolve().parent / "fixtures" / "scenarios" / "torevia"


@pytest.fixture
def team_evidence(tmp_path):
    d = tmp_path / "reference"
    d.mkdir()
    return Path(shutil.copyfile(EVIDENCE, d / "analog_evidence.csv"))


def shown(at):
    """The candidates the finder page shows to decide, in rank order."""
    return [b.key.removeprefix("confirm-") for b in at.button if str(b.key).startswith("confirm-")]


def test_every_page_runs(run_app, team_evidence):
    for page, title in [("views/overview.py", "Torevia launch analogs"), ("views/drug.py", "Drug profile"),
                        ("views/review.py", "Review label reads"),
                        ("views/finder.py", "Find analogs"), ("views/curve.py", "Uptake curve"),
                        ("views/backtest.py", "Backtest")]:
        at = run_app(page, team_evidence)
        assert not at.exception, page
        assert at.title[0].value == title


def test_finder_shows_the_top_5_and_a_rejection_brings_the_next(run_app, team_evidence, tmp_path):
    at = run_app("views/finder.py", team_evidence, reviewer="Grace")
    first = shown(at)
    assert len(first) == 5
    at.selectbox(key=f"reason-{first[2]}").set_value("indication")
    at.button(key=f"reject-{first[2]}").click().run()
    assert not at.exception and not at.error
    now = shown(at)
    assert len(now) == 5 and first[2] not in now and len(set(now) - set(first)) == 1   # the 6th-ranked comes in
    cards = {c["analog_id"]: c for c in at.session_state["cards"].values()}         # step 13's cards, one each
    assert set(now) <= set(cards) and {cards[a]["generated_by"] for a in now} == {"template"}
    log = pd.read_csv(tmp_path / "scenarios_out" / "torevia" / "analog_recommendations.csv", dtype=str)
    r = log[log.analog_id == first[2]].iloc[-1]
    assert (r.decision, r.decided_by, r.reason) == ("rejected", "Grace", "indication")


def test_finder_decisions_need_a_name(run_app, team_evidence):
    at = run_app("views/finder.py", team_evidence)
    assert at.button(key=f"confirm-{shown(at)[0]}").disabled


def test_curve_needs_three_confirmed(run_app, team_evidence):
    at = run_app("views/curve.py", team_evidence)
    assert not at.exception
    assert "Confirm at least 3 analogs" in at.info[0].value


def test_confirm_three_then_the_curve_is_saved(run_app, team_evidence, tmp_path):
    at = run_app("views/finder.py", team_evidence, reviewer="Grace")
    picked = shown(at)[:3]
    for a in picked:
        at.button(key=f"confirm-{a}").click().run()
        assert not at.error
    at.switch_page("views/curve.py").run()
    assert not at.exception
    out = tmp_path / "scenarios_out" / "torevia"
    w = pd.read_csv(out / "analog_weights.csv")
    assert list(w.analog_id) == picked and w.weight.sum() == pytest.approx(1, abs=1e-5)       # 6-decimal file
    assert len(pd.read_csv(out / "uptake_curve.csv")) == 21                          # Q0-Q20


def test_app_resumes_the_cli_session_and_gets_the_same_curve(run_app, team_evidence, tmp_path):
    """Seeded with the committed demo outputs (made by the CLI), the curve page builds the same weights and curve, so
    viewing it rewrites nothing."""
    out = tmp_path / "scenarios_out" / "torevia"
    shutil.copytree(COMMITTED, out)
    before = {f.name: f.read_bytes() for f in out.glob("*.csv")}
    at = run_app("views/curve.py", team_evidence)
    assert not at.exception
    assert {h.value for h in at.subheader} >= {"At a glance", "Weights", "Bass fits"}
    assert {f.name: f.read_bytes() for f in out.glob("*.csv")} == before


def test_curve_page_shows_the_typical_drug_and_offers_the_memo(run_app, team_evidence, tmp_path):
    shutil.copytree(COMMITTED, tmp_path / "scenarios_out" / "torevia")
    at = run_app("views/curve.py", team_evidence)
    assert not at.exception
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "Typical" in html and "How to read it" in html and "the median of every usable oral analog" in html
    labels = [b.proto.label for b in at.get("download_button")]
    assert "Memo (PDF)" in labels


def chart_spec(at):
    import json
    return json.loads(at.get("vega_lite_chart")[0].proto.spec)


def test_curve_chart_colours_each_analog_with_a_legend(run_app, team_evidence, tmp_path):
    """PR #21 review: which line is which. One colour per analog in confirmation order, the legend names each with
    its weight, and hovering a line or clicking a legend entry picks it out. The weighted average and the typical
    drug have their own legend (team feedback 2026-12-09)."""
    from analog_explorer.app import ui
    shutil.copytree(COMMITTED, tmp_path / "scenarios_out" / "torevia")
    at = run_app("views/curve.py", team_evidence)
    assert not at.exception
    spec = chart_spec(at)
    w = pd.read_csv(COMMITTED / "analog_weights.csv")
    colors = [lay["encoding"]["color"] for lay in spec["layer"] if "field" in lay.get("encoding", {}).get("color", {})]
    [color] = [c for c in colors if c["field"] == "legend"]
    [series] = [c for c in colors if c["field"] == "series"]
    assert series["scale"]["domain"] == ["Weighted average", "Typical drug"]
    assert series["scale"]["range"] == [ui.ACCENT, "#1C2B2F"]
    assert spec["resolve"]["scale"]["color"] == "independent"                    # two legends
    names = [n.split(" · ")[0] for n in color["scale"]["domain"]]
    assert len(names) == len(w) and names[0] == "Rexulti"                       # confirmation order, not by weight
    assert color["scale"]["domain"][0] == f"Rexulti · {w.weight.iloc[0]:.2f}"
    assert color["scale"]["range"] == ui.ANALOG_COLORS[:len(w)]
    params = {p["name"]: p for p in spec["params"]}
    assert params["clicked"]["bind"] == "legend" and params["hovered"]["select"]["on"] == "pointerover"


def test_curve_caveats_stay_one_click_away(run_app, team_evidence, tmp_path):
    """Once acknowledged, the caveats sit behind a popover beside the chart; every one is still there."""
    from analog_explorer.finder import curve
    shutil.copytree(COMMITTED, tmp_path / "scenarios_out" / "torevia")
    at = run_app("views/curve.py", team_evidence)
    assert not at.exception and not [b for b in at.button if b.key == "caveats-ok"]    # no dialog: already seen
    [pop] = at.get("popover")
    shown = curve.caveats(True)                                                         # scoring.yaml: use_evidence on
    assert pop.proto.popover.label == f"Caveats · {len(shown)}" and not pop.proto.popover.open
    inside = " ".join(h.proto.body for h in pop.get("html"))
    assert all(ui_text in inside for ui_text in [c[:30] for c in shown])
    assert "Acknowledged by test at 09:00" in " ".join(c.value for c in pop.get("caption"))


def test_curve_asks_to_acknowledge_the_caveats_once(run_app, team_evidence, tmp_path):
    """Team feedback 2026-12-09 (amends the popover-only rule of the same day): the first time the curve shows in a
    session, a dialog lists the caveats; "I understand" records who and when, and it doesn't come back."""
    from analog_explorer.finder import curve
    shutil.copytree(COMMITTED, tmp_path / "scenarios_out" / "torevia")
    at = run_app("views/curve.py", team_evidence, caveats_ack=None, reviewer="Grace")
    assert not at.exception
    html = " ".join(h.proto.body for h in at.get("html"))
    assert all(c[:30] in html for c in curve.caveats(True))
    at.button(key="caveats-ok").click().run()
    assert not at.exception and at.session_state["caveats_ack"]["by"] == "Grace"
    assert not [b for b in at.button if b.key == "caveats-ok"]


def test_spread_keeps_line_end_names_apart():
    from analog_explorer.app.ui import LABEL_GAP, spread
    v = pd.Series([0.80, 0.75, 0.76, 0.30], index=["rexulti", "weighted", "typical", "vraylar"])
    y = spread(v)
    assert y["vraylar"] == 0.30 and y["weighted"] == 0.75                       # lone or lowest: stays on its line
    gaps = y.sort_values().diff().dropna()
    assert (gaps >= LABEL_GAP - 1e-9).all() and list(y.sort_values().index) == list(v.sort_values().index)
    top = spread(pd.Series([0.99, 1.0, 0.98]))
    assert top.max() <= 1.0 and (top.sort_values().diff().dropna() >= LABEL_GAP - 1e-9).all()


def test_memo_from_the_committed_torevia_session(team_evidence, tmp_path):
    """state.memo_inputs gathers the session the curve page shows; the PDF names the analogs, the rejection and the
    typical drug. (Streamlit's bare mode: session state works outside a running app.)"""
    import io as stdio

    import streamlit as st
    from pypdf import PdfReader

    from analog_explorer import memo
    from analog_explorer.app import state
    shutil.copytree(COMMITTED, tmp_path / "scenarios_out" / "torevia")
    keys = {"data_mode": "demo", "evidence_path": str(team_evidence), "scenario_out": str(tmp_path / "scenarios_out"),
            "reviewer": "Grace"}
    try:
        st.session_state.update(keys)
        fd = state.finder("torevia")
        q = state.queue(fd, "torevia")
        w, u, _, upper = state.build_curve(fd, q.confirmed, {})
        m = state.memo_inputs(fd, q, w, u, upper)
        text = " ".join(p.extract_text() for p in PdfReader(stdio.BytesIO(memo.build_pdf(m))).pages)
    finally:
        for k in list(st.session_state.keys()):
            del st.session_state[k]
    assert list(m.confirmed.drug_name) == ["Rexulti", "Vraylar", "Caplyta", "Latuda", "Lybalvi"]
    assert m.confirmed.weight.sum() == pytest.approx(1) and m.upper_bound == ["Caplyta", "Lybalvi"]
    assert ("Prepared by Grace" in text and "Nuplazid" in text and "Parkinson" in text and "Typical drug" in text
            and "N05AX Other antipsychotics" in text and "N05AX N05AX" not in text)
    assert not any(f for f in (tmp_path / "scenarios_out").rglob("*.pdf"))     # nothing written


def test_backtest_page_defaults_to_caplyta_and_matches_the_cli(run_app, team_evidence):
    from analog_explorer import backtest, io
    at = run_app("views/backtest.py", team_evidence)
    assert not at.exception
    assert at.selectbox(key="backtest_analog").value == "caplyta_oral"
    cfg = io.load_config("torevia")
    b = backtest.run("caplyta_oral", io.load_tables(cfg["paths"]["processed"]), cfg)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Recommender's gap, Q0–Q12"] == f"{b.error_finder:.3f}"
    assert metrics["Typical drug's gap"] == f"{b.error_typical:.3f}"


def test_backtest_page_runs_the_full_backtest_on_request(run_app, team_evidence, monkeypatch):
    from analog_explorer import evaluate
    fake = pd.DataFrame({"analog_id": ["caplyta_oral", "latuda_oral", "x_oral"],
                         "error_tfidf_hybrid": [0.09, 0.13, 0.30], "error_all_analog_median": [0.19, 0.22, 0.10]})
    monkeypatch.setattr(evaluate, "run", lambda *a, **k: fake)
    at = run_app("views/backtest.py", team_evidence)
    at.button(key="run-evaluation").click().run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Recommender closer on"] == "67%" and metrics["Median gap, typical drug"] == "0.190"


def test_demo_sandbox_copies_the_frozen_file_and_never_the_team_files(tmp_path, team_evidence):
    """decisions.md 2026-12-11: the sandbox starts from demo_evidence.csv alone, made once and kept until reset."""
    original = team_evidence.read_bytes()
    copy = demo.evidence_copy(sandbox=tmp_path / "sandbox")
    assert copy.read_bytes() == demo.ROWS.read_bytes()
    copy.write_bytes(copy.read_bytes().replace(b",false,", b",true,", 1))             # a decision made in the demo
    decided = copy.read_bytes()
    assert demo.evidence_copy(sandbox=tmp_path / "sandbox") == copy and copy.read_bytes() == decided
    (tmp_path / "sandbox" / "demo_evidence.sha256").write_text("an older demo file\n")  # pulled a new demo file
    (tmp_path / "sandbox" / "scenarios").mkdir()
    assert demo.evidence_copy(sandbox=tmp_path / "sandbox").read_bytes() == demo.ROWS.read_bytes()
    assert not (tmp_path / "sandbox" / "scenarios").exists()                          # the whole sandbox starts again
    assert team_evidence.read_bytes() == original
    root = demo.scenarios_dir(tmp_path / "no-outputs", "torevia", sandbox=tmp_path / "sandbox")
    assert (root / "torevia").is_dir() and not list((root / "torevia").glob("*.csv"))  # Torevia starts empty
    root = demo.scenarios_dir(COMMITTED.parent, "torevia", sandbox=tmp_path / "sandbox2")
    assert sorted(f.name for f in (root / "torevia").glob("*.csv")) == sorted(f.name for f in COMMITTED.glob("*.csv"))
    demo.reset(tmp_path / "sandbox")
    assert not (tmp_path / "sandbox").exists()


def test_demo_file_waits_on_exactly_the_demo_rows():
    """The demo's review queue: the 5 reads in demo.DEMO_ROWS, each the agent's original (unreviewed) read; every
    other row is decided, so the queue is short and fixed."""
    rows = pd.read_csv(demo.ROWS, dtype=str, keep_default_na=False)
    waiting = rows[rows.approved == "false"]
    assert set(zip(waiting.analog_id, waiting.field)) == set(demo.DEMO_ROWS) and len(waiting) == len(demo.DEMO_ROWS)
    assert set(rows.approved) == {"true", "false", "rejected"}
    assert (waiting.approved_by == "").all() and (waiting.approved_at == "").all()
    w = waiting.set_index(["analog_id", "field"])
    assert "Adjunctive treatment of major depressive disorder" in w.loc[("rexulti_oral", "line_of_therapy"), "quote"]
    assert w.loc[("nurtecodt_oral", "dosing_frequency"), "value"] == "as needed (maximum once per 24 hours)"
    from analog_explorer.research import review
    assert review.is_forecast("launch_date", w.loc[("tremfya_sc", "launch_date"), "quote"])


def test_demo_review_queue_and_the_count_above_the_cards(run_app, tmp_path):
    """Demo story: the review page waits on the 5 demo reads. Only approved reads are scored, so while Caplyta's line
    of therapy waits Caplyta ranks 6th; approving it brings Caplyta into the top 5 (decisions.md 2026-12-11)."""
    from analog_explorer.research import review
    ev = demo.evidence_copy(sandbox=tmp_path / "sandbox")
    at = run_app("views/review.py", ev, reviewer="Grace")
    assert not at.exception and review.counts(review.load(ev))["waiting"] == 5

    def finder():
        at = run_app("views/finder.py", ev, scenario_out=tmp_path / f"out{len(list(tmp_path.glob('out*')))}")
        assert not at.exception
        [c] = [c.value for c in at.caption if c.value.startswith("Label reads behind these")]
        return shown(at), c
    top, line = finder()
    assert "caplyta_oral" not in top and "lybalvi_oral" in top
    assert "2 waiting" in line and "Only approved reads are scored." in line    # Rexulti's line, Lybalvi's count
    rows = review.load(ev)
    r = rows[(rows.analog_id == "caplyta_oral") & (rows.field == "line_of_therapy")].iloc[0]
    review.decide(ev, int(r.row), r.fingerprint, "approve", "Grace")
    top, line = finder()
    assert "caplyta_oral" in top and "lybalvi_oral" not in top
    assert "1 waiting" in line


def test_finder_blind_ranking_toggle(run_app, team_evidence, monkeypatch):
    """Off by default and disabled without a key; on, the model's picks show next to the score's, which still decide."""
    from analog_explorer.app import state
    monkeypatch.setattr(state, "env", lambda name, default=None: None)
    at = run_app("views/finder.py", team_evidence)
    toggle = at.toggle(key="llm_rank_on")
    assert toggle.disabled and not toggle.value and "AI model key" in toggle.help
    top5 = shown(at)

    answer = {"ranking": [{"analog_id": a, "reason": "Same disease."} for a in reversed(top5)]}
    at = run_app("views/finder.py", team_evidence, rank_llm_fixtures={"blind_ranking": answer}, llm_rank_on=True)
    assert not at.exception and not at.warning
    assert shown(at) == top5                                                     # the score's order decides
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "AI second opinion" in html and "5 / 5</b><span>in both top 5s" in html and "5 / 10</b>" in html
    # #1 and #5 swap (4 places: moved), #2 and #4 are 2 apart (agree), the score's #6-#10 aren't the model's
    assert "AI #5" in html and "recommender #1" in html                           # on the top card; AI, recommender
    assert html.count('class="af-so-item af-so-moved"') == 2                      # a card each, with its reason
    assert "Ranked differently (2)" in html and "Not in the AI's top 10 (5)" in html
    assert "Both rank alike (3)" in html and "Full side-by-side table (10 rows)" in html
    spec = chart_spec(at)                                                         # the slope chart
    [color] = [lay["encoding"]["color"] for lay in spec["layer"] if lay.get("encoding", {}).get("color", {}).get("legend")]
    assert color["scale"]["domain"] == ["AI ranks it higher", "AI ranks it lower", "Recommender's pick only",
                                        "Within 2 places"]
    assert at.toggle(key="llm_rank_on").label == "Show second opinion"


def test_second_opinion_details_and_adding_an_ai_pick(run_app, team_evidence, tmp_path):
    """The differences wait behind one Details disclosure; an AI pick outside the recommender's top 10 has a card with
    a badge (no symbol) and "Add to To decide", which shows it to decide, logged, without changing the ranking."""
    at = run_app("views/finder.py", team_evidence)
    top5 = shown(at)
    [(q, _)] = [v for k, v in at.session_state.items() if k.startswith("queue|")]
    pick = q.order[11]    # the recommender's #12, read from its ranking: which analog that is moves with use_evidence
    rank = int(q.scores.loc[pick, "rank"])
    answer = {"ranking": [{"analog_id": a, "reason": "Same disease."} for a in top5]
              + [{"analog_id": pick, "reason": "Psychiatric, once daily."}]}
    session = dict(rank_llm_fixtures={"blind_ranking": answer}, llm_rank_on=True)
    at = run_app("views/finder.py", team_evidence, **session)
    assert not at.exception and pick not in shown(at)
    [details] = [e for e in at.expander if e.label.startswith("Details: ")]
    assert details.label.startswith("Details: 1 the AI would add") and "the full table" in details.label
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "The AI would add (1)" in html and f"recommender #{rank} → AI #6" in html
    assert '<span class="af-so-badge" style="color:#257DE0">AI&#x27;s pick only</span>' in html
    assert not [s for s in ("af-so-sym", "+", "▲", "▼", "−") if f">{s}<" in html or s != "+" and s in html]
    assert "<th>How</th>" in html and "<td>AI&#x27;s pick only</td>" in html           # the table says it in words

    at = run_app("views/finder.py", team_evidence, **session)                     # no name: can't add
    assert at.button(key=f"so-add-{pick}").disabled
    at = run_app("views/finder.py", team_evidence, reviewer="Gabrielle", **session)
    at = at.button(key=f"so-add-{pick}").click().run()
    assert not at.exception and shown(at) == top5 + [pick]                         # to decide, after the top 5
    toast = at.toast[0].value
    assert toast.startswith("Added ") and toast.endswith(" to To decide") and pick not in toast    # its name
    assert "In To decide" in [c.value for c in at.caption]
    log = pd.read_csv(tmp_path / "scenarios_out" / "torevia" / "analog_recommendations.csv")
    assert log.iloc[-1][["analog_id", "decision", "rank", "reason", "decided_by"]].tolist() == \
        [pick, "shown", rank, "added from the AI second opinion", "Gabrielle"]


def test_rank_chart_joins_each_analog_across_the_two_rankings():
    """The second opinion's slope chart: the recommender's top n on the left, the AI's on the right, one line per
    analog; one in a single top n leaves the other side from the row below #n, dashed."""
    from analog_explorer.app import ui
    table = pd.DataFrame({"analog_id": ["a", "b", "c", "d"], "score_rank": [1, 2, 3, 14], "similarity": [.9, .8, .7, .3],
                          "model_rank": pd.array([3, 2, pd.NA, 1], dtype="Int64"),
                          "reason": ["Same class.", "Same disease.", "", "Newer mechanism."],
                          "kind": ["moved down", "agrees", "score only", "model only"]})
    names = {"a": "Alpha", "b": "Beta", "c": "Gamma", "d": "Delta"}
    spec = ui.rank_chart(table, names, 3).to_dict()
    [data] = [d for d in spec["datasets"].values() if d and "how" in d[0]]
    at = {(d["analog"], d["side"]): d for d in data}
    assert len(data) == 8 and at[("Alpha", 0)]["y"] == 1 and at[("Alpha", 1)]["y"] == 3
    assert at[("Gamma", 1)]["y"] == at[("Delta", 0)]["y"] == 3 + 1.6                # below #3 / not picked
    assert at[("Delta", 1)]["label"] == "Delta  #1" and at[("Delta", 0)]["label"] == ""
    assert at[("Delta", 0)]["reason"] == "Newer mechanism." and at[("Gamma", 1)]["ai"] == "not in its top 3"
    dash = [lay["encoding"]["strokeDash"] for lay in spec["layer"] if "strokeDash" in lay.get("encoding", {})][0]
    assert dict(zip(dash["scale"]["domain"], dash["scale"]["range"])) == {
        "AI's pick only": [4, 3], "AI ranks it lower": [1, 0], "Recommender's pick only": [4, 3],
        "Within 2 places": [1, 0]}


# --- roles and the data behind the similarity (decisions.md 2026-12-08) -------------------------------------------

def landing(team_evidence, tmp_path, **session):
    """Home.py as `streamlit run` opens it: no page chosen."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "analog_explorer" / "app" / "Home.py"), default_timeout=120)
    at.session_state["data_mode"] = "demo"
    at.session_state["evidence_path"] = str(team_evidence)
    at.session_state["scenario_out"] = str(tmp_path / "scenarios_out")
    for k, v in session.items():
        at.session_state[k] = v
    return at.run()


def test_forecaster_lands_on_the_drug_profile(team_evidence, tmp_path, monkeypatch):
    """Team feedback 2026-12-09 (amends 2026-12-08's landing on Find analogs): the journey starts with the drug."""
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "forecaster")
    at = landing(team_evidence, tmp_path)
    assert not at.exception and at.title[0].value == "Drug profile"


def test_label_reviewer_sees_only_the_review_page(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "reviewer")
    at = landing(team_evidence, tmp_path)
    assert not at.exception and at.title[0].value == "Review label reads"
    assert not at.sidebar.selectbox                                                 # no scenario to pick
    text = " ".join([h.proto.body for h in at.get("html")] + [t.label for t in at.toggle]
                    + [str(x.value) for x in at.markdown] + [str(x.value) for x in at.caption])
    assert "Torevia" not in text                                                    # the forecast drug isn't shown
    for page in ["views/finder.py", "views/curve.py", "views/overview.py", "views/backtest.py", "views/drug.py"]:
        with pytest.raises(ValueError, match="Could not find a navigation page"):  # not registered for a reviewer
            at.switch_page(page)


def test_an_unknown_role_gets_the_smaller_view(monkeypatch):
    from analog_explorer.app import state
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "admin")
    assert state.role() == "reviewer"
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", " Forecaster ")
    assert state.role() == "forecaster"
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "")
    assert state.fixed_role() is None                                               # blank: each user signs in


def test_the_role_setting_before_the_rename_still_works(monkeypatch):
    """A .env written before 2026-12-13 names ANALOG_FINDER_ROLE; it's read when the new name is blank."""
    from analog_explorer.app import state
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "")
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "reviewer")
    assert state.fixed_role() == "reviewer"
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "forecaster")                       # the new name wins
    assert state.fixed_role() == "forecaster"


# --- sign in (decisions.md 2026-12-09) ----------------------------------------------------------------------------

def page_text(at):
    return " ".join([h.proto.body for h in at.get("html")] + [t.label for t in at.toggle]
                    + [str(x.value) for x in at.markdown] + [str(x.value) for x in at.caption]
                    + [str(x.value) for x in at.title] + [str(x.value) for x in at.subheader])


def sign_in(at, name, role):
    at.text_input(key="sign_in_name").input(name)
    return at.button(key=f"sign-in-{role}").click().run()


def test_the_app_opens_on_sign_in(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "")
    at = landing(team_evidence, tmp_path)
    assert not at.exception and at.title[0].value == "Analog Explorer"
    assert "Torevia" not in page_text(at)                                           # a reviewer signs in here too
    for page in ["views/finder.py", "views/review.py"]:
        with pytest.raises(ValueError, match="Could not find a navigation page"):   # nothing else until signed in
            at.switch_page(page)


def test_signing_in_as_forecaster_opens_the_drug_profile(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "")
    at = sign_in(landing(team_evidence, tmp_path), "Joshua", "forecaster")
    assert not at.exception and at.title[0].value == "Drug profile"
    assert at.sidebar.text_input(key="reviewer").value == "Joshua"                 # saved with each decision
    assert at.button(key="switch-role")


def test_signing_in_as_reviewer_opens_the_review_page_only(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "")
    at = sign_in(landing(team_evidence, tmp_path), "Grace", "reviewer")
    assert not at.exception and at.title[0].value == "Review label reads"
    assert not at.sidebar.selectbox and "Torevia" not in page_text(at)
    with pytest.raises(ValueError, match="Could not find a navigation page"):
        at.switch_page("views/finder.py")


def test_signing_in_needs_a_name(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "")
    at = sign_in(landing(team_evidence, tmp_path), "  ", "forecaster")
    assert not at.exception and at.title[0].value == "Analog Explorer"
    assert "Enter your name" in at.error[0].value


def test_switch_role_goes_back_to_sign_in_with_the_name(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "")
    at = sign_in(landing(team_evidence, tmp_path), "Joshua", "forecaster")
    at = at.button(key="switch-role").click().run()
    assert not at.exception and at.title[0].value == "Analog Explorer"
    assert at.text_input(key="sign_in_name").value == "Joshua"
    at = sign_in(at, "Joshua", "reviewer")
    assert at.title[0].value == "Review label reads"


def test_a_fixed_role_skips_sign_in_and_cant_be_switched(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "reviewer")
    at = landing(team_evidence, tmp_path, role="forecaster")                         # the fixed role wins
    assert not at.exception and at.title[0].value == "Review label reads"
    assert not [b for b in at.button if b.key == "switch-role"]


def test_each_characteristic_shows_its_data(run_app, team_evidence):
    at = run_app("views/finder.py", team_evidence)
    assert not at.exception
    assert any(e.label == "Characteristics and their data" for e in at.expander)
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "FDA&#x27;s novel drug approvals list" in html or "FDA's novel drug approvals list" in html
    assert "NLM RxClass, WHO ATC level 4" in html
    assert "Label read from the original FDA label" in html
    captions = " ".join(c.value for c in at.caption)
    assert "Not counted yet" not in captions                                     # use_evidence is on (2026-12-11)
    assert "approved by Grace Yoon" in html                  # the reviewed reads behind the top 5 (2026-12-11)


def test_check_reads_opens_the_review_page_on_that_analog(run_app, team_evidence):
    at = run_app("views/finder.py", team_evidence)
    first = shown(at)[0]
    at.button(key=f"reads-{first}").click().run()
    assert not at.exception and at.title[0].value == "Review label reads"
    assert at.text_input(key="analog").value and at.session_state["show"] == "all"
    assert at.session_state["data_mode"] == "demo"                              # kept across st.switch_page


# --- the drug profile page and the navigation (team feedback, decisions.md 2026-12-09) ------------------------------

def test_overview_stands_on_its_own_above_the_forecast_group(team_evidence, tmp_path, monkeypatch):
    import streamlit as st
    monkeypatch.setenv("ANALOG_EXPLORER_ROLE", "forecaster")
    seen, real = [], st.navigation

    def navigation(pages, **kw):
        seen.append(pages)
        return real(pages, **kw)
    monkeypatch.setattr(st, "navigation", navigation)
    at = landing(team_evidence, tmp_path)
    assert not at.exception
    sections = {h: [p.title for p in pages] for h, pages in seen[-1].items()}
    assert list(sections) == ["", "Forecast", "Check the data"] and sections[""] == ["Overview"]
    assert sections["Forecast"] == ["Drug profile", "Find analogs", "Uptake curve"]
    assert sections["Check the data"] == ["Review label reads", "Backtest"]


def save_new_drug(at, name="Zepra XR", indication="ZEPRA XR is indicated for the acute treatment of migraine in "
                  "adults.", atc4="N02CD Calcitonin gene-related peptide (CGRP) antagonists", route="oral"):
    at.button(key="drug-new").click().run()
    kp = f"drug-new-{at.session_state['drug_new_n']}"
    at.text_input(key=f"{kp}-name").input(name)
    at.text_area(key=f"{kp}-indication").input(indication)
    at.selectbox(key=f"{kp}-class_narrow").set_value(atc4)
    at.button_group(key=f"{kp}-route_group").set_value(route)
    return [b for b in at.button if b.label == "Save drug"][0].click().run()


def test_a_new_drug_is_saved_picked_and_scored(run_app, team_evidence, tmp_path):
    at = run_app("views/drug.py", team_evidence, reviewer="Joshua")
    assert not at.exception and at.title[0].value == "Drug profile"
    at = save_new_drug(at)
    assert not at.exception and not at.error
    saved = tmp_path / "drugs" / "zepra_xr.yaml"
    assert saved.exists() and "Saved Zepra XR" in at.toast[0].value
    assert at.sidebar.selectbox(key="drug_box").value == "zepra_xr"                # the sidebar follows it
    assert {"Torevia", "Zepra XR"} <= set(at.sidebar.selectbox(key="drug_box").options)
    at.button(key="drug-to-finder").click().run()                                   # on to Find analogs
    assert not at.exception and at.title[0].value == "Find analogs"
    # st.switch_page drops every widget's value; the name and the data mode are kept (Home.py, kept_*)
    assert at.session_state["reviewer"] == "Joshua" and at.session_state["data_mode"] == "demo"
    assert "nurtecodt_oral" in shown(at)                                            # migraine analogs, not Torevia's
    at.sidebar.selectbox(key="drug_box").set_value("torevia")                       # switch back in the sidebar
    at.switch_page("views/finder.py").run()  # (AppTest reruns its own last page, not the one st.switch_page opened)
    assert at.session_state["scenario_name"] == "torevia" and "rexulti_oral" in shown(at)


def test_the_hand_written_scenario_is_saved_as_a_new_drug_only(run_app, team_evidence, tmp_path):
    from analog_explorer import io
    before = (io.SCENARIOS_DIR / "torevia.yaml").read_bytes()
    at = run_app("views/drug.py", team_evidence, reviewer="Joshua")
    labels = [b.label for b in at.button]
    assert "Save as a new drug" in labels and "Save changes" not in labels
    [b for b in at.button if b.label == "Save as a new drug"][0].click().run()      # same brand name: refused
    assert "exists already" in at.error[0].value
    at.text_input(key="drug-torevia-name").input("Torevia XR")
    [b for b in at.button if b.label == "Save as a new drug"][0].click().run()
    assert not at.error
    copy = io.load_scenario("torevia_xr", tmp_path / "drugs")
    assert copy["target"]["n_competitors_at_launch"] == 7 and "entry_order" not in copy["target"]
    assert "expected_analogs" not in copy and copy["saved_in_app"]["by"] == "Joshua"
    assert (io.SCENARIOS_DIR / "torevia.yaml").read_bytes() == before                # never rewritten
    labels = [b.label for b in at.button]
    assert "Save changes" in labels                                                 # the app's own drug: editable


def test_a_drug_made_in_the_app_can_be_deleted_after_a_confirm(run_app, team_evidence, tmp_path):
    at = run_app("views/drug.py", team_evidence, reviewer="Joshua")
    assert not [b for b in at.button if b.key == "drug-delete"]                     # Torevia: written by hand
    at = save_new_drug(at)
    out = tmp_path / "scenarios_out" / "zepra_xr"
    out.mkdir(parents=True)
    (out / "analog_recommendations.csv").write_text("x\n")
    at.button(key="drug-delete").click().run()                                     # asks first
    assert not at.exception and (tmp_path / "drugs" / "zepra_xr.yaml").exists()
    md = " ".join(m.value for m in at.markdown)
    assert "Drug profile" in md and "Analog decisions" in md                       # plain words, no file paths
    at.button(key="drug-delete-cancel").click().run()                              # Cancel: nothing deleted
    assert (tmp_path / "drugs" / "zepra_xr.yaml").exists() and not [b for b in at.button if b.key == "drug-delete-ok"]
    at.button(key="drug-delete").click().run()
    at.button(key="drug-delete-ok").click().run()
    assert not at.exception and "Deleted Zepra XR" in at.toast[0].value
    assert not (tmp_path / "drugs" / "zepra_xr.yaml").exists() and not out.exists()
    assert at.sidebar.selectbox(key="drug_box").value == "torevia"                  # back to Torevia
    assert "Zepra XR" not in at.sidebar.selectbox(key="drug_box").options


def test_demo_data_never_saves_over_a_team_files_drug(run_app, team_evidence, tmp_path, monkeypatch):
    """A drug saved with Team files, opened in Demo data: no "Save changes" or delete (PR #34 review), so the demo
    can't rewrite the team's file; "Save as a new drug" stays."""
    from analog_explorer import io
    from analog_explorer.app import drugs
    team = tmp_path / "team_scenarios"                                              # stands in for the team's folder
    team.mkdir()
    shutil.copy(io.SCENARIOS_DIR / "torevia.yaml", team)
    spec = drugs.build({"name": "Zepra", "indication": "ZEPRA is indicated for the treatment of schizophrenia in "
                        "adults.", "class_narrow": "N05AX Other antipsychotics", "route_group": "oral"}, "Grace")
    drugs.save(spec, team, "zepra")
    before = (team / "zepra.yaml").read_bytes()
    monkeypatch.setattr(io, "SCENARIOS_DIR", team)
    at = run_app("views/drug.py", team_evidence, reviewer="Joshua", scenario_name="zepra")   # demo, drugs_dir: tmp
    assert not at.exception and at.subheader[1].value == "Zepra"
    labels = [b.label for b in at.button]
    assert "Save changes" not in labels and "Save as a new drug" in labels
    assert not [b for b in at.button if b.key == "drug-delete"]
    assert any("switch the data mode to Team files to change or delete it" in c.value for c in at.caption)
    at = [b for b in at.button if b.label == "Save as a new drug"][0].click().run()   # same name: refused
    assert not at.exception and "exists already" in at.error[0].value
    assert (team / "zepra.yaml").read_bytes() == before                             # the team's file is untouched


def test_saving_a_drug_needs_a_name_and_the_required_fields(run_app, team_evidence, tmp_path):
    at = run_app("views/drug.py", team_evidence)
    assert all(b.disabled for b in at.button if str(b.label).startswith("Save"))
    at = run_app("views/drug.py", team_evidence, reviewer="Joshua")
    at.button(key="drug-new").click().run()
    kp = f"drug-new-{at.session_state['drug_new_n']}"
    at.text_input(key=f"{kp}-name").input("Halfdone")
    [b for b in at.button if b.label == "Save drug"][0].click().run()
    assert "Fill in Indication, Class (ATC 4), Route." in at.error[0].value
    assert not (tmp_path / "drugs").exists()
