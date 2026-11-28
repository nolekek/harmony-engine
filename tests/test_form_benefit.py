"""Native published-score counterfactuals and form-context regression cases."""
import json
from pathlib import Path
import time
import pytest
from src.harmony.pipeline import Harmonizer
from src.harmony.workflow import ThreeModuleWorkflow
from src.harmony.form import MelodyAnalyzer
from src.harmony.core.types import Key, TimeSignature
from src.harmony.rules.engine import RuleEngine
from src.harmony.solver.viterbi import ViterbiSolver, clear_solver_cache
from src.harmony.solver.state_generator import clear_candidate_cache

CASES={c["id"]:c for c in json.loads((Path(__file__).resolve().parents[1]/"verification/fix-feedback/corpus.json").read_text(encoding="utf-8"))}


def run(case, *, form=True, max_plans=50, notes=None):
    clear_solver_cache()
    clear_candidate_cache()
    workflow=ThreeModuleWorkflow(Harmonizer())
    if not form:
        workflow.analyzer.revise=lambda *_:None
    return workflow.run(notes if notes is not None else case["melody"],case["key"],time_signature=case["meter"],
        max_plans=max_plans,allow_extended_ranges=case.get("extended",False),profile="rest",deadline=time.perf_counter()+4)


def test_published_ode_keeps_pre_regression_quality_under_current_rules():
    result=run(CASES["ode_30"])
    assert result.is_success and result.best_solution.cost<=123.35


def test_closing_anticipation_remains_legal_in_explicit_plan():
    # C anticipates the final tonic while the lower voices still hold II6.
    # The Ode fix restores a bounded planner policy, not a validator ban.
    from backend.grader import grade_satb_solution
    durations = ["quarter", "dotted_quarter", "eighth", "half"]
    notes = [dict(pitch=p, duration=d) for p, d in zip([64, 65, 60, 60], durations)]
    chords = ["T", "II6", "II6", "T"]
    result = ViterbiSolver().solve(notes, chords, "C Major")
    assert result.is_success
    report = grade_satb_solution(result.voicings, "C Major", chords, durations=durations)
    assert report.is_valid


def test_real_noel_form_revision_improves_actual_satb_and_keeps_its_context():
    case=CASES["noel_13"]
    original=run(case,form=False)
    revised=run(case)
    assert revised.is_success and original.is_success
    assert revised.best_solution.cost<original.best_solution.cost
    assert revised.analysis["revision"]>0
    assert original.analysis["boundaries"]==[3,7,10]
    assert revised.analysis["boundaries"]==[3,10]
    assert revised.best_solution.voicings!=original.best_solution.voicings
    selection=next(s for s in revised.module_trace if s["reason"]=="form_revision_selected")
    assert selection["request"]["step"]==7 and selection["request"]["rule_ids"]
    assert selection["cost"]==revised.best_solution.cost
    analysis=MelodyAnalyzer().analyze(case["melody"],TimeSignature.parse(case["meter"]),False,profile="rest",key=case["key"])
    notes=[dict(n,phrase_boundary=i in revised.analysis["boundaries"]) for i,n in enumerate(analysis.context.melody)]
    engine=RuleEngine()
    for solution in revised.solutions:
        for i,v in enumerate(solution.voicings):
            checked=engine.validate(prev_voicing=solution.voicings[i-1] if i else None,curr_voicing=v,
                prev_chord=solution.chords[i-1] if i else None,curr_chord=solution.chords[i],key=case["key"],
                prev2_voicing=solution.voicings[i-2] if i>=2 else None,prev2_chord=solution.chords[i-2] if i>=2 else None,
                next_voicing=solution.voicings[i+1] if i+1<len(notes) else None,
                next_chord=solution.chords[i+1] if i+1<len(notes) else None,
                is_downbeat=notes[i]["is_downbeat"],phrase_boundary=notes[i]["phrase_boundary"],is_final_chord=i==len(notes)-1,
                metric_strength=notes[i]["metric_strength"],next_metric_strength=notes[i+1]["metric_strength"] if i+1<len(notes) else None)
            assert not [v.rule_id for v in checked.violations if v.is_hard]
    assert revised.module_trace[-1]["evaluated_plans"]<=150


def test_revised_form_cannot_discard_original_tail_repair_incumbent():
    case=CASES["noel_25"]
    frozen=run(case,form=False,max_plans=8,notes=case["melody"][:7])
    revised=run(case,max_plans=8,notes=case["melody"][:7])
    assert frozen.is_success and revised.is_success
    assert revised.best_solution.cost<=frozen.best_solution.cost==33.9
    assert revised.analysis["boundaries"]==frozen.analysis["boundaries"]


def test_explicit_phrase_cannot_be_merged_to_obtain_the_cheaper_noel_plan():
    case=CASES["noel_13"]
    notes=[dict(n) for n in case["melody"]]
    notes[7]["phrase_boundary"]=True
    result=run(case,notes=notes)
    assert result.is_success and 7 in result.analysis["boundaries"]
    assert not any(s.get("request",{}).get("step")==7 for s in result.module_trace if s["reason"]=="form_revision_selected")


@pytest.mark.parametrize("field,value",[("phrase_boundary",True),("is_downbeat",True),("metric_strength",3)])
def test_early_stopping_is_not_inherited_by_another_analysis_context(field,value):
    solver=ViterbiSolver(early_stopping_k=1)
    notes=[{"pitch":64,"duration":"half","is_downbeat":False,"phrase_boundary":False,"metric_strength":1} for _ in range(16)]
    for _ in range(3):
        assert solver.solve(notes,["T"]*16,Key.parse("C Major")).is_success
    assert not solver.solve(notes,["T"]*16,"C Major").is_success
    changed=[dict(n) for n in notes]
    changed[8][field]=value
    assert solver.solve(changed,["T"]*16,"C Major").is_success
