import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from src.harmony.core.types import Key, Voicing
from src.harmony.export.musicxml import midi_to_pitch_element
from src.harmony.rules.engine import RuleEngine
from src.harmony.syntax.grammar import HarmonicGrammar


MEDIANT_GATE = "SYNTAX_NO_CONSECUTIVE_III6"


def test_macro_admits_only_same_mediant_rearticulation_on_proven_weak_beat():
    planner = HarmonicGrammar()
    assert planner.is_valid_syntax_transition("III", "III", False, metric_strength=1, rearticulation=True)
    assert not planner.is_valid_syntax_transition("III", "III", False, metric_strength=1)
    assert not planner.is_valid_syntax_transition("III", "III", False, rearticulation=True)
    assert not planner.is_valid_syntax_transition("III", "III6", False, metric_strength=1, rearticulation=True)


@pytest.mark.parametrize(
    ("curr", "fn", "metric", "accented", "boundary", "blocked"),
    [
        (Voicing(72, 65, 57, 53), "III", 0, False, False, False),
        (Voicing(72, 65, 57, 53), "III", 1, False, False, False),
        (Voicing(72, 65, 57, 53), "III", None, False, False, True),
        (Voicing(72, 65, 57, 53), "III", 1, True, False, True),
        (Voicing(72, 65, 57, 53), "III", 2, False, False, True),
        (Voicing(72, 65, 57, 53), "III", 3, False, False, True),
        (Voicing(72, 65, 57, 53), "III", 1, False, True, True),
        (Voicing(72, 69, 57, 53), "III", 1, False, False, True),
        (Voicing(77, 72, 57, 53), "III", 1, False, False, True),
        (Voicing(72, 65, 57, 45), "III6", 1, False, False, True),
    ],
)
def test_realization_checks_actual_harmonic_identity(curr, fn, metric, accented, boundary, blocked):
    previous = Voicing(72, 65, 57, 53)
    result = RuleEngine().validate(
        previous, curr, prev_chord="III", curr_chord=fn, key=Key("D", "MinorHarmonic"),
        is_downbeat=accented, metric_strength=metric, phrase_boundary=boundary,
    )
    assert any(v.rule_id == MEDIANT_GATE for v in result.violations) is blocked


def _soprano(measure):
    return [n for n in measure.findall("note") if n.findtext("voice") == "1"]


def test_http_preserves_repeated_soprano_attacks_and_tonicizes_the_dominant():
    key = {"tonic": "D", "mode": "MinorHarmonic"}
    # Five different situations in one compact fixture: raised VII, applied
    # dominant, weak rearticulation, a different chord in the next bar, cadence.
    pitches = [74, 73, 74, 69, 68, 69, 74, 72, 72, 70, 67, 64, 61, 62]
    durations = ["quarter"] * len(pitches)
    durations[3:5] = ["eighth", "eighth"]
    durations[-1] = "half"
    melody = [{"pitch": p, "duration": d} for p, d in zip(pitches, durations, strict=True)]
    with TestClient(app) as client:
        res = client.post("/api/harmonize", json={
            "melody": melody, "key": key, "time_signature": "2/4", "relax_hard_gates": False,
        })
        assert res.status_code == 200
        result = res.json()
        assert result["is_success"], result["error"]
        best = result["best_candidate"]
        assert [v["soprano"] for v in best["voicings"]] == pitches
        assert best["durations"] == durations
        assert best["chords"][4] in {"DD", "DD7"}
        assert best["chords"][5] in {"D", "D6", "D7", "D65", "D43", "D2"}
        assert best["chords"][7] == best["chords"][8] in {"III", "III6"}
        assert best["voicings"][7] == best["voicings"][8]
        grade = client.post("/api/grade", json={
            "key": key, "time_signature": "2/4", "durations": durations,
            "voicings": best["voicings"], "chords": best["chords"],
        })
        assert grade.status_code == 200
        assert grade.json()["report"]["hard_violations_count"] == 0

    root = ET.fromstring(best["musicxml"])
    first_bar, second_bar = root.findall("./part/measure")[:2]
    assert [(n.findtext("pitch/step"), n.findtext("pitch/alter")) for n in _soprano(first_bar)] == [
        ("D", None), ("C", "1"),
    ]
    assert [(n.findtext("pitch/step"), n.findtext("pitch/alter")) for n in _soprano(second_bar)] == [
        ("D", None), ("A", None), ("G", "1"),
    ]
    repeated = _soprano(root.find("./part/measure[@number='4']"))
    assert [(n.findtext("pitch/step"), n.findtext("type")) for n in repeated] == [
        ("C", "quarter"), ("C", "quarter"),
    ]
    assert all(not n.findall("tie") for n in repeated)
    assert "G#4 (68)" in best["ascii_score"]


def test_applied_dominant_spelling_crosses_octave_without_changing_pitch():
    pitch = midi_to_pitch_element(72, 3, "F#", "MinorHarmonic", spelling_chord="DD")
    assert (pitch.findtext("step"), pitch.findtext("alter"), pitch.findtext("octave")) == ("B", "1", "4")
    generic = midi_to_pitch_element(68, -1, "D", "MinorHarmonic", spelling_chord="N")
    assert (generic.findtext("step"), generic.findtext("alter")) == ("A", "-1")
