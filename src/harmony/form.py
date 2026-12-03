"""Evidence-based form hypotheses and diagnostic-directed local revisions."""

from dataclasses import dataclass, field, replace
from typing import Any, Sequence

from src.harmony.analysis import analyze_melody
from src.harmony.contracts import AnalysisContext, RevisionRequest
from src.harmony.core.types import Key, TimeSignature


@dataclass(frozen=True)
class Phrase:
    start: int
    end: int
    reason: str
    confidence: str
    cadence: str = "open"


@dataclass
class MelodyAnalysis:
    context: AnalysisContext
    phrases: list[Phrase]
    revision: int
    locked: dict[int, bool]
    candidates: dict[int, dict[str, Any]] = field(default_factory=dict)
    sections: list[dict[str, Any]] = field(default_factory=list)
    changes: list[dict[str, Any]] = field(default_factory=list)
    key: Key = field(default_factory=lambda: Key("C", "Major"))

    def summary(self) -> dict[str, Any]:
        return {"revision": self.revision, "phrases": [vars(p) for p in self.phrases],
                "sections": self.sections,
                "cadence_windows": [{"start": a, "end": b} for a, b in self.context.cadence_windows],
                "boundaries": [p.start for p in self.phrases if p.start],
                "boundary_evidence": self.candidates, "changes": self.changes,
                "interpretation": "musical hypotheses with evidence; explicit decisions are immutable"}


