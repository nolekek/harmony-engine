"""Exercise the real strict SATB frontier with the opening from Holopov #54."""

from time import perf_counter

from fastapi.testclient import TestClient

from backend.main import app

from src.harmony.contracts import HarmonicPlan
from src.harmony.core.types import Chord, Key, TimeSignature
from src.harmony.form import MelodyAnalyzer
from src.harmony.rules.engine import RuleEngine
from src.harmony.solver.reachable import find_reachable_plan
from src.harmony.solver.viterbi import ViterbiSolver
from src.harmony.syntax.planner import FunctionalHarmonyPlanner
from src.harmony.workflow import _proven_failed_prefix


def opening():
    key = Key("F", "Minor")
    melody = [
        {"pitch": pitch, "duration": duration, "is_downbeat": i == 1}
        for i, (pitch, duration) in enumerate(
            zip((72, 65, 67, 68, 72), ("quarter", "dotted_quarter", "eighth", "eighth", "eighth"), strict=True)
        )
    ]
    context = MelodyAnalyzer().analyze(melody, TimeSignature.parse("3/4"), False, profile="rest", key=key).context
    bad = HarmonicPlan(tuple(map(Chord, ("T", "S6", "D6", "T", "T"))), "test")
    return key, context, bad


def test_recovery_backtracks_to_a_real_strict_voicing():
    key, context, bad = opening()
    solver = ViterbiSolver()
    rejected = solver.solve(context.melody, bad.chords, key=key)
    assert not rejected.is_success
    assert rejected.diagnostics[0]["step"] == 1

    grammar, options = FunctionalHarmonyPlanner.recovery_options(context, key, (bad,))
    repaired = find_reachable_plan(
        context, key, grammar, options, engine=RuleEngine(),
        allow_adjacent_unisons=False, deadline=float("inf"), max_states=1000,
    )
    assert repaired is not None
    assert repaired.chords[:3] != bad.chords[:3]
    result = solver.solve(context.melody, repaired.chords, key=key)
    assert result.is_success
    assert not result.had_relaxed_violations
    assert [v.soprano for v in result.voicings] == [n["pitch"] for n in context.melody]


def test_aborted_recovery_does_not_poison_the_next_search():
    key, context, bad = opening()
    grammar, options = FunctionalHarmonyPlanner.recovery_options(context, key, (bad,))
    def search(deadline, states):
        return find_reachable_plan(
            context, key, grammar, options, engine=RuleEngine(),
            allow_adjacent_unisons=False, deadline=deadline, max_states=states,
        )
    assert search(perf_counter() - 1, 1000) is None
    assert search(float("inf"), 0) is None
    assert search(float("inf"), 1000) is not None


def test_published_exercise_opening_uses_recovery_through_http():
    # Holopov no. 58: opening through the first note of the sixth bar.
    events = (
        (64, "dotted_eighth", False),
        (71, "sixteenth", False),
        (70, "quarter", True),
        (69, "dotted_quarter", False),
        (68, "eighth", False),
        (68, "quarter", True),
        (66, "dotted_quarter", False),
        (68, "eighth", False),
        (64, "dotted_quarter", True),
        (68, "eighth", False),
        (66, "eighth", False),
        (61, "eighth", False),
        (63, "half", True),
        (71, "quarter", False),
        (71, "quarter", True),
        (76, "quarter", False),
    )
    melody = [{"pitch": p, "duration": d, "is_downbeat": downbeat} for p, d, downbeat in events]
    key = {"tonic": "E", "mode": "Major"}
    with TestClient(app) as client:
        output = client.post("/api/harmonize", json={"melody": melody, "key": key, "time_signature": "3/4"}).json()
        assert output["is_success"], output.get("error")
        assert any(item["reason"] == "reachable_prefix_search" and item["found_plan"] for item in output["module_trace"])
        assert any(item["reason"] == "known_unreachable_prefix" for item in output["module_trace"])
        candidate = output["best_candidate"]
        assert [voice["soprano"] for voice in candidate["voicings"]] == [event[0] for event in events]
        grade = client.post("/api/grade", json={
            "voicings": candidate["voicings"], "chords": candidate["chords"],
            "durations": candidate["durations"], "key": key, "time_signature": "3/4",
        }).json()["report"]
        assert grade["hard_violations_count"] == 0

def test_failed_prefix_includes_the_chord_that_permits_anticipation():
    pitches = (64, 65, 60, 60)
    durations = ("quarter", "dotted_quarter", "eighth", "half")
    melody = [{"pitch": pitch, "duration": duration} for pitch, duration in zip(pitches, durations, strict=True)]
    solver = ViterbiSolver()
    bad = HarmonicPlan(tuple(map(Chord, ("T", "II6", "II6", "D"))), "test")
    good = HarmonicPlan(tuple(map(Chord, ("T", "II6", "II6", "T"))), "test")
    rejected = solver.solve(melody, bad.chords, key="C Major")
    assert rejected.diagnostics[0]["step"] == 2
    prefix = _proven_failed_prefix(rejected, bad)
    assert prefix == bad.chords
    assert good.chords[:len(prefix)] != prefix
    assert solver.solve(melody, good.chords, key="C Major").is_success
