"""Classify real Greensleeves failures; independently enumerate selected frontiers."""

import json
from math import inf
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.harmony.pipeline import Harmonizer  # noqa: E402
from src.harmony.solver.viterbi import SolverResult  # noqa: E402
from src.harmony.workflow import ThreeModuleWorkflow  # noqa: E402


def main():
    cases = json.loads((ROOT / "verification/fix-feedback/corpus.json").read_text())
    rows = []
    for case in cases:
        if case["id"] not in {"greensleeves_18_extended", "greensleeves_36_extended"}:
            continue
        owner = Harmonizer()
        original = owner.solver.solve
        examples = {}

        def observed(**kwargs):
            result = original(**kwargs)
            if not result.is_success and result.diagnostics:
                d = result.diagnostics[0]
                signature = (d.get("step"), d.get("chord"), "no candidate" in result.message)
                examples.setdefault(signature, (kwargs, result))
            return result

        owner.solver.solve = observed
        ThreeModuleWorkflow(owner).run(
            case["melody"], case["key"], time_signature=case["meter"], max_plans=50,
            allow_extended_ranges=True, deadline=time.perf_counter() + 4, profile="rest",
        )
        for signature, (kwargs, expected) in examples.items():
            nodes = [0]
            until = time.perf_counter() + 3

            def oracle(lattice, layers, initial, ids, steps):
                best, winner = inf, None

                def visit(path, cost):
                    nonlocal best, winner
                    nodes[0] += 1
                    if nodes[0] > 50000 or time.perf_counter() >= until:
                        raise TimeoutError("enumeration limit; no impossibility claim")
                    t = len(path)
                    if t == len(lattice):
                        if cost < best:
                            best, winner = cost, list(path)
                        return
                    for j, voice in enumerate(lattice[t]):
                        local = initial[j] if t == 0 else layers[t - 1].evaluate(
                            path[t - 2] if t >= 2 else None, path[t - 1], voice,
                        )[0]
                        if local < inf:
                            visit(path + [voice], cost + local)

                visit([], 0.0)
                return SolverResult(winner is not None, winner, best, [])

            row = dict(case=case["id"], failure=signature,
                       chords=[c.function for c in kwargs["chords"]], diagnostics=expected.diagnostics)
            try:
                actual = owner.solver._solve_fixed_plan(**kwargs, shadow_search=oracle)
                row.update(complete=True, visited_prefixes=nodes[0], success=actual.is_success,
                           matches_dp=(actual.is_success == expected.is_success
                                       and actual.total_cost == expected.total_cost))
            except TimeoutError as error:
                row.update(complete=False, visited_prefixes=nodes[0], reason=str(error))
            rows.append(row)
            print(json.dumps(row), flush=True)
    (Path(__file__).parent / "greensleeves-diagnosis.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
