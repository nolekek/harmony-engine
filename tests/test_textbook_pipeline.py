"""Context propagation through candidate caches, realization and grading."""
from backend.grader import grade_satb_solution
from src.harmony.core.metric import MetricGrid
from src.harmony.core.types import Key
from src.harmony.rules.engine import check_syntax_rules
from src.harmony.solver.state_generator import clear_candidate_cache, generate_candidate_voicings
from src.harmony.solver.viterbi import ViterbiSolver
from src.harmony.form import MelodyAnalyzer
from src.harmony.core.types import TimeSignature
from src.harmony.syntax.planner import FunctionalHarmonyPlanner


def test_anticipation_candidate_cache_distinguishes_next_harmony():
    clear_candidate_cache()
    kwargs = dict(soprano_pitch=65, chord="T", key="C Major", prev_soprano=64,
                  next_soprano=65, is_downbeat=False)
    assert generate_candidate_voicings(**kwargs, next_chord="S")
    assert not generate_candidate_voicings(**kwargs, next_chord="D")
    assert not generate_candidate_voicings(**kwargs)
    assert generate_candidate_voicings(**kwargs, next_chord="S")


def test_anticipation_reaches_regular_planner_and_real_solver():
    melody = [{"pitch": p, "duration": "quarter"} for p in [64,65,65,62,60]]
    analysis = MelodyAnalyzer().analyze(melody, TimeSignature.parse("4/4"), False)
    paths = [[c.function for c in p.chords] for p in FunctionalHarmonyPlanner().iter_plans(
        analysis.context, Key.parse("C Major"), max_plans=300)]
    expected = ["T", "T", "S", "D", "T"]
    assert expected in paths
    result = ViterbiSolver().solve(analysis.context.melody, expected, "C Major")
    assert result.is_success
    report = grade_satb_solution(result.voicings, "C Major", expected, durations=["quarter"]*5)
    assert not any(v["rule_id"] == "FOREIGN_TONE" for v in report.violations)


def test_four_two_relative_accent_preserves_third_half_note():
    rows = MetricGrid("4/2", durations=["half"]*4).to_list()
    assert [r["metric_strength"] for r in rows] == [3,1,2,1]
    assert not check_syntax_rules("T", "K64", metric_strength=rows[2]["metric_strength"],
                                next_metric_strength=rows[3]["metric_strength"], next_chord="D")


def test_deceptive_vi_candidate_deferred_then_real_transition_and_grader_validate():
    following = (72,69,64,57)
    candidates = generate_candidate_voicings(72, "VI", "C Major", prev_chord="D")
    assert following in [tuple(v) for v in candidates]
    report = grade_satb_solution([(74,71,67,55),following], "C Major", ["D","VI"])
    assert report.is_valid
    bad = grade_satb_solution([(71,67,62,55),following], "C Major", ["D","VI"])
    assert any(v["rule_id"] == "DOUBLING_DECEPTIVE_VI_THIRD" for v in bad.violations)


def test_grader_retains_optional_and_short_chord_list_contract():
    for chords in [None, ["T"]]:
        assert grade_satb_solution([(72,67,64,48)]*3, "C Major", chords).is_valid


def test_equal_bar_start_accents_do_not_license_k64_in_real_solver():
    notes = [{"pitch":p,"duration":"whole"} for p in [64,64,62,60]]
    result = ViterbiSolver().solve(notes,["T","K64","D","T"],"C Major")
    assert not result.is_success
    assert any("CADENCE_K64_STRONG_BEAT" in d.get("blocking_rules", {}) for d in result.diagnostics)


def test_incomplete_vi_does_not_use_inner_leading_tone_exception():
    report = grade_satb_solution([(62,59,55,43),(69,64,57,45)],"C Major",["D","VI"])
    assert any(v["rule_id"] == "DOUBLING_DECEPTIVE_VI_THIRD" for v in report.violations)
