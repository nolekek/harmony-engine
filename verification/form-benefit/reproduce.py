# ruff: noqa: E402
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else str(ROOT))
from src.harmony.pipeline import Harmonizer
from src.harmony.workflow import ThreeModuleWorkflow
from src.harmony.solver.viterbi import clear_solver_cache
from src.harmony.solver.state_generator import clear_candidate_cache

cases = {c["id"]: c for c in json.loads((ROOT / "verification/fix-feedback/corpus.json").read_text(encoding="utf-8"))}
rows = []
for name, n, maxplans in [("ode_30", 30, 50), ("noel_13", 13, 50), ("noel_25", 7, 8)]:
    for form in [False, True]:
        clear_solver_cache()
        clear_candidate_cache()
        w = ThreeModuleWorkflow(Harmonizer())
        if not form:
            w.analyzer.revise = lambda *_: None
        t = time.perf_counter()
        c = cases[name]
        r = w.run(
            c["melody"][:n],
            c["key"],
            time_signature=c["meter"],
            max_plans=maxplans,
            allow_extended_ranges=c.get("extended", False),
            deadline=t + 4,
            profile="rest",
        )
        rows.append(
            {
                "case": name,
                "n": n,
                "form": form,
                "cost": r.best_solution.cost if r.best_solution else None,
                "ms": round((time.perf_counter() - t) * 1000, 2),
                "analysis": r.analysis,
                "trace": r.module_trace,
                "chords": [c.function for c in r.best_solution.chords] if r.best_solution else [],
                "voices": [list(v) for v in r.best_solution.voicings] if r.best_solution else [],
            }
        )
        print(name, n, form, rows[-1]["cost"], r.analysis["revision"], flush=True)
(ROOT / "verification/form-benefit" / ("before.json" if len(sys.argv) > 1 else "after.json")).write_text(
    json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
)
assert rows[1]["cost"] is not None and rows[1]["cost"] <= 123.35, "Ode regression"
assert rows[3]["cost"] is not None and rows[3]["cost"] < rows[2]["cost"] and rows[3]["analysis"]["revision"] > 0, (
    "No useful form revision"
)
assert rows[5]["cost"] <= rows[4]["cost"], "Discarded incumbent"
