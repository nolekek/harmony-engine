"""Local factors for the current fixed-plan solver profile."""

from dataclasses import dataclass
from math import inf

from src.harmony.core.types import Chord, Key, Voicing
from src.harmony.rules.engine import RuleEngine


@dataclass(frozen=True)
class TransitionLayer:
    """Context shared by every incoming arc at one fixed plan position."""

    engine: RuleEngine
    prev_chord: Chord
    curr_chord: Chord
    key: Key
    is_downbeat: bool
    is_final: bool
    phrase_boundary: bool
    relax_soprano_intervals: bool
    allow_adjacent_unisons: bool
    relax_hard_gates: bool
    prev2_chord: Chord | None = None
    next_chord: Chord | None = None
    next_soprano_pitch: int | None = None
    metric_strength: float | None = None
    next_metric_strength: float | None = None

    def evaluate(
        self, prev2: Voicing | None, prev: Voicing, curr: Voicing
    ) -> tuple[float, list[str]]:
        result = self.engine.validate(
            prev_voicing=prev,
            curr_voicing=curr,
            prev_chord=self.prev_chord,
            curr_chord=self.curr_chord,
            key=self.key,
            is_downbeat=self.is_downbeat,
            is_final_chord=self.is_final,
            phrase_boundary=self.phrase_boundary,
            prev2_voicing=prev2,
            prev2_chord=self.prev2_chord, next_chord=self.next_chord,
            next_soprano_pitch=self.next_soprano_pitch,
            metric_strength=self.metric_strength, next_metric_strength=self.next_metric_strength,
        )
        hard_ids = [
            violation.rule_id for violation in result.violations
            if violation.is_hard
            and not (self.allow_adjacent_unisons and violation.rule_id == "VOICE_UNISON")
            and not (
                self.relax_soprano_intervals and violation.voices == (0,)
                and violation.rule_id in ("MELODIC_AUGMENTED_INTERVAL", "MELODIC_DIMINISHED_SEVENTH")
            )
        ]
        if hard_ids and not self.relax_hard_gates:
            return inf, hard_ids
        cost = result.cost if result.cost < inf else self.engine.compute_soft_cost(prev, curr)
        if hard_ids:
            cost += self.engine.compute_functional_cost(
                self.prev_chord, self.curr_chord, is_final_chord=self.is_final, key=self.key
            )
            cost += 10000.0 * len(hard_ids)
        return cost, hard_ids
