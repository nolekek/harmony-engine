"""Legacy grammar plan provider for the harmony orchestrator."""

from collections.abc import Iterator, Sequence
from typing import Protocol

from src.harmony.contracts import AnalysisContext, HarmonicPlan
from src.harmony.core.types import Chord, Key, parse_duration_quarters, parse_key
from src.harmony.rules.non_chord_tones import classify_nct
from src.harmony.syntax.grammar import (
    ALL_FUNCTIONS, _FORBIDDEN_INITIAL_FUNCTIONS, HarmonicGrammar,
    allows_leading_tone_candidate, is_secondary_dominant,
)


_BRIDGE_TRIADS = frozenset({"T", "T6", "S", "S6", "D", "D6", "II", "II6", "III", "III6", "VI"})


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
        # Permit a single declared triad to support both neighbors of a
        # weak embellishment, including chromatic passing tones. Do not
        # enlarge downbeat, phrase-opening or cadential domains here.
        for i in range(1, len(melody) - 2):
            prior, current, following = melody[i - 1:i + 2]
            if (current["is_downbeat"] or current.get("phrase_boundary") or following.get("phrase_boundary")
                    or current.get("metric_strength", 3) > 1):
                continue
            before, pitch, after = (note["pitch"] for note in (prior, current, following))
            common = set(options[i + 1])
            bridges = []
            for chord in options[i - 1]:
                if chord not in common or chord in options[i] or chord.function not in _BRIDGE_TRIADS:
                    continue
                pcs = grammar.get_chord_pitch_classes(chord.function, key)
                if (before % 12 in pcs and after % 12 in pcs
                        and classify_nct(before, pitch, after, pcs) in {"passing", "neighbor"}):
                    bridges.append(chord)
            options[i] = (*options[i], *bridges)
        return grammar, tuple(options)

    @staticmethod
    def ornamental_plan(analysis, key, chords):
        """Keep an established triad through a weak diatonic return-note figure."""
        grammar = HarmonicGrammar(key)
        plan = list(chords)
        protected = analysis.cadence_windows[-1][0] if analysis.cadence_windows else len(plan)
        notes = analysis.melody
        key_pcs = set(key.scale_pcs)
        # Functional VII raised in minor can be a lower neighbor over T.
        if "minor" in str(key.mode).lower():
            key_pcs.add((key.tonic_pc + 11) % 12)
        for i in range(1, protected - 1):
            prior, event, following = notes[i - 1:i + 2]
            if (event["is_downbeat"] or event.get("phrase_boundary") or following.get("phrase_boundary")
                    or event.get("metric_strength", 3) > 1 or prior["pitch"] != following["pitch"]
                    or event["pitch"] % 12 not in key_pcs or chords[i - 1] != chords[i + 1]
                    or chords[i - 1] == chords[i] or is_secondary_dominant(chords[i].function)):
                continue
            held = chords[i - 1]
            if held.function not in {"T", "T6", "S", "S6", "D", "D6", "II6", "VI"}:
                continue
            pcs = grammar.get_chord_pitch_classes(held.function, key)
            if prior["pitch"] % 12 in pcs and classify_nct(
                    prior["pitch"], event["pitch"], following["pitch"], pcs) == "neighbor":
                plan[i] = held
        return tuple(plan)

    @staticmethod
    def sustained_color_plans(analysis, key, chords):
        """Try VI under a sustained tonic figure when both anchors fit VI."""
        grammar = HarmonicGrammar(key)
        vi = grammar.get_chord_pitch_classes("VI", key)
        notes = analysis.melody
        protected = analysis.cadence_windows[-1][0] if analysis.cadence_windows else len(chords)
        for i in range(2, protected - 1):
            if any(ch.function != "T" for ch in chords[i - 1:i + 2]):
                continue
            left, middle, right = notes[i - 1:i + 2]
            if (middle["is_downbeat"] or middle.get("phrase_boundary") or right.get("phrase_boundary")
                    or middle.get("metric_strength", 3) > 1 or left["pitch"] != right["pitch"]
                    or left["pitch"] % 12 not in vi
                    or classify_nct(left["pitch"], middle["pitch"], right["pitch"], vi) != "neighbor"):
                continue
            yield i - 1, i + 2, Chord("VI")

    @staticmethod
    def brief_applied_passages(analysis, key, chords):
        """Try hearing a weak chromatic walk as motion between chordal anchors.

        A local goal that gains duration, begins a phrase, or is repeated
        remains an independent harmonic event. This is a preference pass,
        not an exclusion of secondary dominants from the search.
        """
        _, mode = parse_key(key)
        if "MAJOR" not in mode.upper():
            return
        melody = analysis.melody
        grammar = HarmonicGrammar(key)
        limit = analysis.cadence_windows[-1][0] if analysis.cadence_windows else len(chords)
        for i in range(1, min(len(chords) - 2, limit - 1)):
            if chords[i].function not in {"D/III", "D/VI"}:
                continue
            left, middle, right, onward = melody[i - 1:i + 3]
            if (middle["is_downbeat"] or right.get("metric_strength") == 3 or middle.get("metric_strength", 3) > 1
                    or any(note.get("phrase_boundary") for note in (middle, right, onward))
                    or not (left["pitch"] + 1 == middle["pitch"] == right["pitch"] - 1)
                    or not 1 <= abs(onward["pitch"] - right["pitch"]) <= 2
                    or parse_duration_quarters(right["duration"]) > parse_duration_quarters(middle["duration"])):
                continue
            if (left["pitch"] % 12 not in grammar.get_chord_pitch_classes(chords[i - 1].function, key)
                    or right["pitch"] % 12 not in grammar.get_chord_pitch_classes(chords[i + 1].function, key)):
                continue
            eligible = {}
            for anchor in (chords[i + 1], chords[i - 1]):
                for fn in (anchor.function, anchor.function.removesuffix("6"), anchor.function + "6"):
                    if fn in _BRIDGE_TRIADS and middle["pitch"] % 12 not in grammar.get_chord_pitch_classes(fn, key):
                        eligible.setdefault(fn, Chord(fn))
            if eligible:
                yield i, tuple(eligible.values())

    @staticmethod
    def cadential_options(analysis, key, seed_plans, *, allow_secondary_dominants):
        """Propose a prepared close at a metrically articulated arrival on scale degree 1."""
        notes = analysis.melody
        n = len(notes)
        if n < 4 or not analysis.cadence_windows or analysis.cadence_windows[-1] != (n - 3, n):
            return None
        first, leading, final = notes[-3:]
        tonic, _ = parse_key(key)
        strong, weak, arrival = (x.get("metric_strength") for x in (first, leading, final))
        degrees = tuple((note["pitch"] - tonic) % 12 for note in (first, leading, final))
        close = ((degrees == (0, 11, 0) and leading["pitch"] == final["pitch"] - 1
                  and first["pitch"] == final["pitch"])
                 or (degrees in ((3, 2, 0), (4, 2, 0)) and first["pitch"] > leading["pitch"] == final["pitch"] + 2))
        if (not close or leading.get("phrase_boundary")
                or final.get("phrase_boundary") or None in (strong, weak, arrival)
                or not (strong > weak and arrival > weak)):
            return None

        grammar, raw = FunctionalHarmonyPlanner.recovery_options(analysis, key, seed_plans)
        options = [tuple(c for c in row if allow_secondary_dominants or not is_secondary_dominant(c.function))
                   for row in raw]
        closing = (("K64",), ("D", "D7"), ("T",))
        if not all(any(c.function in symbols for c in row) for row, symbols in zip(options[-3:], closing)):
            return None
        options[-3:] = [tuple(Chord(symbol) for symbol in symbols if Chord(symbol) in row)
                        for row, symbols in zip(options[-3:], closing)]

        # Favour a stable predominant across an accented attack and its
        # weaker continuation if both soprano notes belong to it.
        prep = ("II6", "S6", "S", "II65", "II7", "II")
        if (n >= 5 and analysis.phrase_spans[-1][0] <= n - 5
                and notes[-5]["is_downbeat"] and not notes[-4]["is_downbeat"]):
            for fn in prep:
                chord = Chord(fn)
                pcs = grammar.get_chord_pitch_classes(fn, key)
                if (all(x["pitch"] % 12 in pcs for x in notes[-5:-3])
                        and all(chord in row for row in options[-5:-3])):
                    prepared = tuple(options[:-5] + [(chord,), (chord,)] + options[-3:])
                    return grammar, ((prepared, 5), (tuple(options), 3))
        return grammar, ((tuple(options), 3),)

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
