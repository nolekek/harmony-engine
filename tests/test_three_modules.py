"""Behavioral checks for form hypotheses and cross-module revisions."""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.main import app
from src.harmony.form import MelodyAnalyzer
from src.harmony.core.types import Chord, TimeSignature
from src.harmony.pipeline import Harmonizer
from src.harmony.solver.viterbi import SolverResult
from src.harmony.workflow import ThreeModuleWorkflow


def test_form_covers_every_event_without_overlap_and_preserves_music():
    melody = [{"pitch": p, "duration": d} for p, d in
              [(60, "quarter"), (62, "quarter"), (64, "half"), (67, "quarter"), (65, "quarter"), (60, "whole")]]
    result = MelodyAnalyzer().analyze(melody, TimeSignature.parse("4/4"), False)
    assert result.context.melody[3]["phrase_boundary"]
    assert [(p.start, p.end) for p in result.phrases] == [(0, 3), (3, 6)]
    assert [n["pitch"] for n in result.context.melody] == [n["pitch"] for n in melody]
    assert sum(x["duration_quarters"] for x in result.context.metric_info) == 10
    assert result.summary()["cadence_windows"][-1]["end"] == 6


def test_explicit_false_and_alias_survive_all_revisions():
    melody = [{"pitch": 60, "duration": "quarter"}, {"pitch": 62, "duration": "half"},
              {"pitch": 64, "phrase_boundary": False}, {"pitch": 65, "is_phrase_boundary": True},
              {"pitch": 67}, {"pitch": 60}]
    for revision in range(3):
        result = MelodyAnalyzer().analyze(melody, TimeSignature.parse("3/4"), False, revision=revision)
        assert result.context.melody[2]["phrase_boundary"] is False
        assert result.context.melody[3]["phrase_boundary"] is True


def test_reanalysis_changes_uncertain_form_not_explicit_decisions():
    melody = [{"pitch": p, "duration": "quarter"} for p in [60, 62, 64, 60, 62, 64, 67]]
    analyzer = MelodyAnalyzer()
    first = analyzer.analyze(melody, TimeSignature.parse("4/4"), False)
    final = analyzer.analyze(melody, TimeSignature.parse("4/4"), False, revision=2)
    assert first.summary()["boundaries"] != final.summary()["boundaries"]


class RejectingSolver:
    def __init__(self):
        self.calls = []

    def solve(self, **kwargs):
        self.calls.append(kwargs)
        return SolverResult(is_success=False, voicings=None, total_cost=float("inf"),
                            diagnostics=[{"step": 1, "blocking_rules": {"TEST_BLOCKER": 1}}])


def test_notes_request_new_functions_then_planner_requests_reanalysis():
    owner = Harmonizer(solver=RejectingSolver())
    result = owner.harmonize([60, 62, 64, 60, 62, 64, 67], "C Major", max_plans=2)
    assert not result.is_success
    assert any(s["from"] == "notes" and s["to"] == "functions" for s in result.module_trace)
    assert any(s["from"] == "functions" and s["to"] == "analysis" for s in result.module_trace)
    assert result.search_status == "revision_limit"
    assert not any(c.get("relax_hard_gates") for c in owner.solver.calls)


def test_no_plans_requests_analysis_and_stops_without_infinite_recursion():
    owner = Harmonizer(solver=RejectingSolver())
    owner._replan = lambda **kwargs: None
    workflow = ThreeModuleWorkflow(owner)
    workflow.planner = SimpleNamespace(iter_plans=lambda *args, **kwargs: iter(()))
    result = workflow.run([60, 62, 60], "C Major")
    assert not result.is_success
    assert len([s for s in result.module_trace if s["reason"] == "no_plan"]) == 2
    assert owner.solver.calls == []


def test_explicit_chords_are_never_replaced_or_reanalyzed():
    solver = RejectingSolver()
    result = Harmonizer(solver=solver).harmonize([67, 60], "C Major", chords=["D", "T"])
    assert len(solver.calls) == 1
    assert [c.function for c in solver.calls[0]["chords"]] == ["D", "T"]
    assert not any(s["to"] == "analysis" for s in result.module_trace)


def test_deadline_exhaustion_does_not_claim_music_is_impossible():
    solver = RejectingSolver()
    result = ThreeModuleWorkflow(Harmonizer(solver=solver)).run([60], "C Major", deadline=0)
    assert result.search_status == "budget_exhausted"
    assert not result.is_success
    assert solver.calls == []


