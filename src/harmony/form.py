"""Phrase hypotheses, distinct from textbook rules and user decisions."""

from dataclasses import dataclass, replace
from typing import Any, Sequence

from src.harmony.analysis import analyze_melody
from src.harmony.contracts import AnalysisContext
from src.harmony.core.types import TimeSignature


@dataclass(frozen=True)
class Phrase:
    start: int
    end: int  # exclusive event index
    reason: str
    confidence: str


@dataclass
class MelodyAnalysis:
    context: AnalysisContext
    phrases: list[Phrase]
    revision: int
    locked: dict[int, bool]

    def summary(self) -> dict[str, Any]:
        return {
            "revision": self.revision,
            "phrases": [vars(p) for p in self.phrases],
            "sections": [{"start": self.phrases[i].start, "end": self.phrases[min(i + 1, len(self.phrases) - 1)].end, "kind": "phrase_group", "confidence": "hypothesis"} for i in range(0, len(self.phrases), 2)],
            "cadence_windows": [
                {"start": max(p.start, p.end - 3), "end": p.end} for p in self.phrases
            ],
            "boundaries": [i for i, n in enumerate(self.context.melody) if n.get("phrase_boundary")],
            "interpretation": "heuristic; explicit boundaries take precedence",
        }


class MelodyAnalyzer:
    """Propose a small ordered set of segmentations; never alter pitches/rhythm."""

    def analyze(
        self, melody: Sequence[Any], time_signature: TimeSignature,
        allow_extended_ranges: bool, *, revision: int = 0,
        profile: str = "python",
    ) -> MelodyAnalysis:
        context = analyze_melody(melody, time_signature, allow_extended_ranges, profile=profile)
        n = len(context.melody)
        locked: dict[int, bool] = {}
        for i, note in enumerate(melody):
            raw = note if isinstance(note, dict) else vars(note) if hasattr(note, "__dict__") else {}
            flag = raw.get("phrase_boundary")
            if flag is None:
                flag = raw.get("is_phrase_boundary")
            if flag is not None:
                locked[i] = bool(flag)

        # Candidates mark the START of the next phrase, never its last note.
        candidates: dict[int, tuple[int, str]] = {}
        for i in range(2, n - 1):
            prev = context.metric_info[i - 1]
            curr = context.metric_info[i]
            dur = prev["duration_quarters"]
            earlier = context.metric_info[i - 2]["duration_quarters"]
            if dur >= 2 * earlier:
                candidates[i] = (3, "long_note")
            elif curr["offset_in_measure"] == 0 and curr["measure"] > 1 and (curr["measure"] - 1) % 4 == 0:
                candidates[i] = (2, "four_bar_group")
            elif i >= 3 and i + 2 < n:
                a = [x["pitch"] for x in context.melody[:3]]
                b = [x["pitch"] for x in context.melody[i:i + 3]]
                if [a[1] - a[0], a[2] - a[1]] == [b[1] - b[0], b[2] - b[1]]:
                    candidates[i] = (1, "repeated_motif")

        chosen: dict[int, str] = {}
        # Revisions conservatively remove weak hypotheses, then keep explicit only.
        threshold = (1, 3, 4)[min(revision, 2)]
        for i, (score, reason) in sorted(candidates.items(), key=lambda item: (-item[1][0], item[0])):
            if score >= threshold and i not in locked and all(abs(i - j) >= 3 for j in chosen):
                chosen[i] = reason
        for i, value in locked.items():
            if value and i > 0:
                chosen[i] = "explicit"
            else:
                chosen.pop(i, None)

        starts = sorted({0, *chosen}) if n else []
        phrases = [
            Phrase(start, starts[j + 1] if j + 1 < len(starts) else n,
                   chosen.get(start, "opening"), "explicit" if start in locked else "hypothesis")
            for j, start in enumerate(starts)
        ]
        for i, note in enumerate(context.melody):
            note["phrase_boundary"] = bool(i in chosen)
        context = replace(context, phrase_spans=tuple((p.start, p.end) for p in phrases),
                          cadence_windows=tuple((max(p.start, p.end - 3), p.end) for p in phrases))
        return MelodyAnalysis(context, phrases, revision, locked)
