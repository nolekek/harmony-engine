"""Legacy grammar plan provider for the harmony orchestrator."""

from collections.abc import Iterator, Sequence
from typing import Protocol

from src.harmony.contracts import AnalysisContext, HarmonicPlan
from src.harmony.core.types import Chord, Key, parse_key
from src.harmony.syntax.grammar import (
    ALL_FUNCTIONS, _FORBIDDEN_INITIAL_FUNCTIONS, HarmonicGrammar,
    allows_leading_tone_candidate, is_secondary_dominant,
)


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
            for start, end in analysis.section_spans:
                if end < len(plan.chords) and plan.chords[end - 1].function.upper() not in {"T", "D"}:
                    cost += 2
            return cost
        self.only_secondary_plans = bool(plans) and not allow_secondary_dominants and all(
            any(is_secondary_dominant(c.function) for c in p.chords) for p in plans)
        for plan in sorted(plans, key=form_cost):
            if not allow_secondary_dominants:
                if any(is_secondary_dominant(chord.function) for chord in plan.chords):
                    continue
            yield plan


    @staticmethod
    def recovery_options(analysis, key, seed_plans):
        """Generate ordered local function options without fixing a full plan."""
        grammar = HarmonicGrammar(key)
        melody = analysis.melody
        tonic = grammar.get_chord_pitch_classes("T", key)
        tonic_pc, _ = parse_key(key)
        options = []
        for i, note in enumerate(melody):
            following = melody[i + 1] if i + 1 < len(melody) else None
            allowed = grammar.get_compatible_chords_for_pitch(
                note["pitch"], key, is_downbeat=note["is_downbeat"],
                is_final_cadence=following is None, is_penultimate=i == len(melody) - 2,
                next_pitch=following["pitch"] if following is not None else None,
                metric_strength=note.get("metric_strength"),
                next_metric_strength=following.get("metric_strength") if following is not None else None,
            )
            # Keep contextual passing and cadence alternatives already proposed
            # by the same planner. The strict solver proves actual admissibility.
            functions = dict.fromkeys(allowed + [plan.chords[i].function for plan in seed_plans])
            if i == 0:
                functions = {fn: None for fn in functions if fn not in _FORBIDDEN_INITIAL_FUNCTIONS}
                if note["pitch"] % 12 in tonic:
                    functions = {fn: None for fn in functions if fn in {"T", "t", "T6", "t6"}}
            options.append(tuple(
                Chord(fn) for fn in functions if allows_leading_tone_candidate(fn, note["pitch"], tonic_pc)
            ))
        return grammar, tuple(options)

    def revise(self, analysis, key, request, *, allow_secondary_dominants=True, limit=6):
        """Build local alternatives at the diagnosed event, not another blind full pool."""
        if limit <= 0 or not request.failed_chords or request.action == "input_constraint":
            return iter(())
        grammar = HarmonicGrammar(key=key)
        original = request.failed_chords
        patches_by_step = []
        for step in dict.fromkeys([request.step, max(0, request.step - 1)]):
            if step >= len(original):
                continue
            patches = []
            patches_by_step.append(patches)
            note = analysis.context.melody[step]
            allowed = []
            for fn in ALL_FUNCTIONS:
                if fn == original[step] or (not allow_secondary_dominants and is_secondary_dominant(fn)):
                    continue
                if step == 0 and fn not in {"T", "t", "T6", "t6"}:
                    continue
                if step == len(original) - 1:
                    tonic_pcs = grammar.get_chord_pitch_classes("T", key)
                    if note["pitch"] % 12 in tonic_pcs:
                        if fn not in {"T", "t"}:
                            continue
                    elif fn not in {"D", "d", "VI", "vi", "S", "s"}:
                        continue
                if step == len(original) - 2 and fn not in grammar.get_compatible_chords_for_pitch(
                        note["pitch"], key=key, is_downbeat=note["is_downbeat"], is_penultimate=True,
                        next_pitch=analysis.context.melody[step + 1]["pitch"],
                        metric_strength=note.get("metric_strength"),
                        next_metric_strength=analysis.context.melody[step + 1].get("metric_strength")):
                    continue
                if note["pitch"] % 12 not in grammar.get_chord_pitch_classes(fn, key):
                    continue
                if "CADENCE_K64_STRONG_BEAT" in request.rule_ids and fn == "K64":
                    continue
                allowed.append(fn)
            # Favor a real phrase/section closure only where the analyzer found it.
            cadence_end = step + 1 in {b for _, b in analysis.context.cadence_windows}
            allowed.sort(key=lambda fn: (0 if cadence_end and fn.upper() in {"T", "D"} else 1,
                                        0 if fn in {"T", "t", "S6", "s6", "D", "II6"} else 1,
                                        ALL_FUNCTIONS.index(fn)))
            for fn in allowed:
                patched = list(original)
                patched[step] = fn
                # Bounded repair policy: do not add a new mechanical T/S6 loop
                # on a linear melody. Original grammar plans remain available;
                # this is candidate selection, not a RuleEngine hard gate.
                mechanical = False
                for i in range(max(0, step - 3), min(step + 1, len(patched) - 3)):
                    pattern = tuple(patched[i:i + 4])
                    if pattern in {("T", "S6", "T", "S6"), ("S6", "T", "S6", "T")}:
                        pitches = [n["pitch"] for n in analysis.context.melody[i:i + 4]]
                        if pitches[0] != pitches[2] or pitches[1] != pitches[3]:
                            mechanical = True
                if mechanical:
                    continue
                patches.append(HarmonicPlan(tuple(Chord(function=c) for c in patched), "diagnostic_revision"))
        # Try both sides of the diagnosed transition. A full list of current
        # chord options must not starve repair of the predecessor that caused it.
        interleaved = []
        for rank in range(max((len(p) for p in patches_by_step), default=0)):
            for patches in patches_by_step:
                if rank < len(patches):
                    interleaved.append(patches[rank])
                    if len(interleaved) >= limit:
                        return iter(interleaved)
        return iter(interleaved)
