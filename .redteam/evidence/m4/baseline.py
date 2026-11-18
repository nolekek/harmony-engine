"""Reproduce M4 baseline measurements from existing M3 and Golden fixtures."""

import argparse
from collections import Counter
from contextlib import ExitStack
import cProfile
import ctypes
from ctypes import wintypes
from dataclasses import asdict
from functools import wraps
import hashlib
import json
import logging
import os
from pathlib import Path
import platform
import pstats
import re
import runpy
import socket
from statistics import median, quantiles
import subprocess
import sys
from threading import Thread
from time import perf_counter, sleep
from unittest.mock import patch

import httpx
import uvicorn

from backend import api, service
from backend.main import app
from src.harmony.analysis import analyze_melody
from src.harmony.core.types import Chord, Key, TimeSignature
from src.harmony.orchestration import _ShadowOrchestrator
from src.harmony.solver import search
from src.harmony.solver.realization import TransitionLayer
from src.harmony.solver.state_generator import clear_candidate_cache
from src.harmony.solver.viterbi import ViterbiSolver, clear_solver_cache
from src.harmony.syntax.grammar import HarmonicGrammar


def cases():
    golden = runpy.run_path("tests/test_performance.py")["GOLDEN_BENCHMARKS"]
    live = json.loads(Path(".redteam/evidence/m3/live.json").read_text(encoding="utf8"))
    dense = next(row for row in live if row["case"] == "g_maj_28_dense")
    return golden + [
        dict(golden[1], name="c_maj_32", melody=golden[1]["melody"] * 4),
        dict(golden[1], name="c_maj_64", melody=golden[1]["melody"] * 8),
        dict(golden[3], name="g_maj_28_dense", melody=golden[3]["melody"] * 4,
             expected_top_chords=[dense["legacy"]["plans"][0]["chords"]],
             flags={"max_plans": 100, "allow_extended_ranges": True, "allow_adjacent_unisons": True}),
        {"name": "fallback", "key": "C Major", "melody": [72, 71, 69], "flags": {"max_plans": 1}},
        {"name": "strict_first", "key": "C Major", "melody": golden[0]["melody"],
         "flags": {"relax_hard_gates": True}},
        {"name": "blocked_rules", "key": "C Major", "melody": [60, 63, 64, 62, 60]},
    ]


class MemoryCounters(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("faults", wintypes.DWORD),
        *[(name, ctypes.c_size_t) for name in (
            "peak_rss", "rss", "peak_paged", "paged", "peak_nonpaged", "nonpaged",
            "pagefile", "peak_pagefile",
        )],
    ]


def memory():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    query = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    query.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
    query.restype = wintypes.BOOL
    values = MemoryCounters()
    values.size = ctypes.sizeof(values)
    if not query(kernel.GetCurrentProcess(), ctypes.byref(values), values.size):
        raise ctypes.WinError(ctypes.get_last_error())
    return {"rss_bytes": values.rss, "peak_rss_bytes": values.peak_rss}


def digest(data):
    packed = json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf8")
    return hashlib.sha256(packed).hexdigest()


def fixed_input(case, mode):
    key = Key.parse(case["key"])
    melody = [{"pitch": pitch, "duration": "half"} for pitch in case["melody"]]
    flags = case.get("flags", {})
    analysis = analyze_melody(
        melody, TimeSignature.parse("4/4"), flags.get("allow_extended_ranges", False), profile="rest"
    )
    grammar = HarmonicGrammar(key)
    plans = (
        [[Chord(function) for function in case["expected_top_chords"][0]]] if mode == "fixed"
        else grammar.generate_plans([dict(note) for note in analysis.melody], key, 50)
    )
    assert plans
    return analysis.melody, plans, key, {
        "allow_extended_ranges": analysis.effective_extended_ranges,
        "allow_adjacent_unisons": flags.get("allow_adjacent_unisons", False),
        "relax_hard_gates": False,
    }


