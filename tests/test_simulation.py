import unittest

from switchyard.scenarios import ContainerSpec, Delay, Scenario, YardSettings, make_scenario
from switchyard.simulation import compare, replay, run
from switchyard.yard import plan_route


class YardTests(unittest.TestCase):
    def test_busy_six_track_shift_benefits_from_staging(self):
        settings = YardSettings(track_count=6, train_count=28, container_count=70, trucks=8)
        result = compare(make_scenario("late-service", settings=settings))
        greedy, optimized = (result[policy]["metrics"] for policy in ("greedy", "optimized"))
        self.assertLess(optimized["avg_dwell"], greedy["avg_dwell"])
        self.assertLess(optimized["moves"], greedy["moves"])
        self.assertGreaterEqual(optimized["shipped"], greedy["shipped"])

    def test_replay_reports_actual_dispatch_results(self):
        settings = YardSettings(track_count=6, train_count=28, container_count=70, trucks=8)
        scenario = make_scenario("late-service", seed=201, settings=settings)
        runs = replay(scenario)["runs"]
        self.assertEqual(set(runs), {"greedy", "optimized"})
        for policy in ("greedy", "optimized"):
            self.assertEqual(runs[policy], run(scenario, policy, record=True))

    def test_yard_settings_preserve_comparable_inputs(self):
        standard = YardSettings(track_count=2, train_count=10, container_count=36, trucks=4)
        self.assertEqual(make_scenario(settings=standard), make_scenario())
        busy = standard.model_copy(update={"track_count": 6, "train_count": 50, "container_count": 80})
        large = make_scenario(settings=busy)
        small = make_scenario(settings=busy.model_copy(update={"track_count": 1}))
        self.assertEqual(large.containers, small.containers)
        self.assertEqual(large.delays, small.delays)
        self.assertEqual([t.model_dump(exclude={"track"}) for t in large.trains],
                         [t.model_dump(exclude={"track"}) for t in small.trains])
        self.assertEqual(len(set(t.track for t in large.trains)), 6)
        self.assertEqual(len(large.trains), 50)
        self.assertEqual(len(large.containers), 80)

    def test_new_track_is_reachable_and_exclusive(self):
        scenario = Scenario.model_validate({
            "name": "Far track", "track_count": 6, "horizon": 140,
            "trains": [{"id": "T1", "destination": "North", "track": "rail-f", "arrival": 0,
                        "departure": 60, "capacity": 1},
                       {"id": "T2", "destination": "North", "track": "rail-f", "arrival": 1,
                        "departure": 61, "capacity": 1}],
            "containers": [{"id": "C1", "destination": "North", "arrival": 0}],
        })
        for policy, result in compare(scenario, record=True).items():
            with self.subTest(policy=policy):
                self.assertEqual(result["metrics"]["shipped"], 1)
                self.assertEqual(result["frames"][1]["trains"][1]["status"], "queued")
                self.assertTrue(any("rail-f" in truck["job"]["route"] for f in result["frames"]
                                    for truck in f["fleet"] if truck["job"]))
                self.assertTrue(all(sum(t["status"] == "loading" for t in f["trains"]) <= 1
                                    for f in result["frames"]))
        with self.assertRaises(ValueError):
            Scenario.model_validate({**scenario.model_dump(), "track_count": 2})

    def test_opposing_trucks_cannot_reserve_the_same_lane(self):
        outbound = plan_route(set(), 0, 20, "gate", "north", "HT-01", "C1", "north", "stage")
        inbound = plan_route(set(outbound.slots), 0, 20, "north", "south", "HT-02", "C2", "gate", "stage")
        self.assertTrue(outbound.slots.isdisjoint(inbound.slots))
        self.assertGreater(inbound.segments[0].start, 0)

    def test_short_detour_beats_waiting_when_the_truck_can_afford_it(self):
        occupied = {("road:north/upper", minute) for minute in range(12)}
        args = (occupied, 0, 25, "gate", "rail-a", "HT-01", "C1", "gate", "load")
        fixed = plan_route(*args)
        detour = plan_route(*args, energy_budget=100)
        self.assertLess(detour.end, fixed.end)
        self.assertGreater(detour.energy, fixed.energy)
        self.assertTrue(detour.slots.isdisjoint(occupied))
        self.assertEqual(plan_route(*args, energy_budget=fixed.energy), fixed)

    def test_overflow_services_keep_their_place_in_the_berth_queue(self):
        settings = YardSettings(track_count=1, train_count=50, container_count=8, trucks=2)
        scenario = make_scenario(settings=settings)
        for frame in run(scenario, "optimized", record=True)["frames"]:
            windows = sorted((t["arrival"], t["departure"]) for t in frame["trains"])
            self.assertGreater(windows[-1][0], scenario.horizon)
            self.assertTrue(all(left[1] <= right[0] for left, right in zip(windows, windows[1:])))

    def test_disruption_does_not_change_earlier_decisions(self):
        baseline = make_scenario()
        extra = Delay(train_id="RX-218", at=44, minutes=20)
        delayed = baseline.model_copy(update={"delays": [*baseline.delays, extra]})
        for policy in ("greedy", "optimized"):
            with self.subTest(policy=policy):
                original = run(baseline, policy, record=True)
                modified = run(delayed, policy, record=True)
                self.assertEqual(original["frames"][:44], modified["frames"][:44])
                before = next(train for train in original["frames"][44]["trains"] if train["id"] == extra.train_id)
                after = next(train for train in modified["frames"][44]["trains"] if train["id"] == extra.train_id)
                self.assertEqual(before["arrival"], after["arrival"])
                self.assertEqual(before["departure"] + 20, after["departure"])
                self.assertEqual(modified, run(delayed, policy, record=True))

    def test_hidden_arrival_cannot_change_earlier_dispatch_or_charging(self):
        baseline = Scenario.model_validate({
            "name": "Quiet yard", "horizon": 220, "trucks": 1, "track_count": 6,
            "battery_kwh": 20, "storage_north": 0, "storage_south": 0,
            "trains": [{"id": "T1", "destination": "Hamburg", "track": "rail-f", "arrival": 0,
                        "departure": 140, "capacity": 5},
                       {"id": "T2", "destination": "Hamburg", "track": "rail-f", "arrival": 170,
                        "departure": 210, "capacity": 1}],
            "containers": [{"id": "C1", "destination": "Hamburg", "arrival": 0}],
        })
        new_cargo = ContainerSpec(id="C2", destination="Hamburg", arrival=180)
        variant = baseline.model_copy(update={"containers": [*baseline.containers, new_cargo]})
        for policy in ("greedy", "optimized"):
            with self.subTest(policy=policy):
                original = run(baseline, policy, record=True)
                modified = run(variant, policy, record=True)
                before = [event for event in original["events"] if event["time"] < new_cargo.arrival]
                self.assertTrue(any(event["kind"] == "charge" for event in before))
                self.assertEqual(before, [event for event in modified["events"] if event["time"] < new_cargo.arrival])
                for old, new in zip(original["frames"][:new_cargo.arrival], modified["frames"][:new_cargo.arrival]):
                    # Only the retrospective pending count can know the full manifest.
                    expected = {**old, "metrics": {**old["metrics"], "pending": old["metrics"]["pending"] + 1}}
                    self.assertEqual(expected, new)
                self.assertEqual(original["frames"][new_cargo.arrival]["metrics"]["arrived"], 1)
                self.assertEqual(modified["frames"][new_cargo.arrival]["metrics"]["arrived"], 2)

    def test_tight_capacity_respects_berths_and_conserves_cargo(self):
        scenario = make_scenario("tight-capacity", seed=101)
        specs = {train.id: train for train in scenario.trains}
        for policy, result in compare(scenario, record=True).items():
            with self.subTest(policy=policy):
                for frame in result["frames"]:
                    for truck in frame["fleet"]:
                        self.assertLessEqual(0, truck["energy"])
                        self.assertLessEqual(truck["energy"], truck["capacity"])
                    self.assertLessEqual(frame["inventory"]["north"], scenario.storage_north)
                    self.assertLessEqual(frame["inventory"]["south"], scenario.storage_south)
                    active = [specs[train["id"]].track for train in frame["trains"] if train["status"] == "loading"]
                    self.assertEqual(len(active), len(set(active)))
                    for train in frame["trains"]:
                        self.assertLessEqual(train["loaded"] + train["reserved"], specs[train["id"]].capacity)
                    present = (sum(frame["inventory"].values())
                               + sum(bool(truck["carrying"]) for truck in frame["fleet"])
                               + sum(train["loaded"] for train in frame["trains"]))
                    self.assertEqual(frame["metrics"]["arrived"], present)
                self.assertEqual(result["metrics"]["shipped"] + result["metrics"]["unshipped"],
                                 len(scenario.containers))

    def test_unshipped_cargo_counts_toward_dwell(self):
        scenario = Scenario.model_validate({
            "name": "No compatible service",
            "horizon": 60,
            "trains": [{"id": "T1", "destination": "Berlin", "track": "rail-a", "arrival": 10,
                        "departure": 24, "capacity": 3}],
            "containers": [{"id": "C1", "destination": "Antwerp", "arrival": 9}],
        })
        for result in compare(scenario).values():
            self.assertEqual(result["metrics"]["avg_dwell"], 51)
            self.assertIsNone(result["metrics"]["shipped_avg_dwell"])
            self.assertEqual(result["metrics"]["moves"], 0)

    def test_optimized_does_not_load_a_train_departing_after_shift_end(self):
        scenario = Scenario.model_validate({
            "name": "Late departure", "horizon": 60,
            "trains": [{"id": "T1", "destination": "Hamburg", "track": "rail-a", "arrival": 0,
                        "departure": 90, "capacity": 3}],
            "containers": [{"id": "C1", "destination": "Hamburg", "arrival": 0}],
        })
        results = compare(scenario)
        self.assertEqual(results["greedy"]["metrics"]["moves"], 1)
        self.assertEqual(results["optimized"]["metrics"]["moves"], 0)

    def test_chisinau_presets_improve_under_optimized_dispatch(self):
        for preset in ("chisinau-baseline", "chisinau-intermodal"):
            with self.subTest(preset=preset):
                scenario = make_scenario(preset, seed=42)
                self.assertEqual(scenario.track_count, 4)
                self.assertEqual(scenario.battery_kwh, 120)
                results = compare(scenario)
                greedy, optimized = results["greedy"]["metrics"], results["optimized"]["metrics"]
                self.assertLess(optimized["avg_dwell"], greedy["avg_dwell"])
                self.assertLess(optimized["moves"], greedy["moves"])
                self.assertGreater(optimized["shipped"], greedy["shipped"])



if __name__ == "__main__":
    unittest.main()
