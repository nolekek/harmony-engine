"""Same-domain exhaustive oracle: no DP merging, beam, deadline or plan pruning."""

from itertools import product
from math import inf

import pytest

from src.harmony.core.types import Chord, Key, ValidationResult, Voicing
from src.harmony.rules.engine import RuleEngine
from src.harmony.rules.voice_leading import check_melodic_intervals
from src.harmony.solver import viterbi
from src.harmony.solver.viterbi import SolverResult, ViterbiSolver, clear_solver_cache


def exhaustive(lattice, layers, initial, ids, steps):
    """Evaluate every complete path with exactly the prepared DP's local factors."""
    best, path = inf, None
    for indices in product(*(range(len(domain)) for domain in lattice)):
        cost = initial[indices[0]]
        for t in range(1, len(lattice)):
            local, _ = layers[t - 1].evaluate(
                lattice[t - 2][indices[t - 2]] if t >= 2 else None,
                lattice[t - 1][indices[t - 1]], lattice[t][indices[t]],
            )
            cost += local
        if cost < best:
            best, path = cost, [domain[i] for domain, i in zip(lattice, indices)]
    return SolverResult(path is not None, path, best, [], step_diagnostics=steps)


class MelodicHistoryEngine(RuleEngine):
    """Isolate the actual two-leaps predicate; initial costs force a merge trap."""

    def validate(self, prev_voicing, curr_voicing, prev2_voicing=None, **kwargs):
        violations = [] if prev_voicing is None else check_melodic_intervals(
            prev_voicing, curr_voicing, key=kwargs.get("key"), prev2_voicing=prev2_voicing,
        )
        cost = float(curr_voicing.a == 65) if prev_voicing is None else 0.0
        return ValidationResult(not violations, violations, inf if violations else cost)


def test_more_expensive_history_is_required_for_a_legal_continuation(monkeypatch):
    a, b = Voicing(72, 55, 52, 40), Voicing(72, 65, 52, 40)
    middle, final = Voicing(72, 60, 52, 40), Voicing(72, 65, 52, 40)
    domains = {"T": [a, b], "S": [middle], "D": [final]}
    monkeypatch.setattr(viterbi, "generate_candidate_voicings", lambda **kw: domains[kw["chord"].function])
    clear_solver_cache()
    solver = ViterbiSolver(MelodicHistoryEngine())
    expected = solver._solve_fixed_plan([72] * 3, ["T", "S", "D"], shadow_search=exhaustive)
    actual = solver.solve([72] * 3, ["T", "S", "D"])
    assert expected.is_success and expected.total_cost == 1.0
    assert actual.is_success
    assert actual.total_cost == expected.total_cost
    assert actual.voicings == [b, middle, final]


@pytest.mark.parametrize("relaxed", [False, True])
@pytest.mark.parametrize("melody,chords", [
    ([64], ["T"]), ([64, 65, 62, 60], ["T", "S6", "D65", "T"]),
    ([67, 65, 67, 62, 60], ["T", "D43", "T6", "D", "T"]),
    ([71, 69, 71, 67], ["T", "II6", "D7", "T"]),
])
def test_real_rule_cost_matches_full_cartesian_enumeration(melody, chords, relaxed):
    solver = ViterbiSolver()
    key = Key.parse("G Major" if melody[0] == 71 else "C Major")
    expected = solver._solve_fixed_plan(melody, chords, key, relax_hard_gates=relaxed, shadow_search=exhaustive)
    actual = solver.solve(melody, chords, key, relax_hard_gates=relaxed)
    assert actual.is_success == expected.is_success
    assert actual.total_cost == pytest.approx(expected.total_cost)
    if actual.is_success:
        again = solver.solve(melody, chords, key, relax_hard_gates=relaxed)
        assert actual.voicings == again.voicings


def test_initial_cache_cannot_cross_injected_rule_engines(monkeypatch):
    class InitialCost(RuleEngine):
        def __init__(self, value):
            super().__init__()
            self.value = value

        def validate(self, **kwargs):
            return ValidationResult(True, [], self.value)

    monkeypatch.setattr(viterbi, "generate_candidate_voicings", lambda **_: [Voicing(64, 60, 55, 48)])
    clear_solver_cache()
    assert ViterbiSolver(InitialCost(1)).solve([64], [Chord("T")]).total_cost == 1
    assert ViterbiSolver(InitialCost(7)).solve([64], [Chord("T")]).total_cost == 7


