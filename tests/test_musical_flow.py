"""Automatic harmonization, not a pre-filled fixture chord plan."""
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from src.harmony.core.types import Chord, Key, Voicing
from src.harmony.rules.resolutions import check_secondary_dominant_resolution


def _run(client, key, time_signature, score, *, secondary=True):
    names = {"e": "eighth", "q": "quarter", "d": "dotted_quarter", "h": "half"}
    durations = [names[unit] for _, unit in score]
    response = client.post("/api/harmonize", json={
        "key": key, "time_signature": time_signature, "allow_secondary_dominants": secondary,
        "melody": [{"pitch": p, "duration": dur} for (p, _), dur in zip(score, durations, strict=True)],
    })
    response.raise_for_status()
    result = response.json()
    assert result["is_success"], result["error"]
    candidate = result["best_candidate"]
    assert [v["soprano"] for v in candidate["voicings"]] == [p for p, _ in score]
    assert candidate["durations"] == durations
    grade = client.post("/api/grade", json={
        "key": key, "time_signature": time_signature,
        **{k: candidate[k] for k in ("chords", "voicings", "durations")},
    })
    grade.raise_for_status()
    assert grade.json()["report"]["hard_violations_count"] == 0
    return candidate, result["module_trace"]


def test_rearticulated_dominant_is_inverted_if_it_smooths_a_minor_phrase():
    pitches = [74, 73, 74, 76, 76, 77, 74, 73, 69, 67, 65, 64, 65, 67, 64, 62, 61, 62]
    score = list(zip(pitches, "eeqqqqqhqqeeqdeqqh", strict=True))
    with TestClient(app) as client:
        best, trace = _run(client, {"tonic": "D", "mode": "MinorHarmonic"}, "2/4", score)
    assert best["chords"][:5] == ["T", "T", "T", "D6", "D6"]
    assert len({v["bass"] for v in best["voicings"][:3]}) == 1
    assert best["chords"][-3:] == ["K64", "D", "T"]
    flow = next(e for e in trace if e["reason"] == "harmonic_rhythm_preferred")
    assert flow["new_motion"] < flow["old_motion"]
    root = ET.fromstring(best["musicxml"])
    first_notes = root.findall("./part/measure[@number='1']/note[voice='1']")
    assert first_notes[1].findtext("pitch/step") == "C"
    assert first_notes[1].findtext("pitch/alter") == "1"


@pytest.mark.parametrize("secondary", [True, False])
@pytest.mark.parametrize("brief", [True, False])
def test_applied_mediant_and_submediant_depend_on_the_local_goal(secondary, brief):
    if brief:
        pitches = [71, 72, 73, 75, 76, 71, 69, 68, 66, 67, 68, 73, 71, 70, 71, 68, 66, 64]
        score = list(zip(pitches, "qeeeeqedqeqeqedqed", strict=True))
        mediant = 9
    else:
        pitches = [71, 72, 73, 76, 71, 69, 68, 66, 67, 68, 73, 71, 70, 71, 68, 66, 64]
        score = list(zip(pitches, "qeqeqedqeqeqedqed", strict=True))
        mediant = 8
    with TestClient(app) as client:
        best, trace = _run(client, {"tonic": "E", "mode": "Major"}, "6/8", score, secondary=secondary)
    if not secondary:
        assert all("/" not in symbol and not symbol.startswith("DD") for symbol in best["chords"])
        return
    assert best["chords"][1:3] == (["VI", "VI"] if brief else ["D/VI", "VI"])
    changes = [e for e in trace if e["reason"] == "brief_chromatic_passing"]
    if brief:
        assert {"event": 2, "from": "D/VI", "to": "VI"} in changes[0]["changes"]
    else:
        assert not changes
    assert best["chords"][mediant:mediant+2] == ["D/III", "III"]
    assert best["chords"][-3:] == ["K64", "D", "T"]
    root = ET.fromstring(best["musicxml"])
    soprano = root.findall(".//note[voice='1']/pitch")
    for idx, step, alter in [(1, "B", "1"), (mediant, "F", "2")]:
        assert (soprano[idx].findtext("step"), soprano[idx].findtext("alter"),
                soprano[idx].findtext("octave")) == (step, alter, "4")


@pytest.mark.parametrize(
    ("symbol", "target", "previous", "proper"),
    [
        ("D/III", "III", (67, 63, 58, 51), (68, 63, 59, 44)),
        ("D/VI", "VI", (72, 68, 63, 56), (73, 68, 64, 49)),
    ],
)
def test_applied_dominant_rejects_wrong_target_or_wrong_leading_tone(symbol, target, previous, proper):
    k = Key("E", "Major")
    a, b = Voicing(*previous), Voicing(*proper)
    assert not check_secondary_dominant_resolution(a, b, Chord(symbol), Chord(target), k)
    assert any(v.is_hard for v in check_secondary_dominant_resolution(a, b, Chord(symbol), Chord("T"), k))
    wrong = Voicing(proper[0] - 2, *proper[1:])
    assert any(v.is_hard for v in check_secondary_dominant_resolution(a, wrong, Chord(symbol), Chord(target), k))


def test_a_short_applied_goal_on_next_downbeat_is_not_demoted():
    from dataclasses import replace

    from src.harmony.core.types import TimeSignature
    from src.harmony.form import MelodyAnalyzer
    from src.harmony.syntax.planner import FunctionalHarmonyPlanner

    key = Key("E", "Major")
    pitches = [64, 71, 72, 73, 75, 76, 71, 68, 66, 64]
    names = {"d": "dotted_quarter", "q": "quarter", "e": "eighth"}
    melody = [dict(pitch=p, duration=names[d], phrase_boundary=False)
              for p, d in zip(pitches, "dqeeeqqqed", strict=True)]
    analysis = MelodyAnalyzer().analyze(melody, TimeSignature.parse("6/8"), False, profile="rest", key=key)
    # The chromatic attack is before the bar; the equally short goal is on its downbeat.
    ctx = analysis.context
    assert not ctx.melody[2]["is_downbeat"] and ctx.melody[3]["is_downbeat"]
    assert ctx.melody[2]["duration"] == ctx.melody[3]["duration"]
    chords = [Chord(s) for s in ("T", "T", "D/VI", "VI", "D", "T", "D", "K64", "D", "T")]
    assert not list(FunctionalHarmonyPlanner.brief_applied_passages(ctx, key, chords))
    offbeat = replace(ctx, melody=[dict(n, metric_strength=2) if i == 3 else n for i, n in enumerate(ctx.melody)])
    assert [i for i, _ in FunctionalHarmonyPlanner.brief_applied_passages(offbeat, key, chords)] == [2]
