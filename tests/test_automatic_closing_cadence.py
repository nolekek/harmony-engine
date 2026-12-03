"""Integration tests: real harmony and voicing, no fixed harmonic plan."""
import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.mark.parametrize(
    ("tonic", "mode", "meter", "pitches", "durations", "expected"),
    [
        ("D", "Minor", "2/4", [69, 65, 67, 64, 62, 61, 62],
         ["quarter", "quarter", "dotted_quarter", "eighth", "quarter", "quarter", "half"],
         ["II6", "II6", "K64"]),
        ("E", "Major", "6/8", [71, 69, 68, 66, 64],
         ["dotted_quarter", "dotted_quarter", "quarter", "eighth", "dotted_quarter"],
         ["K64"]),
    ],
)
def test_automatic_prepared_close(tonic, mode, meter, pitches, durations, expected):
    melody = [dict(pitch=p, duration=d) for p, d in zip(pitches, durations, strict=True)]
    key = dict(tonic=tonic, mode=mode)
    with TestClient(app) as client:
        response = client.post("/api/harmonize", json=dict(
            melody=melody, key=key, time_signature=meter, allow_secondary_dominants=False))
        response.raise_for_status()
        result = response.json()
        assert result["is_success"]
        assert any(e["reason"] == "closing_cadence" and e["found_plan"] for e in result["module_trace"])
        best = result["best_candidate"]
        chords = best["chords"]
        assert chords[-2:] in (["D", "T"], ["D7", "T"])
        assert chords[-len(expected)-2:-2] == expected
        assert [v["soprano"] for v in best["voicings"]] == pitches
        assert best["durations"] == durations
        assert all(not c.upper().startswith("DD") and "/" not in c for c in chords)
        grade = client.post("/api/grade", json={
            k: best[k] for k in ("chords", "voicings", "durations")
        } | dict(key=key, time_signature=meter))
        grade.raise_for_status()
        assert grade.json()["report"]["hard_violations_count"] == 0


def test_same_degrees_without_metric_support_do_not_trigger_closing_override():
    pitches = [71, 69, 68, 66, 64]
    durations = ["quarter", "quarter", "quarter", "eighth", "dotted_quarter"]
    with TestClient(app) as client:
        r = client.post("/api/harmonize", json=dict(
            melody=[dict(pitch=p, duration=d) for p, d in zip(pitches, durations, strict=True)],
            key=dict(tonic="E", mode="Major"), time_signature="6/8"))
        r.raise_for_status()
        data = r.json()
        assert data["is_success"]
        assert all(x["reason"] != "closing_cadence" for x in data["module_trace"])
