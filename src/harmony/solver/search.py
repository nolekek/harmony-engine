"""Exact search on one fixed plan, with optional request-local prefix snapshots."""

from collections import Counter, OrderedDict
from dataclasses import dataclass
from functools import lru_cache, partial
from math import inf
from sys import getsizeof
from typing import Any, Callable, Sequence

from src.harmony.core.types import Chord, Voicing, parse_chord_symbol
from src.harmony.rules.engine import RuleEngine
from src.harmony.rules.voice_leading import check_melodic_intervals
from src.harmony.solver.realization import TransitionLayer
from src.harmony.solver.viterbi import SolverResult, SolverStepDiagnostic, ViterbiSolver, _sorted_rule_histogram


def solve_fixed_plan_shadow(
    melody: Sequence[int | dict[str, Any]],
    chords: Sequence[Chord | str],
    key: Any = None,
    allow_extended_ranges: bool = False,
    relax_soprano_intervals: bool = False,
    allow_adjacent_unisons: bool = False,
    relax_hard_gates: bool = False,
) -> SolverResult:
    """Run exhaustively with a fresh standard engine, outside service caches and budgets."""
    return ViterbiSolver()._solve_fixed_plan(
        melody, chords, key, allow_extended_ranges, relax_soprano_intervals,
        allow_adjacent_unisons, relax_hard_gates, shadow_search=_search_pairs,
    )


Pair = tuple[int, int]
Parent = tuple[int, float, list[str]]
_START = -1


@dataclass(frozen=True, slots=True)
class _Trace:
    previous: "_Trace | None"
    parents: dict[Pair, Parent]
    retained_size: int


@dataclass(slots=True)
class _Frontier:
    """Snapshot with read-only costs and traceback links after construction."""

    costs: dict[Pair, float]
    trace: _Trace | None
    reachable: int
    blocked: Counter[str]
    node_id: int = 0

    def retained_size(self) -> int:
        return (
            getsizeof(self) + _payload_size(self.costs) + _payload_size(self.blocked)
            + getsizeof(self.reachable) + getsizeof(self.node_id)
            + (self.trace.retained_size if self.trace else 0)
        )


def _payload_size(value: Any) -> int:
    if isinstance(value, dict):
        return getsizeof(value) + sum(_payload_size(k) + _payload_size(v) for k, v in value.items())
    if isinstance(value, (tuple, list)):
        return getsizeof(value) + sum(_payload_size(item) for item in value)
    return getsizeof(value)


class _PrefixSnapshots:
    """Bound retained snapshots, including keys and back references, per shadow request."""

    def __init__(self, budget_bytes: int):
        self._budget_bytes = budget_bytes
        self._entries: OrderedDict[tuple, tuple[_Frontier, int]] = OrderedDict()
        self._payload_bytes = 0
        self.peak_bytes = 0
        self.hits = 0
        self.computed_layers = 0

    def get(self, key: tuple) -> _Frontier | None:
        result = self._entries.get(key)
        if result is None:
            self.computed_layers += 1
            return None
        self._entries.move_to_end(key)
        self.hits += 1
        return result[0]

    def save(self, key: tuple, frontier: _Frontier) -> None:
        frontier.node_id = self.computed_layers
        if self._budget_bytes <= 0:
            return
        size = _payload_size(key) + frontier.retained_size() + getsizeof((frontier, 0)) + getsizeof(0)
        if size >= self._budget_bytes:
            return
        self._entries[key] = frontier, size
        self._payload_bytes += size
        while self._entries and self._payload_bytes + getsizeof(self._entries) > self._budget_bytes:
            _, (_, removed_size) = self._entries.popitem(last=False)
            self._payload_bytes -= removed_size
        retained = self._payload_bytes + getsizeof(self._entries) if self._entries else 0
        self.peak_bytes = max(self.peak_bytes, retained)


def _advance(
    previous: _Frontier,
    lattice: list[list[Voicing]],
    t: int,
    evaluate: Callable[[Voicing | None, Voicing, Voicing], tuple[float, list[str]]],
    *,
    account_size: bool = True,
    fixed_edge_cost: bool = False,
) -> _Frontier:
    costs: dict[Pair, float] = {}
    parents: dict[Pair, Parent] = {}
    blocked: Counter[str] = Counter()
    # For equal total costs keep the first predecessor in legacy order.
    # The older index resolves ties newly distinguished by pair labels.
    for (older, i), prefix in sorted(previous.costs.items(), key=lambda item: (item[1], item[0][1], item[0][0])):
        prev2 = None if older == _START else lattice[t - 2][older]
        prev = lattice[t - 1][i]
        for j, curr in enumerate(lattice[t]):
            pair = (i, j)
            # Built-in strict costs depend on prev/curr and fixed plan context;
            # older history changes admissibility only. Prefixes are sorted by
            # cost, so the first admissible history already minimizes this pair.
            if fixed_edge_cost and pair in costs:
                continue
            local, ids = evaluate(prev2, prev, curr)
            if local == inf:
                blocked.update(ids)
                continue
            total = prefix + local
            if total < costs.get(pair, inf):
                costs[pair] = total
                parents[pair] = (older, prefix, ids)
    trace = _Trace(previous.trace, parents, 0)
    # Charge shared ancestry on each entry so eviction leaves no unaccounted links.
    trace = _Trace(
        previous.trace, parents,
        (getsizeof(trace) + getsizeof(0) + _payload_size(parents)
         + (previous.trace.retained_size if previous.trace else 0)) if account_size else 0,
    )
    return _Frontier(costs, trace, len({j for _, j in costs}), blocked if not costs else Counter())


