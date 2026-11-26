"""Internal contracts for the legacy-compatible melody analysis."""

from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from src.harmony.core.types import Chord


class LegacyMelodyNote(TypedDict):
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


@dataclass(frozen=True)
class HarmonicPlan:
    """Candidate plan with its origin and optional grammar beam score.

    The heuristic score is absent for injected templates and explicit chords.
    SATB realization owns its cost separately.
    """

    chords: tuple[Chord, ...]
    provenance: Literal["grammar_beam", "cadence_template", "explicit", "injected"]
    grammar_score: float | None = None
