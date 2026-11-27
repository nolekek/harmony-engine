"""Printed textbook exceptions and neighboring forbidden cases, no blanket relaxation."""

import pytest

from src.harmony.rules.doubling import check_deceptive_vi_doubling, check_doubling
from src.harmony.rules.engine import RuleEngine, check_foreign_tones, check_syntax_rules
from src.harmony.rules.non_chord_tones import classify_nct
from src.harmony.rules.resolutions import check_d43_resolution, check_seventh_resolution
from src.harmony.rules.voice_leading import check_parallel_fifths_and_octaves


TONIC = (76, 72, 67, 48)
PASSING_D43 = (77, 71, 67, 50)
TONIC6 = (79, 72, 67, 52)


def ids(violations):
    return [v.rule_id for v in violations]


def test_complete_passing_d43_accepts_upward_seventh_and_unequal_fifths():
    context = dict(key="C Major", prev2_voicing=TONIC, prev2_chord="T")
    assert check_seventh_resolution(PASSING_D43, TONIC6, "D43", "T6", **context) == []
    assert check_d43_resolution(PASSING_D43, TONIC6, "D43", "T6", **context) == []
    assert check_parallel_fifths_and_octaves(PASSING_D43, TONIC6, "D43", "T6", **context) == []
    checked = RuleEngine().validate(PASSING_D43, TONIC6, "D43", "T6", **context)
    assert [v.rule_id for v in checked.violations if v.is_hard] == []


@pytest.mark.parametrize("prev2,previous", [(TONIC, "S"), (None, None), ((76, 72, 67, 36), "T")])
def test_upward_d43_exception_requires_tonic_and_passing_bass(prev2, previous):
    context = dict(key="C Major", prev2_voicing=prev2, prev2_chord=previous)
    assert "RESOLUTION_SEVENTH_DOWN" in ids(check_seventh_resolution(PASSING_D43, TONIC6, "D43", "T6", **context))
    assert "PARALLEL_DIM5_P5" in ids(check_parallel_fifths_and_octaves(PASSING_D43, TONIC6, "D43", "T6", **context))


def test_incomplete_d43_and_unrelated_parallel_fifths_are_not_exempted():
    incomplete = (74, 65, 59, 50)  # Audit's isolated example omits G; not a full D43.
    target = (72, 67, 60, 52)
    assert "RESOLUTION_SEVENTH_DOWN" in ids(check_seventh_resolution(
        incomplete, target, "D43", "T6", key="C Major", prev2_voicing=TONIC, prev2_chord="T"))
    assert "PARALLEL_FIFTHS" in ids(check_parallel_fifths_and_octaves((67, 60, 55, 48), (69, 62, 57, 50), "T", "II"))


def test_k64_second_beat_is_licensed_by_stronger_relative_metric_context():
    assert check_syntax_rules("S", "K64", is_downbeat=False,
                              metric_strength=2, next_metric_strength=1, next_chord="D") == []
    assert "CADENCE_K64_STRONG_BEAT" in ids(check_syntax_rules("S", "K64", is_downbeat=False))


@pytest.mark.parametrize("strength,next_strength,target", [(1, 3, "D"), (2, 2, "D7"), (2, 1, "T")])
def test_k64_relative_exception_does_not_allow_equal_weaker_or_wrong_target(strength, next_strength, target):
    assert "CADENCE_K64_STRONG_BEAT" in ids(check_syntax_rules(
        "S", "K64", is_downbeat=True, metric_strength=strength,
        next_metric_strength=next_strength, next_chord=target))


def test_anticipation_requires_weak_time_hold_and_next_chord_membership():
    assert classify_nct(64, 65, 65, {0, 4, 7}, next_chord_pcs={0, 5, 9}) == "anticipation"
    assert classify_nct(64, 65, 65, {0, 4, 7}) is None
    assert classify_nct(64, 65, 65, {0, 4, 7}, next_chord_pcs={2, 7, 11}) is None
    assert classify_nct(64, 65, 65, {0, 4, 7}, is_downbeat=True, next_chord_pcs={0, 5, 9}) is None
    assert classify_nct(64, 65, 64, {0, 4, 7}, next_chord_pcs={0, 5, 9}) == "neighbor"


def test_foreign_tone_accepts_anticipation_with_full_or_known_soprano_context():
    prev, curr, following = (64, 60, 55, 48), (65, 60, 55, 48), (65, 60, 57, 41)
    assert check_foreign_tones(curr, "T", "C Major", prev, following, next_chord="S") == []
    assert check_foreign_tones(curr, "T", "C Major", prev, next_chord="S", next_soprano_pitch=65) == []
    assert "FOREIGN_TONE" in ids(check_foreign_tones(curr, "T", "C Major", prev, following, next_chord="D"))
    assert "FOREIGN_TONE" in ids(check_foreign_tones(curr, "T", "C Major", prev, following, is_downbeat=True, next_chord="S"))


def test_major_inner_leading_tone_allows_vi_root_doubling_but_not_in_minor():
    previous, following = (74, 71, 67, 55), (72, 69, 64, 57)
    assert check_deceptive_vi_doubling(following, "D", "VI", "C Major", prev_voicing=previous) == []
    checked = RuleEngine().validate(previous, following, "D", "VI", key="C Major", is_final_chord=True)
    assert [v.rule_id for v in checked.violations if v.is_hard] == []
    assert "DOUBLING_DECEPTIVE_VI_THIRD" in ids(check_deceptive_vi_doubling(
        following, "D", "VI", "C Minor", prev_voicing=previous))


def test_vi_context_is_deferred_only_at_generation_then_checked_in_transition():
    following = (72, 69, 64, 57)
    assert "DOUBLING_DECEPTIVE_VI_THIRD" in ids(check_doubling(following, "VI", key="C Major", prev_chord="D"))
    assert "DOUBLING_DECEPTIVE_VI_THIRD" not in ids(check_doubling(
        following, "VI", key="C Major", prev_chord="D", defer_deceptive_doubling=True))
    assert "DOUBLING_DECEPTIVE_VI_THIRD" in ids(check_deceptive_vi_doubling(
        following, "D", "VI", "C Major", prev_voicing=(71, 67, 62, 55)))
    assert "DOUBLING_DECEPTIVE_VI_THIRD" in ids(check_deceptive_vi_doubling(
        following, "D7", "VI", "C Major", prev_voicing=(74, 71, 65, 55)))
