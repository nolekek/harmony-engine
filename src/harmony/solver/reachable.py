"""Bounded strict plan recovery using the same local factors as fixed-plan search."""

from functools import lru_cache
from math import isfinite
from time import perf_counter

from src.harmony.contracts import AnalysisContext, HarmonicPlan
from src.harmony.core.types import Chord, Key, Voicing
from src.harmony.rules.engine import RuleEngine
from src.harmony.rules.spacing import is_unisons_allowed, set_unisons_allowed
from src.harmony.solver.realization import TransitionLayer
from src.harmony.solver.state_generator import generate_candidate_voicings
from src.harmony.syntax.grammar import HarmonicGrammar


class _SearchLimit(Exception):
    """A stopped search is not a proof that its remaining states are dead."""


def find_reachable_plan(
    context: AnalysisContext,
    key: Key,
    grammar: HarmonicGrammar,
    options: tuple[tuple[Chord, ...], ...],
    *,
    engine: RuleEngine,
    allow_adjacent_unisons: bool,
    deadline: float,
    max_states: int,
) -> HarmonicPlan | None:
    melody = context.melody
    n = len(melody)
    if not 1 <= n <= 128 or len(options) != n or not all(options):
        return None
    # The next chord is promised before checking the current one: weak-tone
    # anticipation and K64 depend on it, and cannot be checked retrospectively.
    next_options = (*options[1:], (None,))
    notes = tuple(note["pitch"] for note in melody)
    downbeats = tuple(note["is_downbeat"] for note in melody)
    boundaries = tuple(bool(note.get("phrase_boundary")) for note in melody)
    strengths = tuple(note.get("metric_strength") for note in melody) + (None,)
    remaining = max_states

    @lru_cache(maxsize=4096)
    def domains(i, previous, current, following):
        return generate_candidate_voicings(
            notes[i], current, key, context.effective_extended_ranges,
            prev_chord=previous, next_chord=following, is_downbeat=downbeats[i],
            prev_soprano=notes[i - 1] if i else None,
            next_soprano=notes[i + 1] if following is not None else None,
            allow_adjacent_unisons=allow_adjacent_unisons,
        )

    @lru_cache(maxsize=4096)
    def syntax(i, previous, current, following):
        return previous is None or grammar._is_generated_transition(
            previous.function, current.function, downbeats[i],
            phrase_boundary=boundaries[i], metric_strength=strengths[i],
            next_metric_strength=strengths[i + 1],
            next_chord=following.function if following is not None else None,
            rearticulation=i > 0 and notes[i - 1] == notes[i],
        )

    @lru_cache(maxsize=4096)
    def factor(i, older, previous, current, following):
        return TransitionLayer(
            engine, previous, current, key, downbeats[i], i == n - 1, boundaries[i],
            False, allow_adjacent_unisons, False, prev2_chord=older,
            next_chord=following, next_soprano_pitch=notes[i + 1] if following is not None else None,
            metric_strength=strengths[i], next_metric_strength=strengths[i + 1],
        )

    @lru_cache(maxsize=8192)
    def evaluate(layer, older_voice, previous_voice, current_voice):
        return layer.evaluate(older_voice, previous_voice, current_voice)[0]

    @lru_cache(maxsize=4096)
    def visit(
        i: int,
        older: Chord | None,
        older_voice: Voicing | None,
        previous: Chord | None,
        previous_voice: Voicing | None,
        current: Chord,
    ) -> tuple[Chord, ...] | None:
        # A cache key must preserve two realized chord/voicing pairs and the
        # fixed current chord; a shared current symbol alone proves nothing.
        nonlocal remaining
        if remaining <= 0 or perf_counter() >= deadline:
            raise _SearchLimit
        remaining -= 1
        choices = []
        for following in next_options[i]:
            if perf_counter() >= deadline:
                raise _SearchLimit
            if not syntax(i, previous, current, following):
                continue
            for voice in domains(i, previous, current, following):
                if i:
                    local = evaluate(factor(i, older, previous, current, following), older_voice, previous_voice, voice)
                else:
                    result = engine.validate(
                        None, voice, curr_chord=current, key=key, is_downbeat=downbeats[i],
                        is_final_chord=i == n - 1, phrase_boundary=boundaries[i],
                        next_chord=following, next_soprano_pitch=notes[i + 1] if following is not None else None,
                        metric_strength=strengths[i], next_metric_strength=strengths[i + 1],
                    )
                    local = result.cost
                if isfinite(local):
                    if following is None:
                        return (current,)
                    choices.append((local, voice, following))
        for _, voice, following in sorted(choices, key=lambda item: item[0]):
            suffix = visit(i + 1, previous, previous_voice, current, voice, following)
            if suffix is not None:
                return (current, *suffix)
        return None

    before_range = engine.allow_extended_ranges
    before_unisons = is_unisons_allowed()
    engine.allow_extended_ranges = context.effective_extended_ranges
    set_unisons_allowed(allow_adjacent_unisons)
    try:
        for starting_chord in options[0]:
            path = visit(0, None, None, None, None, starting_chord)
            if path:
                return HarmonicPlan(path, "reachable_prefix")
    except _SearchLimit:
        return None
    finally:
        engine.allow_extended_ranges = before_range
        set_unisons_allowed(before_unisons)
        for memo in (visit, evaluate, factor, syntax, domains):
            memo.cache_clear()
    return None
