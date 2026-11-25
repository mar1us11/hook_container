import argparse
import json
from pathlib import Path
from statistics import mean

from .scenarios import PRESETS, Scenario, make_scenario
from .simulation import compare

METRICS = ("avg_dwell", "moves", "missed", "energy", "shipped", "unshipped")


def main():
    parser = argparse.ArgumentParser(description="Compare two dispatch policies on identical inputs.")
    parser.add_argument("--preset", choices=PRESETS, default="late-service")
    parser.add_argument("--seed", type=int, default=42)
    scenarios = parser.add_mutually_exclusive_group()
    scenarios.add_argument("--scenario", type=Path, help="Run a scenario JSON file.")
    scenarios.add_argument("--suite", action="store_true", help="Run all presets on five consecutive seeds.")
    parser.add_argument("--json", action="store_true", help="Emit full metrics for every run.")
    args = parser.parse_args()

    if args.scenario:
        inputs = [(None, Scenario.model_validate_json(args.scenario.read_text(encoding="utf-8")))]
    elif args.suite:
        inputs = [(seed, make_scenario(preset, seed))
                  for preset in PRESETS for seed in range(args.seed, args.seed + 5)]
    else:
        inputs = [(args.seed, make_scenario(args.preset, args.seed))]

    results = [
        {"scenario": scenario.name, "seed": seed,
         **{policy: data["metrics"] for policy, data in compare(scenario).items()}}
        for seed, scenario in inputs
    ]
    if args.json:
        print(json.dumps(results, indent=2))
        return

    print(f"{len(results)} matched run(s) | Unweighted average per scenario")
    print(f"{'Metric':<25}{'Greedy':>12}{'Optimized':>12}")
    labels = ("Mean dwell (min)", "Handling moves", "Missed departures", "Energy (kWh)",
              "Shipped containers", "Unshipped containers")
    for label, metric in zip(labels, METRICS):
        baseline = mean(result["greedy"][metric] for result in results)
        optimized = mean(result["optimized"][metric] for result in results)
        print(f"{label:<25}{baseline:>12.1f}{optimized:>12.1f}")
    dwell_wins = sum(result["optimized"]["avg_dwell"] < result["greedy"]["avg_dwell"] for result in results)
    move_wins = sum(result["optimized"]["moves"] < result["greedy"]["moves"] for result in results)
    shipment_wins = sum(result["optimized"]["shipped"] > result["greedy"]["shipped"] for result in results)
    print(f"Strict wins | Dwell {dwell_wins}/{len(results)} | Moves {move_wins}/{len(results)} | Shipped {shipment_wins}/{len(results)}")


if __name__ == "__main__":
    main()
