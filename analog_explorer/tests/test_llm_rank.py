"""The model's blind ranking (llm_rank.md): offline, on the shared finder fixtures, with FakeLLM answers."""
import pytest

from analog_explorer import llm
from analog_explorer.finder import embed, filters, llm_rank, score

WEIGHTS = {"text": 1.0, "atc4": 0.25, "atc3": 0.25, "area": 0.1, "line_of_therapy": 1.0, "dosing_frequency": 1.0,
           "n_competitors": 1.0, "order_of_entry": 0.0}
# The model's answer: o03 first, an ID that isn't a candidate, a repeat, then three more
ANSWER = {"ranking": [{"analog_id": "o03_oral", "reason": "Same disease, schizophrenia, oral tablet."},
                      {"analog_id": "o01_oral", "reason": "Same class and disease."},
                      {"analog_id": "zzz_oral", "reason": "Made up."},
                      {"analog_id": "o01_oral", "reason": "Again."},
                      {"analog_id": "o02_oral", "reason": "Schizophrenia and bipolar I."},
                      {"analog_id": "o05_oral", "reason": "Nervous system, depression."},
                      {"analog_id": "o06_oral", "reason": "Migraine."}]}


@pytest.fixture
def ranked(finder_tables, schizo_target):
    c = filters.candidates(finder_tables, schizo_target)
    e = embed.embed(c, None, schizo_target, finder_tables["analog_features"], embed.TfidfEmbedder())
    return c, score.score(c, e, None, schizo_target, WEIGHTS, use_evidence=False)


def fake():
    return llm.FakeLLM({"blind_ranking": ANSWER})


def test_the_model_sees_drug_information_but_no_scores(ranked, schizo_target):
    cands, scores = ranked
    text = llm_rank.prompt(schizo_target, cands, 10)
    assert "ID: o01_oral" in text and "Name: Oone" in text and "schizophrenia" in text
    assert "N05AX Other antipsychotics" in text and "oral, tablet" in text
    for word in ("similarity", "score", "0.") + tuple(f"#{r}" for r in scores["rank"]):
        assert word not in text.lower().split("candidates:")[1], word          # nothing from the score
    ids = [line[4:] for line in text.splitlines() if line.startswith("ID: ")]
    assert ids == sorted(ids) and ids != list(scores.analog_id)                 # analog_id order, not the score's


def test_evidence_only_when_use_evidence_is_on(ranked, schizo_target):
    cands, _ = ranked
    assert "Line of therapy" not in llm_rank.prompt(schizo_target, cands, 10)
    on = llm_rank.prompt(schizo_target, cands, 10, use_evidence=True)
    assert "Line of therapy: later" in on and "Branded competitors at launch: 6" in on


def test_no_key_is_an_error_not_a_made_up_ranking(ranked, schizo_target, monkeypatch):
    monkeypatch.setattr(llm, "env", lambda name, default=None: None)
    with pytest.raises(llm_rank.RankError, match="GEMINI_API_KEY"):
        llm_rank.rank(schizo_target, ranked[0])


def test_answer_is_cleaned_and_cut_to_top_n(ranked, schizo_target):
    out = llm_rank.rank(schizo_target, ranked[0], fake(), top_n=4)
    assert [p["analog_id"] for p in out.picks] == ["o03_oral", "o01_oral", "o02_oral", "o05_oral"]
    assert [p["model_rank"] for p in out.picks] == [1, 2, 3, 4]
    assert out.problems == ["zzz_oral: not a candidate", "o01_oral: listed twice"]
    assert (out.model, out.top_n, out.n_candidates) == ("fake", 4, 12)


def test_an_answer_with_no_candidate_is_an_error(ranked, schizo_target):
    bad = llm.FakeLLM({"blind_ranking": {"ranking": [{"analog_id": "nope", "reason": ""}]}})
    with pytest.raises(llm_rank.RankError, match="named no candidate"):
        llm_rank.rank(schizo_target, ranked[0], bad)


def test_cached_so_the_same_question_is_asked_once(ranked, schizo_target, tmp_path):
    llm_rank.rank(schizo_target, ranked[0], fake(), cache_dir=tmp_path, scenario="s")
    assert not (tmp_path / "llm_rank").exists()                                 # a fake answer is never cached
    model = fake()
    model.name = "gemini:test"
    first = llm_rank.rank(schizo_target, ranked[0], model, cache_dir=tmp_path, scenario="s")
    again = llm_rank.rank(schizo_target, ranked[0], model, cache_dir=tmp_path, scenario="s")
    assert len(model.calls) == 1 and again.picks == first.picks
    llm_rank.rank(schizo_target, ranked[0], model, top_n=3, cache_dir=tmp_path, scenario="s")
    assert len(model.calls) == 2                                                # a different question


def test_compare_the_two_rankings(ranked, schizo_target):
    cands, scores = ranked
    out = llm_rank.rank(schizo_target, cands, fake(), top_n=5)
    table, s = llm_rank.compare(scores, out, top_k=3)
    score_rank = scores.set_index("analog_id")["rank"]
    assert list(table.analog_id[:5]) == ["o03_oral", "o01_oral", "o02_oral", "o05_oral", "o06_oral"]
    assert list(table.score_rank[:5]) == [score_rank[a] for a in table.analog_id[:5]]
    score_top5 = set(scores.nsmallest(5, "rank").analog_id)
    assert set(table.analog_id) == set(table.analog_id[:5]) | score_top5       # model's picks + score's top 5
    assert (table["where"] == "score only").sum() == len(score_top5 - set(table.analog_id[:5]))
    assert table.model_rank.isna().sum() == (table["where"] == "score only").sum()
    assert s["overlap_top_n"] == len(score_top5 & set(table.analog_id[:5]))
    assert s["overlap_top_k"] == len({"o03_oral", "o01_oral", "o02_oral"} & set(scores.nsmallest(3, "rank").analog_id))
    assert -1 <= s["spearman"] <= 1 and s["median_score_rank"] == sorted(table.score_rank[:5])[2]


def test_identical_rankings_agree_fully(ranked, schizo_target):
    cands, scores = ranked
    same = llm.FakeLLM({"blind_ranking": {"ranking": [{"analog_id": a, "reason": "r"}
                                                      for a in scores.nsmallest(5, "rank").analog_id]}})
    _, s = llm_rank.compare(scores, llm_rank.rank(schizo_target, cands, same, top_n=5), top_k=5)
    assert (s["overlap_top_k"], s["overlap_top_n"], s["spearman"], s["median_score_rank"]) == (5, 5, 1.0, 3)


@pytest.mark.parametrize("where, model, score, want", [
    ("both", 1, 1, "agrees"), ("both", 1, 3, "agrees"), ("both", 1, 4, "moved up"), ("both", 6, 3, "moved down"),
    ("model only", 7, 12, "model only"), ("score only", None, 8, "score only")])
def test_a_difference_is_one_top_list_only_or_3_places_apart(where, model, score, want):
    assert llm_rank.kind(where, model, score) == want


def test_compare_counts_the_differences(ranked, schizo_target):
    cands, scores = ranked
    table, s = llm_rank.compare(scores, llm_rank.rank(schizo_target, cands, fake(), top_n=5), top_k=3)
    assert s["n_differences"] == (table.kind != "agrees").sum() and set(table.kind) <= set(llm_rank.KINDS)
