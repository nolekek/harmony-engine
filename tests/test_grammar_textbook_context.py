"""Textbook context reaches ordinary functional generation, not just validators."""

from src.harmony.core.types import Key, TimeSignature
from src.harmony.form import MelodyAnalyzer
from src.harmony.solver.viterbi import ViterbiSolver
from src.harmony.syntax.grammar import HarmonicGrammar
from src.harmony.syntax.planner import FunctionalHarmonyPlanner


def analyzed(pitches, meter="4/4"):
    return MelodyAnalyzer().analyze(
        [{"pitch": pitch, "duration": "quarter"} for pitch in pitches],
        TimeSignature.parse(meter), False, key="C Major")


def test_relative_k64_reaches_ordinary_plan_provider_on_second_triple_beat():
    analysis = analyzed([64, 64, 62, 60], "3/4")
    assert not analysis.context.melody[1]["is_downbeat"]
    plans = list(FunctionalHarmonyPlanner().iter_plans(analysis.context, Key.parse("C Major"), max_plans=60))
    paths = [[c.function for c in p.chords] for p in plans]
    assert ["T", "K64", "D", "T"] in paths
    result = ViterbiSolver().solve(analysis.context.melody, ["T", "K64", "D", "T"], "C Major")
    assert result.is_success


def test_k64_relative_metric_and_next_chord_are_part_of_syntax_cache_key():
    grammar = HarmonicGrammar()
    assert grammar.is_valid_syntax_transition("T", "K64", False,
                                             metric_strength=2, next_metric_strength=1, next_chord="D")
    assert not grammar.is_valid_syntax_transition("T", "K64", True,
                                                 metric_strength=1, next_metric_strength=3, next_chord="D")
    assert not grammar.is_valid_syntax_transition("T", "K64", True,
                                                 metric_strength=2, next_metric_strength=1, next_chord="T")
    # Legacy callers without relative coordinates retain their old contract.
    assert not grammar.is_valid_syntax_transition("T", "K64", False)
    assert grammar.is_valid_syntax_transition("T", "K64", True)


def test_relative_k64_candidate_rejects_equal_or_weaker_beat():
    grammar = HarmonicGrammar()
    assert "K64" in grammar.get_compatible_chords_for_pitch(64, next_pitch=62,
                        metric_strength=2, next_metric_strength=1)
    assert "K64" not in grammar.get_compatible_chords_for_pitch(64, is_downbeat=True, next_pitch=62,
                        metric_strength=1, next_metric_strength=3)
    assert "K64" not in grammar.get_compatible_chords_for_pitch(64, is_downbeat=True, next_pitch=62,
                        metric_strength=2, next_metric_strength=2)


def test_passing_d43_with_soprano_seventh_reaches_ordinary_planner_and_solver():
    analysis = analyzed([76, 77, 79, 74, 72])
    plans = list(FunctionalHarmonyPlanner().iter_plans(analysis.context, Key.parse("C Major"), max_plans=200))
    expected = ["T", "D43", "T6", "D", "T"]
    assert expected in [[c.function for c in plan.chords] for plan in plans]
    result = ViterbiSolver().solve(analysis.context.melody, expected, "C Major")
    assert result.is_success
    # The realized bass actually passes C-D-E; a label-only allowance is insufficient.
    assert [v.bass for v in result.voicings[:3]] == [48, 50, 52]


def test_d43_seventh_upward_admission_does_not_apply_to_other_inversions_or_leaps():
    grammar = HarmonicGrammar()
    rising = grammar.get_compatible_chords_for_pitch(77, next_pitch=79)
    assert "D43" in rising
    assert not {"D7", "D65", "D2"}.intersection(rising)
    assert "D43" not in grammar.get_compatible_chords_for_pitch(77, next_pitch=81)
    # A normally descending soprano seventh is also available in D43; its bass is V chord's fifth.
    assert "D43" in grammar.get_compatible_chords_for_pitch(77, next_pitch=76)
    assert "D2" not in grammar.get_compatible_chords_for_pitch(77, next_pitch=76)
