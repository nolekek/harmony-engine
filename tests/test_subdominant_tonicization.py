"""Regression taken from Kholopov, Harmony Exercises, p. 20, no. 54."""

from fastapi.testclient import TestClient

from backend.main import app
from src.harmony.core.types import Key, Voicing
from src.harmony.rules.chromatic import check_false_relation
from src.harmony.syntax.grammar import HarmonicGrammar


def test_minor_raised_third_can_tonicize_subdominant():
    grammar = HarmonicGrammar(Key("F", "Minor"))
    assert "D/IV" in grammar.get_compatible_chords_for_pitch(69, next_pitch=70)
    assert "D/IV" not in grammar.get_compatible_chords_for_pitch(69, next_pitch=68)
    assert "D/IV" not in grammar.get_compatible_chords_for_pitch(69, is_final_cadence=True)


def test_subdominant_context_distinguishes_diatonic_and_chromatic_semitones():
    key = Key("F", "Minor")
    local_dominant = Voicing(69, 65, 60, 53)
    subdominant = Voicing(73, 65, 58, 46)
    assert not check_false_relation(subdominant, local_dominant, key, "S", "D/IV")
    assert not check_false_relation(local_dominant, subdominant, key, "D/IV", "S")

    # A-flat in the alto vs. A-natural in the soprano is still переченье.
    tonic = Voicing(72, 68, 60, 53)
    assert any(v.is_hard and v.rule_id == "FALSE_RELATION_PERECHENIE"
               for v in check_false_relation(tonic, local_dominant, key, "T", "D/IV"))


def test_holopov_54_excerpt_through_real_harmonization_endpoint():
    # End of bar 10 and all of bar 11: B-flat D-flat A-natural | B-flat G-flat G-flat.
    pitches = [70, 73, 69, 70, 78, 78]
    durations = ["eighth", "quarter", "quarter", "quarter", "quarter", "quarter"]
    request = {
        "key": {"tonic": "F", "mode": "Minor"},
        "time_signature": "3/4",
        "melody": [
            {"pitch": pitch, "duration": length, "is_downbeat": i == 3}
            for i, (pitch, length) in enumerate(zip(pitches, durations, strict=True))
        ],
        "relax_hard_gates": False,
    }
    with TestClient(app) as client:
        response = client.post("/api/harmonize", json=request)
        assert response.status_code == 200
        output = response.json()
        assert output["is_success"], output.get("error")
        chosen = output["best_candidate"]
        assert chosen["chords"][2] == "D/IV"
        assert chosen["chords"][3] in {"S", "S6"}
        assert [v["soprano"] for v in chosen["voicings"]] == pitches

        blocked = client.post("/api/harmonize", json={**request, "allow_secondary_dominants": False})
        assert blocked.status_code == 200
        assert not blocked.json()["is_success"]
        assert blocked.json()["error"]["code"] == "SECONDARY_DOMINANTS_DISABLED"