class Observations:
    def __init__(self, stack, profile):
        self.profile = cProfile.Profile() if profile else None
        self.active = False
        self.widths = Counter()
        self.pair_widths = Counter()
        self.plan_counts = Counter()
        self.arcs = 0
        self.repeated_arcs = 0
        self.arc_keys = arc_keys = set()
        arc_key_limit = 20000
        self.snapshots = []
        self.stops = []

        solve = ViterbiSolver._solve_fixed_plan
        save = search._PrefixSnapshots.save
        get = search._PrefixSnapshots.get
        fallback = service.HarmonizationService._replanning_candidates
        evaluate = TransitionLayer.evaluate
        observed = self

        @wraps(evaluate)
        def record_arc(layer, prev2, prev, curr):
            observed.arcs += 1
            key = (
                layer.prev_chord, layer.curr_chord, layer.key, layer.is_downbeat, layer.is_final,
                layer.phrase_boundary, layer.relax_soprano_intervals, layer.allow_adjacent_unisons,
                layer.relax_hard_gates, layer.engine.allow_extended_ranges, prev2, prev, curr,
            )
            if key in arc_keys:
                observed.repeated_arcs += 1
            elif len(arc_keys) < arc_key_limit:
                arc_keys.add(key)
            return evaluate(layer, prev2, prev, curr)

        @wraps(solve)
        def record_solve(solver, *args, **kwargs):
            result = solve(solver, *args, **kwargs)
            observed.widths.update(step.reachable_candidates_count for step in (result.step_diagnostics or ()))
            name = "exact" if kwargs.get("shadow_search") else "legacy"
            observed.plan_counts[name] += 1
            observed.plan_counts[name + "_strict_success"] += (
                result.is_success and not result.had_relaxed_violations
            )
            return result

        @wraps(save)
        def record_save(cache, key, frontier):
            observed.pair_widths[len(frontier.costs)] += 1
            save(cache, key, frontier)

        @wraps(get)
        def record_get(cache, key):
            result = get(cache, key)
            if result is not None:
                observed.pair_widths[len(result.costs)] += 1
            return result

        @wraps(fallback)
        def record_fallback(facade, **kwargs):
            result = fallback(facade, **kwargs)
            observed.plan_counts["fallback_calls"] += 1
            observed.plan_counts["fallback_candidates"] += len(result)
            return result

        class Stops(logging.Handler):
            def emit(self, record):
                if "reached timeout limit" in record.msg:
                    observed.stops.append(("deadline", *record.args[1:]))
                if "Early stopping triggered" in record.msg:
                    observed.stops.append(("stagnation", *record.args[:2]))

        log = logging.getLogger("backend.service")
        handler = Stops()
        log.addHandler(handler)
        stack.callback(log.removeHandler, handler)
        stack.enter_context(patch.object(ViterbiSolver, "_solve_fixed_plan", record_solve))
        stack.enter_context(patch.object(search._PrefixSnapshots, "save", record_save))
        stack.enter_context(patch.object(search._PrefixSnapshots, "get", record_get))
        stack.enter_context(patch.object(service.HarmonizationService, "_replanning_candidates", record_fallback))
        if not profile:
            stack.enter_context(patch.object(TransitionLayer, "evaluate", record_arc))

    def call(self, fn, *args):
        if self.profile is None or self.active:
            return fn(*args)
        self.active = True
        try:
            return self.profile.runcall(fn, *args)
        finally:
            self.active = False

    def data(self):
        tracked = {
            "evaluate", "_advance", "_payload_size", "retained_size", "parse_chord_symbol",
            "_generate_ranked_plans", "_generate_plans_pass", "_cadence_template_plans",
            "is_valid_syntax_transition", "_cached_is_valid_syntax_transition",
            "build_colored_musicxml", "format_ascii_score",
        }
        stats = pstats.Stats(self.profile) if self.profile is not None else None
        functions = sorted(stats.stats.items(), key=lambda item: item[1][3], reverse=True) if stats else []
        return {
            "reachable_voicings_histogram": self.widths,
            "reachable_pairs_histogram": self.pair_widths,
            "plans": self.plan_counts,
            "snapshots": [
                {"hits": cache.hits, "computed": cache.computed_layers, "peak_bytes": cache.peak_bytes}
                for cache in self.snapshots
            ],
            "stops": self.stops,
            "checked_arcs": self.arcs if not stats else sum(
                vals[1] for (file, _, name), vals in functions
                if name == "evaluate" and Path(file).name == "realization.py"
            ),
            "repeated_arcs_lower_bound": self.repeated_arcs if not stats else None,
            "tracked_arc_signatures": len(self.arc_keys) if not stats else None,
            "cpu_profile_seconds": stats.total_tt if stats else None,
            "profile": [
                {"file": str(Path(file).name), "function": name, "calls": total,
                 "exclusive_s": self_time, "cumulative_s": cumulative}
                for (file, _, name), (_, total, self_time, cumulative, _) in
                functions
                if name in tracked
            ],
        }