class MelodyAnalyzer:
    @staticmethod
    def _motif(notes, start, end=None, length=3):
        fragment = notes[start:min(start + length, len(notes) if end is None else end)]
        if len(fragment) < 3:
            return None
        return (tuple(b["pitch"] - a["pitch"] for a, b in zip(fragment, fragment[1:])),
                tuple(n["duration"] for n in fragment))

    def analyze(self, melody: Sequence[Any], time_signature: TimeSignature, allow_extended_ranges: bool,
                *, revision: int = 0, profile: str = "python", key: Key | str | None = None) -> MelodyAnalysis:
        context = analyze_melody(melody, time_signature, allow_extended_ranges, profile=profile)
        parsed_key = Key.parse(key) if key is not None else Key("C", "Major")
        tonic, dominant = parsed_key.tonic_pc, (parsed_key.tonic_pc + 7) % 12
        locked = {}
        for i, item in enumerate(melody):
            raw = item if isinstance(item, dict) else vars(item) if hasattr(item, "__dict__") else {}
            flag = raw.get("phrase_boundary")
            if flag is None:
                flag = raw.get("is_phrase_boundary")
            if flag is not None:
                locked[i] = bool(flag)
        candidates = {}
        for i in range(2, len(context.melody) - 1):
            prev, current = context.metric_info[i - 1:i + 1]
            earlier = context.metric_info[i - 2]
            evidence = []
            # A tiny ornamental lengthening is not an agogic phrase close.
            meter = prev["time_signature"]
            pulse = (12.0 / meter.beat_type if meter.beats > 3 and meter.beats % 3 == 0
                     else 4.0 / meter.beat_type)
            if prev["duration_quarters"] >= pulse and prev["duration_quarters"] >= 2 * earlier["duration_quarters"]:
                evidence.append("agogic_close")
            if current["offset_in_measure"] == 0:
                evidence.append("barline")
            if context.melody[i - 1]["pitch"] % 12 in {tonic, dominant, (tonic + 2) % 12}:
                evidence.append("cadential_pitch")
            if i >= 3 and self._motif(context.melody, 0) == self._motif(context.melody, i):
                evidence.append("return_of_opening")
            if current["measure"] > 1 and (current["measure"] - 1) % 4 == 0 and "barline" in evidence:
                evidence.append("four_bar_span")
            score = sum({"agogic_close": 2, "barline": 1, "cadential_pitch": 1,
                         "return_of_opening": 2, "four_bar_span": 1}[e] for e in evidence)
            candidates[i] = {"score": score, "evidence": evidence}
        selected = {}
        for i, cue in sorted(candidates.items(), key=lambda x: (-x[1]["score"], x[0])):
            convincing = ("agogic_close" in cue["evidence"] and cue["score"] >= 3) or (
                "barline" in cue["evidence"] and "return_of_opening" in cue["evidence"] and cue["score"] >= 4)
            if convincing and len(context.melody) - i >= 3 and i not in locked and all(abs(i - j) >= 3 for j in selected):
                selected[i] = "+".join(cue["evidence"])
        for i, flag in locked.items():
            if flag and i:
                selected[i] = "explicit"
            else:
                selected.pop(i, None)
        analysis = MelodyAnalysis(context, [], revision, locked, candidates, key=parsed_key)
        return self._assemble(analysis, selected)

    def _assemble(self, analysis, selected):
        notes = analysis.context.melody
        starts = sorted({0, *selected}) if notes else []
        phrases = []
        tonic, dominant = analysis.key.tonic_pc, (analysis.key.tonic_pc + 7) % 12
        for j, start in enumerate(starts):
            end = starts[j + 1] if j + 1 < len(starts) else len(notes)
            pc = notes[end - 1]["pitch"] % 12
            cadence = "tonic_candidate" if pc == tonic else "dominant_candidate" if pc in {dominant, (tonic + 2) % 12} else "open"
            phrases.append(Phrase(start, end, selected.get(start, "opening"),
                                  "explicit" if start in analysis.locked else "hypothesis", cadence))
        sections = []
        section_start = 0
        for j in range(1, len(phrases)):
            previous, current = phrases[j - 1:j + 1]
            opening = self._motif(notes, previous.start, previous.end)
            same_theme = opening is not None and opening == self._motif(notes, current.start, current.end)
            if previous.start >= section_start and same_theme and previous.cadence == "dominant_candidate" and current.cadence == "tonic_candidate":
                sections.append({"start": section_start, "end": current.end, "kind": "period_candidate",
                                 "evidence": ["related_openings", "dominant_then_tonic_close"]})
                section_start = current.end
            elif previous.end > section_start and previous.cadence == "tonic_candidate" and not same_theme:
                sections.append({"start": section_start, "end": previous.end, "kind": "closed_section_candidate",
                                 "evidence": ["tonic_close", "contrasting_next_opening"]})
                section_start = previous.end
        if section_start < len(notes):
            sections.append({"start": section_start, "end": len(notes), "kind": "open_section",
                             "evidence": ["remaining_material"]})
        # The opening is always a phrase start, but an explicit solver flag at
        # that event must still survive projection and subsequent revisions.
        projected = [
            dict(note, phrase_boundary=analysis.locked.get(i, i in selected))
            for i, note in enumerate(notes)
        ]
        context = replace(analysis.context, melody=projected,
                          phrase_spans=tuple((p.start, p.end) for p in phrases),
                          cadence_windows=tuple((max(p.start, p.end - 3), p.end) for p in phrases),
                          section_spans=tuple((s["start"], s["end"]) for s in sections))
        return replace(analysis, context=context, phrases=phrases, sections=sections)

    def revise(self, analysis: MelodyAnalysis, request: RevisionRequest) -> MelodyAnalysis | None:
        """Change only a musically supported boundary at the reported conflict."""
        selected = {p.start: p.reason for p in analysis.phrases if p.start}
        i = request.step
        if i in analysis.locked or request.action not in {"split_phrase", "merge_phrase"}:
            return None
        cue = analysis.candidates.get(i, {})
        if request.action == "split_phrase":
            ev = cue.get("evidence", [])
            if i in selected or cue.get("score", 0) < 2 or not ({"agogic_close", "barline", "return_of_opening"} & set(ev)):
                return None
            selected[i] = "diagnostic_revision:" + "+".join(ev)
        elif i in selected:
            selected.pop(i)
        else:
            return None
        updated = replace(analysis, revision=analysis.revision + 1,
                          changes=analysis.changes + [request.as_dict()])
        return self._assemble(updated, selected)