def _search_pairs(
    lattice: list[list[Voicing]],
    layers: list[TransitionLayer],
    initial_costs: list[float],
    initial_ids: list[list[str]],
    steps: list[SolverStepDiagnostic],
    *,
    snapshots: _PrefixSnapshots | None = None,
    initial_context: tuple = (),
    evaluation_cache: Callable | None = None,
) -> SolverResult:
    # M3 uses one standard engine with fixed range and unison settings during
    # this plan. TransitionLayer also keys the chords, meter and rule flags;
    # all three voicings are needed by the local factors.
    # Only the built-in, pure engine can share repeated factors. Injected engines
    # and scorers may be stateful and must receive every actual evaluation.
    pure = all(type(layer.engine) is RuleEngine and layer.engine.style_scorer is None
               and not any(name in vars(layer.engine) for name in (
                   "validate", "compute_soft_cost", "compute_functional_cost", "compute_initial_cost",
               )) for layer in layers)
    cached_evaluate = ((evaluation_cache or lru_cache(maxsize=8192)(TransitionLayer.evaluate))
                       if pure else None)
    start_key = (initial_context, tuple(lattice[0]), tuple(initial_costs), tuple(map(tuple, initial_ids)))
    frontier = snapshots.get(start_key) if snapshots is not None else None
    if frontier is None:
        costs = {(_START, j): cost for j, cost in enumerate(initial_costs) if cost < inf}
        frontier = _Frontier(costs, None, len(costs), Counter())
        if snapshots is not None:
            snapshots.save(start_key, frontier)

    for t, layer in enumerate(layers, start=1):
        # The parent identifies the entire effective prefix, including ordered
        # domain indices. Compare the next domain and every local factor input.
        key = (
            frontier.node_id, t, tuple(lattice[t]), layer.prev_chord, layer.curr_chord,
            layer.key, layer.is_downbeat, layer.is_final, layer.phrase_boundary,
            layer.relax_soprano_intervals, layer.allow_adjacent_unisons,
            layer.relax_hard_gates, layer.engine.allow_extended_ranges,
            layer.prev2_chord, layer.next_chord, layer.next_soprano_pitch,
            layer.metric_strength, layer.next_metric_strength,
        )
        current = snapshots.get(key) if snapshots is not None else None
        if current is None:
            evaluate = layer.evaluate if cached_evaluate is None else partial(cached_evaluate, layer)
            # Outside passing D43, only melodic checks read prev2 in the built-in
            # profile. With no history they allow a descending tritone; supplying
            # history can only add a prohibition (including consecutive leaps).
            # Factor expensive two-voicing checks once, then call the unchanged
            # melodic predicate for each older history. Never use this factorization
            # for relaxed/custom/scorer paths or the context-dependent D43 exception.
            if (pure and not layer.relax_hard_gates and not layer.relax_soprano_intervals
                    and parse_chord_symbol(layer.prev_chord).upper() != "D43"):
                full = evaluate

                def evaluate(prev2, prev, curr, *, layer=layer, full=full):
                    base, ids = full(None, prev, curr)
                    if base == inf or prev2 is None:
                        return base, ids
                    melodic = check_melodic_intervals(prev, curr, key=layer.key, prev2_voicing=prev2)
                    hard = [v.rule_id for v in melodic if v.is_hard]
                    return (inf, hard) if hard else (base, ids)

            current = _advance(
                frontier, lattice, t, evaluate, account_size=snapshots is not None,
                fixed_edge_cost=pure and not layer.relax_hard_gates and not layer.relax_soprano_intervals,
            )
            if snapshots is not None:
                snapshots.save(key, current)
        frontier = current
        step = steps[t]
        step.reachable_candidates_count = frontier.reachable
        if not frontier.costs:
            msg = (f"Step {t} ({step.chord}): all {step.candidates_count} candidates "
                   f"blocked by hard-rule violations from step {t-1}.")
            return SolverResult(False, None, inf, [{
                "step": t, "chord": step.chord, "blocked": step.candidates_count,
                "message": msg, "blocking_rules": _sorted_rule_histogram(frontier.blocked),
            }], msg, steps)

    return _finish(frontier, lattice, initial_ids, steps)


def _finish(
    frontier: _Frontier,
    lattice: list[list[Voicing]],
    initial_ids: list[list[str]],
    steps: list[SolverStepDiagnostic],
) -> SolverResult:
    def terminal_order(pair: Pair) -> tuple[float, int, float, int]:
        i, j = pair
        prefix = 0.0 if frontier.trace is None else frontier.trace.parents[pair][1]
        return frontier.costs[pair], j, prefix, i

    pair = min(frontier.costs, key=terminal_order)
    best_cost = frontier.costs[pair]
    path = []
    relaxed_ids = []
    trace = frontier.trace
    for t in range(len(lattice) - 1, 0, -1):
        i, j = pair
        path.append(lattice[t][j])
        assert trace is not None
        older, _, ids = trace.parents[pair]
        relaxed_ids.extend(ids)
        pair = (older, i)
        trace = trace.previous
    first = pair[1]
    path.append(lattice[0][first])
    path.reverse()
    relaxed_ids.extend(initial_ids[first])
    unique_ids = list(dict.fromkeys(relaxed_ids))
    message = ("Minimum-cost trajectory in generated lattice with relaxed hard gates." if unique_ids
               else "Minimum-cost trajectory in generated lattice found successfully.")
    return SolverResult(True, path, best_cost, [], message, steps, bool(unique_ids), unique_ids)
