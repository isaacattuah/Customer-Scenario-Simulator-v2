"""Grade the grader: validate the coach agent (LLM-as-judge).

An LLM judge you haven't tested is just vibes with JSON. This harness runs each
hand-labeled golden transcript through the coach N times and checks three things:

  1. CONSISTENCY  — per-dimension score spread across runs is <= expected max
                    (a judge that swings 1->5 on the same transcript is useless).
  2. CALIBRATION  — the median score per dimension lands in the hand-labeled range,
                    and hidden_objective_uncovered matches the label.
  3. RANKING      — total scores rank strong > mixed > weak (the judge can tell a
                    good CE conversation from a bad one).

Run:  python -m evals.judge_consistency          (from simulator-v2/)
      python -m evals.judge_consistency --runs 5
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys

import yaml

# Allow running as a script from the repo root.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app import coach  # noqa: E402

HERE = pathlib.Path(__file__).parent
GOLDEN_DIR = HERE / "golden_transcripts"
EXPECTED = yaml.safe_load((HERE / "expected.yaml").read_text())


def load_golden() -> dict[str, dict]:
    out = {}
    for name in ("strong", "mixed", "weak"):
        out[name] = json.loads((GOLDEN_DIR / f"{name}.json").read_text())
    return out


def grade_n_times(golden: dict, runs: int) -> list[dict]:
    results = []
    for i in range(runs):
        sc = coach.grade(golden["persona_card"], golden["turns"])
        by_dim = {s["dimension"]: int(s["score"]) for s in sc["scores"]}
        results.append(
            {
                "by_dim": by_dim,
                "total": sum(by_dim.values()),
                "hidden": bool(sc.get("hidden_objective_uncovered", False)),
            }
        )
        print(f"    run {i + 1}/{runs}: total={results[-1]['total']} "
              f"hidden={results[-1]['hidden']} {by_dim}")
    return results


def median_int(xs: list[int]) -> float:
    return statistics.median(xs)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()

    golden = load_golden()
    max_spread = EXPECTED["consistency_max_spread"]
    dim_ids = coach.DIMENSION_IDS

    all_results: dict[str, list[dict]] = {}
    failures: list[str] = []

    for name in ("strong", "mixed", "weak"):
        print(f"\n== Grading '{name}' transcript {args.runs}x ==")
        all_results[name] = grade_n_times(golden[name], args.runs)

    # --- 1. Consistency + 2. Calibration -------------------------------------
    print("\n" + "=" * 72)
    print("CONSISTENCY & CALIBRATION")
    print("=" * 72)
    header = f"{'transcript':<9} {'dimension':<20} {'scores':<14} {'spread':<7} {'median':<7} {'expected':<10} {'ok'}"
    print(header)
    print("-" * len(header))

    for name in ("strong", "mixed", "weak"):
        exp = EXPECTED["transcripts"][name]
        runs = all_results[name]
        for dim in dim_ids:
            scores = [r["by_dim"].get(dim, 0) for r in runs]
            spread = max(scores) - min(scores)
            med = median_int(scores)
            lo, hi = exp["dimensions"][dim]
            consistent = spread <= max_spread
            calibrated = lo <= med <= hi
            ok = consistent and calibrated
            if not consistent:
                failures.append(f"{name}/{dim}: spread {spread} > {max_spread}")
            if not calibrated:
                failures.append(f"{name}/{dim}: median {med} outside [{lo},{hi}]")
            print(f"{name:<9} {dim:<20} {str(scores):<14} {spread:<7} {med:<7} "
                  f"{f'[{lo},{hi}]':<10} {'✓' if ok else '✗'}")

        # hidden objective label check (majority vote across runs)
        hidden_votes = sum(r["hidden"] for r in runs)
        hidden_call = hidden_votes > len(runs) / 2
        exp_hidden = exp["hidden_objective_uncovered"]
        ok_hidden = hidden_call == exp_hidden
        if not ok_hidden:
            failures.append(
                f"{name}/hidden_objective: judged {hidden_call}, expected {exp_hidden}")
        print(f"{name:<9} {'hidden_objective':<20} {str([r['hidden'] for r in runs]):<14} "
              f"{'':<7} {'':<7} {str(exp_hidden):<10} {'✓' if ok_hidden else '✗'}")

    # --- 3. Ranking ----------------------------------------------------------
    print("\n" + "=" * 72)
    print("RANKING (mean total score across runs)")
    print("=" * 72)
    means = {n: statistics.mean(r["total"] for r in all_results[n])
             for n in ("strong", "mixed", "weak")}
    for n in ("strong", "mixed", "weak"):
        print(f"  {n:<8} mean total = {means[n]:.1f}  (of {len(dim_ids) * 5})")
    got_order = sorted(means, key=means.get, reverse=True)
    want_order = EXPECTED["ranking"]
    rank_ok = got_order == want_order
    if not rank_ok:
        failures.append(f"ranking {got_order} != expected {want_order}")
    print(f"  ranking: {' > '.join(got_order)}  "
          f"{'✓ matches expected' if rank_ok else '✗ expected ' + ' > '.join(want_order)}")

    # --- Verdict -------------------------------------------------------------
    print("\n" + "=" * 72)
    if failures:
        print(f"RESULT: FAIL ({len(failures)} issue(s))")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("RESULT: PASS — judge is consistent, calibrated, and ranks correctly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
