"""Bound child runs by wall time and sampled RSS; use Windows peak working set.

Run from either checkout with --root selecting the exact source tree. Outputs
are new evidence; the published corpus and old measurements are never changed.
"""

import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import sys
import time


class Counters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
            "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
            "PagefileUsage", "PeakPagefileUsage",
        )
    ]


def memory(handle):
    stats = Counters()
    stats.cb = ctypes.sizeof(stats)
    ok = ctypes.windll.psapi.GetProcessMemoryInfo(
        wintypes.HANDLE(handle), ctypes.byref(stats), stats.cb,
    )
    if not ok:
        raise ctypes.WinError()
    return stats.WorkingSetSize, stats.PeakWorkingSetSize


def worker(args):
    sys.path.insert(0, str(args.root))
    from src.harmony.pipeline import Harmonizer
    from src.harmony.workflow import ThreeModuleWorkflow
    from src.harmony.solver.viterbi import ViterbiSolver

    cases = json.loads((args.root / "verification/fix-feedback/corpus.json").read_text(encoding="utf-8"))
    failures = []
    start = time.perf_counter()
    if args.case == "g_major_fixed":
        result = ViterbiSolver().solve([71, 69, 71, 72, 71, 69, 67],
                                     ["T", "II6", "T6", "D43", "T6", "D6", "T"], "G Major")
        data = dict(success=result.is_success, cost=result.total_cost if result.is_success else None,
                    voicings=[[v.s, v.a, v.t, v.b] for v in result.voicings] if result.voicings else [],
                    diagnostics=result.diagnostics)
    else:
        case = next(c for c in cases if c["id"] == args.case)
        owner = Harmonizer()
        solve = owner.solver.solve

        def observed(**kwargs):
            outcome = solve(**kwargs)
            if not outcome.is_success:
                failures.append(dict(message=outcome.message, diagnostics=outcome.diagnostics,
                                     domains=[d.candidates_count for d in outcome.step_diagnostics or []]))
            return outcome

        owner.solver.solve = observed
        result = ThreeModuleWorkflow(owner).run(
            case["melody"], case["key"], time_signature=case["meter"],
            max_plans=50, allow_extended_ranges=case.get("extended", False),
            deadline=start + 4, profile="rest",
        )
        best = result.best_solution
        data = dict(success=result.is_success, cost=best.cost if best else None,
                    chords=[c.function for c in best.chords] if best else [],
                    voicings=[[v.s, v.a, v.t, v.b] for v in best.voicings] if best else [],
                    status=result.search_status, diagnostics=result.diagnostics,
                    analysis=result.analysis, failed_plans=failures)
    data["search_ms"] = (time.perf_counter() - start) * 1000
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    data["peak_rss_mib"] = memory(kernel.GetCurrentProcess())[1] / 2**20
    print(json.dumps(data))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--case")
    args = parser.parse_args()
    if args.worker:
        worker(args)
        return
    rows = []
    for repeat in range(2):
        for case in ("g_major_fixed", "ode_30", "noel_13", "greensleeves_18_extended", "greensleeves_36_extended"):
            command = [sys.executable, str(Path(__file__).resolve()), "--root", str(args.root), "--worker", "--case", case]
            started = time.perf_counter()
            # File redirection avoids pipe-buffer stalls for detailed diagnostics.
            import tempfile
            with tempfile.TemporaryFile(mode="w+b") as output, tempfile.TemporaryFile(mode="w+b") as errors:
                child = subprocess.Popen(command, cwd=args.root, stdout=output, stderr=errors)
                peak = 0
                killed = None
                while child.poll() is None:
                    try:
                        current, reported_peak = memory(child._handle)
                        peak = max(peak, reported_peak)
                    except OSError:
                        current = 0
                    if current > 512 * 2**20 or time.perf_counter() - started > 30:
                        killed = "rss_limit" if current > 512 * 2**20 else "wall_limit"
                        child.kill()
                        break
                    time.sleep(0.01)
                child.wait()
                output.seek(0)
                errors.seek(0)
                raw = output.read().decode("utf-8", errors="replace")
                error = errors.read().decode("utf-8", errors="replace")
            row = dict(case=case, repeat=repeat, process_ms=(time.perf_counter() - started) * 1000,
                       sampled_peak_mib=peak / 2**20, returncode=child.returncode, killed=killed)
            if child.returncode == 0:
                row.update(json.loads(raw))
            else:
                row["error"] = error[-3000:]
            rows.append(row)
            args.output.write_text(json.dumps(rows, indent=2), encoding="utf-8")
            print(json.dumps({k: row.get(k) for k in ("case", "repeat", "success", "cost", "search_ms", "peak_rss_mib", "killed", "returncode")}), flush=True)


if __name__ == "__main__":
    main()
