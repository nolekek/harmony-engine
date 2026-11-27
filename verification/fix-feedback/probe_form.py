# ruff: noqa: E402
"""Exploratory native feedback search: every prefix6..30 of three source melodies, max8plans/1s."""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.harmony.pipeline import Harmonizer
from src.harmony.workflow import ThreeModuleWorkflow
from src.harmony.solver.viterbi import clear_solver_cache
from src.harmony.solver.state_generator import clear_candidate_cache

source = Path("D:/Harmony/verification/audit-current")
cases = {c["id"]: c for f in ["corpus.json", "supplement_corpus.json"] for c in json.loads((source / f).read_text())}
rows = []
for name in ["ode_30", "noel_25", "greensleeves_36_extended"]:
    c = cases[name]
    for n in range(6, min(30, len(c["melody"])) + 1):
        clear_solver_cache()
        clear_candidate_cache()

        def run(form):
            w = ThreeModuleWorkflow(Harmonizer())
            if not form:
                w.analyzer.revise = lambda *_: None
            return w.run(
                c["melody"][:n],
                c["key"],
                time_signature=c["meter"],
                max_plans=8,
                allow_extended_ranges=c.get("extended", False),
                deadline=time.perf_counter() + 1,
                profile="rest",
            )

        r = run(True)
        row = {
            "source": name,
            "n": n,
            "success": r.is_success,
            "revision": r.analysis["revision"],
            "cost": r.best_solution.cost if r.best_solution else None,
        }
        if row["revision"]:
            b = run(False)
            row.update(
                without_form_success=b.is_success,
                without_form_cost=b.best_solution.cost if b.best_solution else None,
                analysis=r.analysis,
                trace=r.module_trace,
                chords=[x.function for x in r.best_solution.chords] if r.best_solution else [],
                voicings=[list(v) for v in r.best_solution.voicings] if r.best_solution else [],
            )
            print(
                json.dumps({k: v for k, v in row.items() if k not in ["trace", "analysis", "chords", "voicings"]}),
                flush=True,
            )
        rows.append(row)
        Path("verification/fix-feedback/form_search.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
print("TOTAL", len(rows))
