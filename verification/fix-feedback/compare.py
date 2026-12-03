"""Published-score counterfactuals; no injected planner/solver or changed melodies."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.harmony.pipeline import Harmonizer  # noqa: E402
from src.harmony.solver.viterbi import clear_solver_cache  # noqa: E402
from src.harmony.solver.state_generator import clear_candidate_cache  # noqa: E402
from src.harmony.workflow import ThreeModuleWorkflow  # noqa: E402

OUT = Path(__file__).resolve().parent
SOURCE = Path('D:/Harmony/verification/audit-current')
cases = {c['id']: c for f in ['corpus.json', 'supplement_corpus.json'] for c in json.loads((SOURCE / f).read_text())}
cases = [c for k, c in cases.items() if k not in {'greensleeves_18', 'greensleeves_36'}]
rows = []
for case in cases:
    for feedback in [False, True]:
        clear_solver_cache()
        clear_candidate_cache()
        start = time.perf_counter()
        result = ThreeModuleWorkflow(Harmonizer()).run(
            case['melody'], case['key'], time_signature=case['meter'], max_plans=50,
            allow_extended_ranges=case.get('extended', False), allow_replanning=feedback,
            deadline=start + 4, profile='rest')
        best = result.best_solution
        row = {'case': case['id'], 'feedback': feedback, 'success': result.is_success,
               'ms': round((time.perf_counter() - start) * 1000, 2),
               'cost': best.cost if best else None, 'analysis': result.analysis,
               'trace': result.module_trace, 'diagnostics': result.diagnostics,
               'chords': [c.function for c in best.chords] if best else [],
               'voicings': [[v.s, v.a, v.t, v.b] for v in best.voicings] if best else []}
        rows.append(row)
        (OUT / 'comparison.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        print(json.dumps({k: row[k] for k in ['case', 'feedback', 'success', 'ms', 'cost']}), flush=True)
