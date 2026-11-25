import unittest

from switchyard.scenarios import Delay, Scenario, YardSettings, make_scenario
from switchyard.simulation import compare, run
from switchyard.yard import plan_route


class YardTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
