"""Melody normalization at the existing Python and REST entry points."""

from typing import Any, Literal, Sequence

from src.harmony.contracts import AnalysisContext, LegacyMelodyNote
from src.harmony.core.metric import MetricGrid
from src.harmony.core.types import TimeSignature, calculate_metric_structure


def analyze_melody(
    melody: Sequence[Any],
    time_signature: TimeSignature,
    allow_extended_ranges: bool,
    *,
    profile: Literal["python", "rest"],
) -> AnalysisContext:
    rest_notes: list[dict[str, Any]] = []
    if profile == "rest":
        # The service historically projects both mappings and note objects
        # before calculating the grid.
        rest_notes = [
            {
                "pitch": note.get("pitch", 60),
                "duration": note.get("duration", "half"),
                "is_downbeat": note.get("is_downbeat"),
            }
            if isinstance(note, dict)
            else {
                "pitch": getattr(note, "pitch", 60),
                "duration": getattr(note, "duration", "half"),
                "is_downbeat": getattr(note, "is_downbeat", None),
            }
            for note in melody
        ]
        metric_info = list(MetricGrid(time_signature=time_signature, notes=rest_notes))
        overrides = [note["is_downbeat"] for note in rest_notes]
    else:
        metric_info = calculate_metric_structure(melody, default_time_signature=time_signature)
        overrides = [
            note.get("is_downbeat") if isinstance(note, dict) else None for note in melody
        ]

    normalized: list[LegacyMelodyNote] = []
    durations: list[str] = []
    for index, row in enumerate(metric_info):
        explicit = overrides[index]
        downbeat = row["is_downbeat"]
        if profile == "python":
            downbeat = bool(explicit) if explicit is not None else row["offset_in_measure"] == 0.0
        normalized_note: LegacyMelodyNote = {
            "pitch": row["pitch"], "duration": row["duration"],
            "is_downbeat": downbeat, "metric_strength": row["metric_strength"],
        }
        raw = melody[index]
        raw_note = raw if isinstance(raw, dict) else {
            field: getattr(raw, field, None) for field in ("phrase_boundary", "is_phrase_boundary")
        }
        explicit_phrase_boundary = raw_note.get("phrase_boundary")
        if explicit_phrase_boundary is None:
            explicit_phrase_boundary = raw_note.get("is_phrase_boundary")
        if explicit_phrase_boundary is not None:
            normalized_note["phrase_boundary"] = bool(explicit_phrase_boundary)
            if profile == "rest":
                rest_notes[index]["phrase_boundary"] = bool(explicit_phrase_boundary)
        normalized.append(normalized_note)
        durations.append(row["duration"])

    auto_extended = profile == "python" and not allow_extended_ranges and any(
        note["pitch"] < 60 or note["pitch"] > 81 for note in normalized
    )
    return AnalysisContext(
        profile=profile,
        melody=normalized,
        metric_info=metric_info,
        durations=durations,
        downbeat_overrides=tuple(
            None if flag is None else note["is_downbeat"]
            for flag, note in zip(overrides, normalized)
        ),
        rest_fallback_melody=rest_notes,
        effective_extended_ranges=allow_extended_ranges or auto_extended,
        auto_extended_ranges=auto_extended,
    )
