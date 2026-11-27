# ruff: noqa: E402
"""Published-score counterfactuals after source freeze; actual solver in every arm.
Controls: same initial pool, functions-only feedback, full feedback, wider blind pool.
The wider control has a different grammar beam; not a perfectly matched search policy.
"""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.harmony.pipeline import Harmonizer
from src.harmony.rules.engine import RuleEngine
from src.harmony.solver.viterbi import clear_solver_cache
from src.harmony.solver.state_generator import clear_candidate_cache
from src.harmony.workflow import ThreeModuleWorkflow
from src.harmony.export.midi import export_to_midi

OUT = Path(__file__).resolve().parent
SOURCE = Path('D:/Harmony/verification/audit-current')
cases = {c['id']: c for f in ['corpus.json', 'supplement_corpus.json'] for c in json.loads((SOURCE / f).read_text())}
cases = [c for k, c in cases.items() if k not in {'greensleeves_18', 'greensleeves_36'}]
rows = []
for repeat in range(2):
    modes = ['no_feedback','functions_only','full','wider_blind'] if repeat == 0 else ['full','no_feedback']
    for case in (cases if repeat == 0 else list(reversed(cases))):
        for mode in modes:
            clear_solver_cache()
            clear_candidate_cache()
            workflow = ThreeModuleWorkflow(Harmonizer())
            if mode == 'functions_only':
                workflow.analyzer.revise = lambda *_args: None
            counter = [0]
            solve = workflow.owner.solver.solve
            def observed_solve(**kwargs):
                counter[0] += 1
                return solve(**kwargs)
            workflow.owner.solver.solve = observed_solve
            start = time.perf_counter()
            result = workflow.run(case['melody'], case['key'], time_signature=case['meter'],
                max_plans=100 if mode == 'wider_blind' else 50, allow_extended_ranges=case.get('extended',False),
                allow_replanning=mode in {'functions_only','full'}, deadline=start+4, profile='rest')
            elapsed = time.perf_counter()-start
            best = result.best_solution
            hard = []
            if best:
                engine = RuleEngine(allow_extended_ranges=case.get('extended',False))
                for i,v in enumerate(best.voicings):
                    checked=engine.validate(prev_voicing=best.voicings[i-1] if i else None,curr_voicing=v,
                        prev_chord=best.chords[i-1] if i else None,curr_chord=best.chords[i],key=case['key'],
                        prev2_voicing=best.voicings[i-2] if i>=2 else None,prev2_chord=best.chords[i-2] if i>=2 else None,
                        next_voicing=best.voicings[i+1] if i+1<len(best.voicings) else None,
                        next_chord=best.chords[i+1] if i+1<len(best.chords) else None,
                        is_downbeat=best.metric_info[i]['is_downbeat'],is_final_chord=i==len(best.voicings)-1,
                        metric_strength=best.metric_info[i]['metric_strength'],
                        next_metric_strength=best.metric_info[i+1]['metric_strength'] if i+1<len(best.voicings) else None,
                        phrase_boundary=i in result.analysis['boundaries'])
                    hard.extend({'step':i,'rule':v.rule_id} for v in checked.violations if v.is_hard)
                export_to_midi(best.voicings,OUT/'midi'/f"{case['id']}-{mode}-{repeat}.mid",
                               durations=best.durations,time_signature=case['meter'])
            row={'case':case['id'],'mode':mode,'repeat':repeat,'success':result.is_success,
                'ms':round(elapsed*1000,2),'solver_calls':counter[0],'cost':best.cost if best else None,
                'hard_violations':hard,'analysis':result.analysis,'trace':result.module_trace,
                'diagnostics':result.diagnostics,'chords':[c.function for c in best.chords] if best else [],
                'voicings':[[v.s,v.a,v.t,v.b] for v in best.voicings] if best else []}
            rows.append(row)
            (OUT/'final_comparison.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps({k:row[k] for k in ['case','mode','repeat','success','ms','solver_calls','cost','hard_violations']}),flush=True)