def test_empty_domain_and_invalid_lengths_are_failures():
    solver = ViterbiSolver()
    assert not solver.solve([], []).is_success
    assert not solver.solve([64], ["T", "D"]).is_success
    result = solver.solve([20], ["T"])
    assert not result.is_success and result.diagnostics[0]["step"] == 0


def test_cached_builtin_factors_follow_changed_weights_and_flags():
    solver = ViterbiSolver()
    melody, chords = [64, 65, 62, 60], ["T", "S6", "D65", "T"]
    solver.solve(melody, chords, "C Major")
    solver.rule_engine.weights["shortest_path"] = 3.5
    for unisons in (True, False):
        actual = solver.solve(melody, chords, "C Major", allow_adjacent_unisons=unisons)
        expected = solver._solve_fixed_plan(
            melody, chords, "C Major", allow_adjacent_unisons=unisons, shadow_search=exhaustive,
        )
        assert actual.is_success == expected.is_success
        assert actual.total_cost == pytest.approx(expected.total_cost)


def test_unison_protocol_is_restored_even_for_normal_solver():
    from src.harmony.rules.spacing import is_unisons_allowed, set_unisons_allowed
    original = is_unisons_allowed()
    try:
        set_unisons_allowed(True)
        ViterbiSolver().solve([64], ["T"], allow_adjacent_unisons=False)
        assert is_unisons_allowed()
    finally:
        set_unisons_allowed(original)


def test_candidate_cache_distinguishes_core_chord_inversions():
    from src.harmony.solver.state_generator import clear_candidate_cache, generate_candidate_voicings
    chords = [Chord("T"), Chord("T", inversion=1)]
    fresh = []
    for chord in chords:
        clear_candidate_cache()
        fresh.append(generate_candidate_voicings(64, chord, Key.parse("C Major")))
    # Match the existing generator/validator semantics; do not redefine the
    # separate rich-Chord figured-bass convention in this cache regression.
    for order in ([0, 1], [1, 0]):
        clear_candidate_cache()
        for i in order:
            assert generate_candidate_voicings(64, chords[i], Key.parse("C Major")) == fresh[i]


def test_initial_cache_distinguishes_rich_chord_inversions(monkeypatch):
    monkeypatch.setattr(viterbi, "generate_candidate_voicings", lambda **_: [Voicing(64, 60, 55, 48)])
    clear_solver_cache()
    solver = ViterbiSolver()
    assert solver.solve([64], [Chord("T")]).is_success
    assert not solver.solve([64], [Chord("T", inversion=1)]).is_success
    clear_solver_cache()
    assert not solver.solve([64], [Chord("T", inversion=1)]).is_success
    assert solver.solve([64], [Chord("T")]).is_success


@pytest.mark.parametrize("dominant", [Chord("D43"), Chord("D", inversion=2, is_seventh=True), Chord("D-43")])
def test_passing_d43_factor_guard_uses_the_normalized_chord(dominant):
    from src.harmony.solver.realization import TransitionLayer
    from src.harmony.solver.search import _search_pairs
    from src.harmony.solver.viterbi import SolverStepDiagnostic
    key, tonic, tonic6 = Key.parse("C Major"), Chord("T"), Chord("T6")
    lattice = [[Voicing(76, 72, 67, 48)], [Voicing(77, 71, 67, 50)], [Voicing(79, 72, 67, 52)]]
    engine = RuleEngine()
    layers = [TransitionLayer(engine, tonic, dominant, key, False, False, False, False, False, False),
              TransitionLayer(engine, dominant, tonic6, key, False, False, False, False, False, False,
                              prev2_chord=tonic)]
    # This is the textbook's nonfinal T–D43–T6 passage, not a cadence on T6.
    steps = [SolverStepDiagnostic(i, c.function, domain[0].s, 1, 1)
             for i, (c, domain) in enumerate(zip([tonic, dominant, tonic6], lattice))]
    initial = [engine.compute_initial_cost(lattice[0][0], tonic, key)]
    expected = exhaustive(lattice, layers, initial, [[]], steps)
    actual = _search_pairs(lattice, layers, initial, [[]], steps)
    # The pre-existing bass helper interprets rich D/inversion differently from
    # canonical D43. Preserve that actual rule profile, while requiring exact
    # agreement with full evaluation for all public representations.
    assert expected.is_success == (dominant.function != "D")
    assert actual.is_success == expected.is_success
    assert actual.total_cost == pytest.approx(expected.total_cost)