def start_http(stack):
    sock = stack.enter_context(socket.socket())
    sock.bind(("127.0.0.1", 0))
    address, port = sock.getsockname()
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, lifespan="off"))
    thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()

    def stop():
        server.should_exit = True
        thread.join(timeout=10)
        assert not thread.is_alive()

    stack.callback(stop)
    deadline = perf_counter() + 10
    while not server.started:
        if not thread.is_alive() or perf_counter() > deadline:
            raise RuntimeError("Loopback REST server failed to start")
        sleep(0.01)
    return stack.enter_context(httpx.Client(base_url=f"http://{address}:{port}", timeout=90, trust_env=False))


def reset_caches():
    service.clear_service_cache()
    clear_solver_cache()
    clear_candidate_cache()
    HarmonicGrammar._cached_is_valid_syntax_transition.cache_clear()


def result_data(result):
    data = asdict(result)
    if not data["is_success"]:
        data["total_cost"] = None
    return data


def worker(args):
    case = next(case for case in cases() if case["name"] == args.case)
    use_shadow = args.route == "shadow"
    logging.getLogger().setLevel(logging.ERROR)
    # Keep service stop events for the observer while suppressing console output.
    logging.getLogger("backend.service").setLevel(logging.INFO)
    logging.getLogger("backend.service").propagate = False
    logging.getLogger("backend.service").addHandler(logging.NullHandler())
    with ExitStack() as stack:
        observe = Observations(stack, args.profile) if args.profile or args.observe else None
        instrument = observe.call if observe else lambda fn, *values: fn(*values)

        def shadow_solver():
            solver = _ShadowOrchestrator()
            if observe:
                observe.snapshots.append(solver.snapshots)
            return solver

        if args.mode == "rest":
            client = start_http(stack)
            tonic, mode = case["key"].split()
            request = {
                "melody": [{"pitch": pitch, "duration": "half"} for pitch in case["melody"]],
                "key": {"tonic": tonic, "mode": mode}, "time_signature": "4/4",
                "max_plans": 50, **case.get("flags", {}),
            }

            class Facade:
                def harmonize(self, payload):
                    facade = service.HarmonizationService()
                    if use_shadow:
                        facade._shadow = shadow_solver()
                    return instrument(facade.harmonize, payload)

            stack.enter_context(patch.object(api, "harmonization_service", Facade()))
            assert client.get("/api/health").is_success

            def call():
                response = client.post("/api/harmonize", json=request)
                response.raise_for_status()
                return response

            parameters = request
            reset_caches()
        else:
            melody, plans, key, options = fixed_input(case, args.mode)
            parameters = {"melody": melody, "plans": [[c.function for c in plan] for plan in plans],
                          "key": case["key"], "options": options}
            reset_caches()

            def call():
                solve = shadow_solver().solve if use_shadow else ViterbiSolver().solve
                return instrument(
                    lambda: [solve(melody=melody, chords=plan, key=key, **options) for plan in plans]
                )

        if args.cache == "warm":
            call()
        initial_memory = memory()
        rows = []
        for _ in range(args.repeats):
            if args.cache == "cold":
                reset_caches()
            elif args.mode == "rest":
                service.clear_service_cache()
            start = perf_counter()
            result = call()
            elapsed = (perf_counter() - start) * 1000
            rss = memory()
            if args.mode == "rest":
                data = result.json()
                compute = data.pop("latency_ms")
                strict = bool(data["is_success"] and not data.get("relaxed", False))
                musical = [(c["chords"], c["voicings"], c["cost"]) for c in data.get("candidates", [])]
                row = {"service_reported_ms": compute, "strict_success": int(strict), "total": 1,
                       "solutions": len(musical), "musical_hash": digest(musical),
                       "error": (data.get("error") or {}).get("code")}
                if case["name"] == "g_maj_28_dense":
                    row["ranked_costs"] = [candidate[2] for candidate in musical]
            else:
                data = [result_data(item) for item in result]
                musical = [(item.is_success, item.voicings, item.total_cost if item.is_success else None)
                           for item in result]
                row = {"strict_success": sum(item.is_success and not item.had_relaxed_violations for item in result),
                       "total": len(result), "musical_hash": digest(musical)}
            rows.append({"ms": elapsed, **rss, "response_hash": digest(data), **row})
        return {
            "case": args.case, "length": len(case["melody"]), "mode": args.mode,
            "route": args.route, "cache": args.cache, "parameters": parameters,
            "initial_memory": initial_memory, "rows": rows,
            "instrumented": observe.data() if observe else None,
        }


