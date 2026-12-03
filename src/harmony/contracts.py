"""Internal contracts for the legacy-compatible melody analysis."""

from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from src.harmony.core.types import Chord


class _OptionalLegacyMelodyFields(TypedDict, total=False):
    metric_strength: float
    phrase_boundary: bool


class LegacyMelodyNote(_OptionalLegacyMelodyFields):
    pitch: int
    duration: str
    is_downbeat: bool


@dataclass(frozen=True)
class AnalysisContext:
    """Position i refers to source event i in all aligned sequences.

    M2a and M2b consume melody with its current fields only. Metric rows
    carry the coordinates for export; downbeat overrides record provenance
    independently of the effective flag in the consumer projection.
    """

    profile: Literal["python", "rest"]
    melody: list[LegacyMelodyNote]
    metric_info: list[dict[str, Any]]
    durations: list[str]
    downbeat_overrides: tuple[bool | None, ...]
    rest_fallback_melody: list[dict[str, Any]]
    effective_extended_ranges: bool
    auto_extended_ranges: bool
    phrase_spans: tuple[tuple[int, int], ...] = ()
    cadence_windows: tuple[tuple[int, int], ...] = ()
    section_spans: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class HarmonicPlan:
    """Candidate plan with its origin and optional grammar beam score.

    The heuristic score is absent for injected templates and explicit chords.
    SATB realization owns its cost separately.
    """

    chords: tuple[Chord, ...]
    provenance: Literal["grammar_beam", "cadence_template", "explicit", "injected", "diagnostic_revision"]
    grammar_score: float | None = None


@dataclass(frozen=True)
class RevisionRequest:
    """A concrete failed event and requested revision, with immutable provenance."""
    step: int
    rule_ids: tuple[str, ...]
    action: Literal["change_functions", "split_phrase", "merge_phrase", "input_constraint"]
    explanation: str
    failed_chords: tuple[str, ...] = ()
    source: str = "notes"

    def as_dict(self) -> dict[str, Any]:
        return {"step": self.step, "rule_ids": list(self.rule_ids), "action": self.action,
                "explanation": self.explanation, "failed_chords": list(self.failed_chords), "source": self.source}