def test_api_exposes_real_modules_and_persists_explicit_boundary():
    payload = {"melody": [{"pitch": 64}, {"pitch": 65}, {"pitch": 67, "phrase_boundary": False},
                           {"pitch": 64}, {"pitch": 62}, {"pitch": 60}],
               "key": {"tonic": "C", "mode": "Major"}}
    with TestClient(app) as client:
        response = client.post("/api/harmonize", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["is_success"]
    assert data["analysis"]["phrases"]
    assert 2 not in data["analysis"]["boundaries"]
    assert data["module_trace"][-1]["reason"] == "solved"
    assert data["best_candidate"]["musicxml"]


def test_plan_provider_filters_secondary_dominants_in_python_profile():
    from src.harmony.syntax.planner import FunctionalHarmonyPlanner
    analysis = MelodyAnalyzer().analyze([60], TimeSignature.parse("4/4"), False)
    grammar = SimpleNamespace(generate_plans=lambda **kwargs: [[Chord("DD")]])
    assert list(FunctionalHarmonyPlanner(grammar).iter_plans(
        analysis.context, None, max_plans=1, allow_secondary_dominants=False)) == []


def test_reanalysis_rescues_plan_with_real_note_solver():
    class SinglePhraseGrammar:
        def generate_plans(self, melody, key, max_plans):
            return [] if any(n.get("phrase_boundary") for n in melody) else [[Chord("T") for _ in melody]]
    # A controlled planner accepts a single phrase; analyzer initially mistakes
    # the repeated three-note motif for a new phrase. Real SATB solver realizes
    # the revised plan, rather than a mocked success response.
    result = Harmonizer(grammar=SinglePhraseGrammar()).harmonize([60, 64, 67, 60, 64, 67, 60], "C Major")
    assert result.is_success
    assert result.analysis["revision"] == 1
    assert any(s["reason"] == "no_plan" for s in result.module_trace)
    assert len(result.best_solution.voicings) == 7


def test_form_windows_reorder_legal_function_plans():
    from src.harmony.syntax.planner import FunctionalHarmonyPlanner
    analysis = MelodyAnalyzer().analyze(
        [{"pitch": 60}, {"pitch": 64}, {"pitch": 67}, {"pitch": 60, "phrase_boundary": True}, {"pitch": 60}],
        TimeSignature.parse("4/4"), False)
    weak = [Chord(c) for c in ["T", "T", "S", "T", "T"]]
    closed = [Chord(c) for c in ["T", "D", "T", "T", "T"]]
    grammar = SimpleNamespace(generate_plans=lambda **kwargs: [weak, closed])
    plans = list(FunctionalHarmonyPlanner(grammar).iter_plans(analysis.context, None, max_plans=2))
    assert plans[0].chords == tuple(closed)


def test_rest_profile_preserves_secondary_accents_and_range_flag():
    analyzer = MelodyAnalyzer()
    notes = [{"pitch": 59, "duration": "quarter"}] * 4
    rest = analyzer.analyze(notes, TimeSignature.parse("4/4"), False, profile="rest")
    python = analyzer.analyze(notes, TimeSignature.parse("4/4"), False)
    assert [n["is_downbeat"] for n in rest.context.melody] == [True, False, True, False]
    assert rest.context.effective_extended_ranges is False
    assert python.context.effective_extended_ranges is True


def test_budget_expiry_is_not_misreported_as_secondary_dominant_impossibility(monkeypatch):
    from backend import service
    service.clear_service_cache()
    monkeypatch.setattr(service, "HARMONIZE_TIMEOUT_SEC", 0)
    result = service.HarmonizationService().harmonize({"melody": [{"pitch": 60}], "allow_secondary_dominants": False})
    assert result["search_status"] == "budget_exhausted"
    assert result["error"]["code"] != "SECONDARY_DOMINANTS_DISABLED"


def test_expiry_during_local_repair_is_budget_exhausted(monkeypatch):
    from src.harmony import workflow as module
    clock = [0.0]
    monkeypatch.setattr(module.time, "perf_counter", lambda: clock[0])
    owner = Harmonizer(solver=RejectingSolver())
    def repair(**kwargs):
        clock[0] = 10.0
        return None
    owner._replan = repair
    result = ThreeModuleWorkflow(owner).run([60], "C Major", deadline=1)
    assert result.search_status == "budget_exhausted"