def summary(rows):
    times = [row["ms"] for row in rows]
    result = {
        "n": len(rows), "p50_ms": round(median(times), 3),
        "peak_rss_mib": round(max(row["peak_rss_bytes"] for row in rows) / 1048576, 3),
        "strict_success": sum(row["strict_success"] for row in rows),
        "total": sum(row["total"] for row in rows),
    }
    if len(times) >= 20:
        percentiles = quantiles(times, n=100, method="inclusive")
        result.update(p95_ms=round(percentiles[94], 3), p99_ms=round(percentiles[98], 3))
    return result


def run(args):
    output = args.output
    power_scheme = subprocess.check_output(["powercfg", "/getactivescheme"])
    scheme_guid = re.search(rb"\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b", power_scheme)
    meta = {
        "kind": "environment", "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True).strip(),
        "python": sys.version, "os": platform.platform(), "cpu": os.environ.get("PROCESSOR_IDENTIFIER"),
        "power_scheme_guid": scheme_guid.group().decode("ascii") if scheme_guid else None,
        "python_hash_seed": os.environ.get("PYTHONHASHSEED"),
        "rest_timeout_seconds": service.HARMONIZE_TIMEOUT_SEC,
    }
    if args.baseline_root:
        meta["baseline_commit"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=args.baseline_root, text=True,
        ).strip()
        assert meta["commit"] != meta["baseline_commit"]
    with output.open("x", encoding="utf8") as stream:
        print(json.dumps(meta, ensure_ascii=False), file=stream, flush=True)
        groups = [(mode, idx, case) for mode in ("fixed", "pool", "rest")
                  for idx, case in enumerate(cases())
                  if mode == "rest" or idx < 5 or (mode == "fixed" and case["name"] == "g_maj_28_dense")]
        for mode, idx, case in groups:
            if args.case and case["name"] != args.case:
                continue
            regimes = (("cold", args.short_repeats if idx < 5 else args.long_repeats),
                       ("warm", args.short_repeats if idx < 5 else args.long_repeats),
                       ("observe", 1), ("profile", 1))
            for regime_index, (cache, n) in enumerate(regimes):
                routes = ("legacy", "shadow") if idx % 2 == 0 else ("shadow", "legacy")
                if args.baseline_root:
                    routes += ("m4",)
                    shift = (idx + regime_index) % len(routes)
                    routes = routes[shift:] + routes[:shift]
                for route in routes:
                    if args.route and route != args.route:
                        continue
                    worker_route = "shadow" if route == "m4" else route
                    cwd = args.baseline_root if args.baseline_root and route != "m4" else None
                    options = ["--worker", "--mode", mode, "--case", case["name"], "--route", worker_route,
                               "--cache", cache if cache in ("cold", "warm") else "cold", "--repeats", str(n)]
                    if cache in ("observe", "profile"):
                        options.append("--" + cache)
                    code = "import runpy; runpy.run_path(sys.argv.pop(1), run_name='__main__')"
                    result = subprocess.check_output(
                        [sys.executable, "-c", "import sys; " + code, __file__, *options],
                        cwd=cwd, text=True, encoding="utf8", env=dict(os.environ, PYTHONIOENCODING="utf8"),
                    )
                    row = json.loads(result)
                    row["route"] = route
                    row["summary"] = summary(row["rows"])
                    print(json.dumps(row, ensure_ascii=False, separators=(",", ":")), file=stream, flush=True)
                    print(mode, case["name"], cache, route, row["summary"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--baseline-root", type=Path, help="Interleave baseline variants from this checkout with M4")
    parser.add_argument("--short-repeats", type=int, default=30)
    parser.add_argument("--long-repeats", type=int, default=3)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--case")
    parser.add_argument("--mode", choices=("fixed", "pool", "rest"))
    parser.add_argument("--route", choices=("legacy", "shadow"))
    parser.add_argument("--cache", choices=("cold", "warm"))
    parser.add_argument("--repeats", type=int)
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--observe", action="store_true")
    options = parser.parse_args()
    if options.worker:
        print(json.dumps(worker(options), ensure_ascii=False, allow_nan=False))
    else:
        run(options)
