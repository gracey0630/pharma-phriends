"""The app (steps 12-14): every page runs headless on temp copies of the team's files, and the finder and curve pages
do what the CLI does. Offline; uses data/processed/ and the Torevia scenario, like the CLI. Review page: test_review.py.
"""
import shutil
from pathlib import Path

import pandas as pd
import pytest

from analog_finder.app import demo

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "data" / "reference" / "analog_evidence.csv"
COMMITTED = ROOT / "data" / "scenarios" / "torevia"


@pytest.fixture
def team_evidence(tmp_path):
    d = tmp_path / "reference"
    d.mkdir()
    return Path(shutil.copyfile(EVIDENCE, d / "analog_evidence.csv"))


def shown(at):
    """The candidates the finder page shows to decide, in rank order."""
    return [b.key.removeprefix("confirm-") for b in at.button if str(b.key).startswith("confirm-")]


def test_every_page_runs(run_app, team_evidence):
    for page, title in [("views/overview.py", "Torevia launch analogs"), ("views/review.py", "Review label reads"),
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
    assert list(w.analog_id) == picked and w.weight.sum() == pytest.approx(1)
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
    assert any("Typical" in h.body for h in at.get("html")) and "typical drug" in at.caption[0].value
    labels = [b.proto.label for b in at.get("download_button")]
    assert "Memo (PDF)" in labels


def chart_spec(at):
    import json
    return json.loads(at.get("vega_lite_chart")[0].proto.spec)


def test_curve_chart_colours_each_analog_with_a_legend(run_app, team_evidence, tmp_path):
    """PR #21 review: which line is which. One colour per analog in confirmation order, the legend names each with
    its weight, and hovering a line or clicking a legend entry picks it out."""
    from analog_finder.app import ui
    shutil.copytree(COMMITTED, tmp_path / "scenarios_out" / "torevia")
    at = run_app("views/curve.py", team_evidence)
    assert not at.exception
    spec = chart_spec(at)
    w = pd.read_csv(COMMITTED / "analog_weights.csv")
    [color] = [lay["encoding"]["color"] for lay in spec["layer"] if "color" in lay.get("encoding", {})]
    names = [n.split(" · ")[0] for n in color["scale"]["domain"]]
    assert len(names) == len(w) and names[0] == "Rexulti"                       # confirmation order, not by weight
    assert color["scale"]["domain"][0] == f"Rexulti · {w.weight.iloc[0]:.2f}"
    assert color["scale"]["range"] == ui.ANALOG_COLORS[:len(w)]
    params = {p["name"]: p for p in spec["params"]}
    assert params["clicked"]["bind"] == "legend" and params["hovered"]["select"]["on"] == "pointerover"


def test_curve_caveats_are_behind_a_popover(run_app, team_evidence, tmp_path):
    """The caveats open on a click instead of filling the side column; every one is still there."""
    from analog_finder.finder import curve
    shutil.copytree(COMMITTED, tmp_path / "scenarios_out" / "torevia")
    at = run_app("views/curve.py", team_evidence)
    assert not at.exception
    [pop] = at.get("popover")
    assert pop.proto.popover.label.startswith("Read before using") and not pop.proto.popover.open
    assert "Read before using" not in {h.value for h in at.subheader}
    inside = " ".join(h.proto.body for h in pop.get("html"))
    assert all(ui_text in inside for ui_text in [c[:30] for c in curve.CAVEATS])


def test_spread_keeps_line_end_names_apart():
    from analog_finder.app.ui import LABEL_GAP, spread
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

    from analog_finder import memo
    from analog_finder.app import state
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
    from analog_finder import backtest, io
    at = run_app("views/backtest.py", team_evidence)
    assert not at.exception
    assert at.selectbox(key="backtest_analog").value == "caplyta_oral"
    cfg = io.load_config("torevia")
    b = backtest.run("caplyta_oral", io.load_tables(cfg["paths"]["processed"]), cfg)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Finder's gap, Q0–Q12"] == f"{b.error_finder:.3f}"
    assert metrics["Typical drug's gap"] == f"{b.error_typical:.3f}"


def test_backtest_page_runs_the_full_backtest_on_request(run_app, team_evidence, monkeypatch):
    from analog_finder import evaluate
    fake = pd.DataFrame({"analog_id": ["caplyta_oral", "latuda_oral", "x_oral"],
                         "error_tfidf_hybrid": [0.09, 0.13, 0.30], "error_all_analog_median": [0.19, 0.22, 0.10]})
    monkeypatch.setattr(evaluate, "run", lambda *a, **k: fake)
    at = run_app("views/backtest.py", team_evidence)
    at.button(key="run-evaluation").click().run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Finder closer on"] == "67%" and metrics["Typical drug, median gap"] == "0.190"


def test_demo_sandbox_copies_and_never_writes_the_team_files(tmp_path, team_evidence):
    original = team_evidence.read_bytes()
    sample = pd.read_csv(demo.ROWS, dtype=str, keep_default_na=False)
    copy = demo.evidence_copy(team_evidence, sandbox=tmp_path / "sandbox")
    rows = pd.read_csv(copy, dtype=str, keep_default_na=False)
    assert len(rows) == len(pd.read_csv(team_evidence)) + len(sample)
    assert demo.evidence_copy(team_evidence, sandbox=tmp_path / "sandbox") == copy   # made once, then kept
    assert len(pd.read_csv(copy)) == len(rows)
    assert team_evidence.read_bytes() == original
    assert set(sample.approved) == {"false"} and set(sample.extracted_by) == {"agent:fake"}
    root = demo.scenarios_dir(COMMITTED.parent, "torevia", sandbox=tmp_path / "sandbox")
    assert sorted(f.name for f in (root / "torevia").glob("*.csv")) == sorted(f.name for f in COMMITTED.glob("*.csv"))
    demo.reset(tmp_path / "sandbox")
    assert not (tmp_path / "sandbox").exists()


def test_finder_blind_ranking_toggle(run_app, team_evidence, monkeypatch):
    """Off by default and disabled without a key; on, the model's picks show next to the score's, which still decide."""
    from analog_finder.app import state
    monkeypatch.setattr(state, "env", lambda name, default=None: None)
    at = run_app("views/finder.py", team_evidence)
    toggle = at.toggle(key="llm_rank_on")
    assert toggle.disabled and not toggle.value and "GEMINI_API_KEY" in toggle.help
    top5 = shown(at)

    answer = {"ranking": [{"analog_id": a, "reason": "Same disease."} for a in reversed(top5)]}
    at = run_app("views/finder.py", team_evidence, rank_llm_fixtures={"blind_ranking": answer}, llm_rank_on=True)
    assert not at.exception and not at.warning
    assert shown(at) == top5                                                     # the score's order decides
    assert at.expander[0].label == "Second opinion (preview): agrees on 5 of the top 5 and 5 of the top 10"
    # #1 and #5 swap (4 places: moved), #2 and #4 are 2 apart (agree), the score's #6-#10 aren't the model's
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "AI #5" in html and "recommender #1" in html                           # on the top card; AI, recommender
    assert html.count('class="af-so-row af-so-moved"') == 2 and html.count('class="af-so-row af-so-score"') == 5
    assert "Agrees on" in html
    assert html.rindex("af-so-row af-so-moved") < html.index("af-so-row af-so-score")  # ranking order: model's picks first
    assert at.toggle(key="llm_rank_on").label == "Show second opinion"


# --- roles and the data behind the similarity (decisions.md 2026-12-08) -------------------------------------------

def landing(team_evidence, tmp_path, **session):
    """Home.py as `streamlit run` opens it: no page chosen."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "analog_finder" / "app" / "Home.py"), default_timeout=120)
    at.session_state["data_mode"] = "demo"
    at.session_state["evidence_path"] = str(team_evidence)
    at.session_state["scenario_out"] = str(tmp_path / "scenarios_out")
    for k, v in session.items():
        at.session_state[k] = v
    return at.run()


def test_forecaster_lands_on_the_similarity_ranking(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "forecaster")
    at = landing(team_evidence, tmp_path)
    assert not at.exception and at.title[0].value == "Find analogs"


def test_label_reviewer_sees_only_the_review_page(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "reviewer")
    at = landing(team_evidence, tmp_path)
    assert not at.exception and at.title[0].value == "Review label reads"
    assert not at.sidebar.selectbox                                                 # no scenario to pick
    text = " ".join([h.proto.body for h in at.get("html")] + [t.label for t in at.toggle]
                    + [str(x.value) for x in at.markdown] + [str(x.value) for x in at.caption])
    assert "Torevia" not in text                                                    # the forecast drug isn't shown
    for page in ["views/finder.py", "views/curve.py", "views/overview.py", "views/backtest.py"]:
        with pytest.raises(ValueError, match="Could not find a navigation page"):  # not registered for a reviewer
            at.switch_page(page)


def test_an_unknown_role_gets_the_smaller_view(monkeypatch):
    from analog_finder.app import state
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "admin")
    assert state.role() == "reviewer"
    monkeypatch.setenv("ANALOG_FINDER_ROLE", " Forecaster ")
    assert state.role() == "forecaster"
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "")
    assert state.fixed_role() is None                                               # blank: each user signs in


# --- sign in (decisions.md 2026-12-09) ----------------------------------------------------------------------------

def page_text(at):
    return " ".join([h.proto.body for h in at.get("html")] + [t.label for t in at.toggle]
                    + [str(x.value) for x in at.markdown] + [str(x.value) for x in at.caption]
                    + [str(x.value) for x in at.title] + [str(x.value) for x in at.subheader])


def sign_in(at, name, role):
    at.text_input(key="sign_in_name").input(name)
    return at.button(key=f"sign-in-{role}").click().run()


def test_the_app_opens_on_sign_in(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "")
    at = landing(team_evidence, tmp_path)
    assert not at.exception and at.title[0].value == "Analog Finder"
    assert "Torevia" not in page_text(at)                                           # a reviewer signs in here too
    for page in ["views/finder.py", "views/review.py"]:
        with pytest.raises(ValueError, match="Could not find a navigation page"):   # nothing else until signed in
            at.switch_page(page)


def test_signing_in_as_forecaster_opens_find_analogs(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "")
    at = sign_in(landing(team_evidence, tmp_path), "Joshua", "forecaster")
    assert not at.exception and at.title[0].value == "Find analogs"
    assert at.sidebar.text_input(key="reviewer").value == "Joshua"                 # saved with each decision
    assert at.button(key="switch-role")


def test_signing_in_as_reviewer_opens_the_review_page_only(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "")
    at = sign_in(landing(team_evidence, tmp_path), "Grace", "reviewer")
    assert not at.exception and at.title[0].value == "Review label reads"
    assert not at.sidebar.selectbox and "Torevia" not in page_text(at)
    with pytest.raises(ValueError, match="Could not find a navigation page"):
        at.switch_page("views/finder.py")


def test_signing_in_needs_a_name(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "")
    at = sign_in(landing(team_evidence, tmp_path), "  ", "forecaster")
    assert not at.exception and at.title[0].value == "Analog Finder"
    assert "Enter your name" in at.error[0].value


def test_switch_role_goes_back_to_sign_in_with_the_name(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "")
    at = sign_in(landing(team_evidence, tmp_path), "Joshua", "forecaster")
    at = at.button(key="switch-role").click().run()
    assert not at.exception and at.title[0].value == "Analog Finder"
    assert at.text_input(key="sign_in_name").value == "Joshua"
    at = sign_in(at, "Joshua", "reviewer")
    assert at.title[0].value == "Review label reads"


def test_a_fixed_role_skips_sign_in_and_cant_be_switched(team_evidence, tmp_path, monkeypatch):
    monkeypatch.setenv("ANALOG_FINDER_ROLE", "reviewer")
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
    assert "Not counted yet" in " ".join(c.value for c in at.caption)               # use_evidence is off


def test_check_reads_opens_the_review_page_on_that_analog(run_app, team_evidence):
    at = run_app("views/finder.py", team_evidence)
    first = shown(at)[0]
    at.button(key=f"reads-{first}").click().run()
    assert not at.exception and at.title[0].value == "Review label reads"
    assert at.text_input(key="analog").value and at.session_state["show"] == "all"
