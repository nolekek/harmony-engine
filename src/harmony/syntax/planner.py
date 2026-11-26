"""Legacy grammar plan provider for the harmony orchestrator."""

from collections.abc import Iterator, Sequence
from typing import Protocol

from src.harmony.contracts import AnalysisContext, HarmonicPlan
from src.harmony.core.types import Chord, Key
from src.harmony.syntax.grammar import HarmonicGrammar


class PlanProvider(Protocol):
    def iter_plans(
        self,
        analysis: AnalysisContext,
        key: Key,
        *,
        max_plans: int,
        allow_secondary_dominants: bool = True,
        chords: Sequence[Chord] | None = None,
    ) -> Iterator[HarmonicPlan]: ...


class FunctionalHarmonyPlanner:
    def __init__(self, grammar=None):
        self.grammar = grammar
        self.only_secondary_plans = False

    def iter_plans(
        self,
        analysis: AnalysisContext,
        key: Key,
        *,
        max_plans: int,
        allow_secondary_dominants: bool = True,
        chords: Sequence[Chord] | None = None,
    ) -> Iterator[HarmonicPlan]:
        """Yield plans in grammar order, with REST filtering after generation."""
        self.only_secondary_plans = False
        if chords:
            yield HarmonicPlan(tuple(chords), "explicit")
            return

        if self.grammar is None:
            grammar = HarmonicGrammar(key=key)
            plans = grammar._generate_ranked_plans([dict(note) for note in analysis.melody], key, max_plans)
        else:
            plans = [HarmonicPlan(tuple(plan), "injected") for plan in
                     self.grammar.generate_plans(melody=[dict(n) for n in analysis.melody], key=key, max_plans=max_plans)]
        # Form analysis is a preference over otherwise legal plans, never a new hard rule.
        # A phrase should tend to close on tonic/dominant; cadence windows prefer
        # a dominant preparation before a tonic ending. Stable ties retain grammar order.
        def form_cost(plan):
            cost = 0
            for start, end in analysis.cadence_windows:
                if end >= len(plan.chords):
                    continue
                final = plan.chords[end - 1].function.upper()
                cost += 0 if final in {"T", "D", "VI"} else 2
                if final == "T" and end - start >= 2:
                    cost += 0 if plan.chords[end - 2].function.upper().startswith("D") else 1
            return cost
        self.only_secondary_plans = bool(plans) and not allow_secondary_dominants and all(
            any(c.function.startswith("DD") for c in p.chords) for p in plans)
        for plan in sorted(plans, key=form_cost):
            if not allow_secondary_dominants:
                if any(chord.function.startswith("DD") for chord in plan.chords):
                    continue
            yield plan
