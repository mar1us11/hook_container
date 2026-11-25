from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

import simpy

from .scenarios import ContainerSpec, Delay, Scenario, TrainSpec
from .scheduler import greedy, optimize
from .yard import EMPTY_ENERGY, SERVICE, Plan, Slot, layout, plan_route, travel_time

Policy = Literal["greedy", "optimized"]


@dataclass(slots=True)
class Container:
    spec: ContainerSpec
    location: str = "gate"
    state: str = "waiting"
    departed: int | None = None
    missed: bool = False

    @property
    def id(self):
        return self.spec.id

    @property
    def arrival(self):
        return self.spec.arrival

    @property
    def priority(self):
        return self.spec.priority

    @property
    def destination(self):
        return self.spec.destination


@dataclass(slots=True)
class Train:
    spec: TrainSpec
    delay: int = 0
    docked: int | None = None
    departure: int = 0
    departed: bool = False
    reserved: int = 0
    loaded: list[str] = field(default_factory=list)

    @property
    def id(self):
        return self.spec.id

    @property
    def track(self):
        return self.spec.track

    @property
    def destination(self):
        return self.spec.destination

    @property
    def capacity(self):
        return self.spec.capacity

    @property
    def free(self):
        return self.capacity - self.reserved - len(self.loaded)

    @property
    def eta(self):
        return self.spec.arrival + self.delay

    @property
    def dwell(self):
        return self.spec.departure - self.spec.arrival


@dataclass(slots=True)
class Truck:
    id: str
    location: str
    capacity: int
    energy: int
    plan: Plan | None = None


class Yard:
    def __init__(self, *, horizon: int, track_count: int, trains: Sequence[TrainSpec], fleet_size: int,
                 battery_kwh: int, storage: dict[str, int], policy: Policy, record: bool):
        self.horizon = horizon
        self.track_count = track_count
        self.layout = layout(track_count)
        self.policy = policy
        self.record = record
        self.env = simpy.Environment()
        self.containers: dict[str, Container] = {}
        self.trains = {spec.id: Train(spec) for spec in sorted(trains,
                       key=lambda t: (t.arrival, t.departure, t.id))}
        locations = ("gate", "north", "charge", "south")
        self.trucks = {}
        for index in range(fleet_size):
            capacity = battery_kwh * 10
            truck = Truck(f"HT-{index + 1:02}", locations[index % len(locations)], capacity,
                          capacity * (100 - 6 * (index % 4)) // 100)
            self.trucks[truck.id] = truck
        self.storage = storage
        self.staging = {location: 0 for location in self.storage}
        self.inventory = {"gate": 0, "north": 0, "south": 0}
        self.berths: dict[str, Train] = {}
        self.occupied: set[Slot] = set()
        self.events: list[dict] = []
        self.frames: list[dict] = []
        self.energy = self.moves = self.direct = self.missed = self.shipped = 0
        self.shifts_ignored = 0

    @property
    def now(self) -> int:
        return self.env.now

    def log(self, kind: str, title: str, detail: str):
        if self.record:
            self.events.append({"time": self.now, "kind": kind, "title": title, "detail": detail})

    def storage_free(self, bank: str) -> int:
        return self.storage[bank] - self.inventory[bank] - self.staging[bank]

    def waiting(self):
        return [container for container in self.containers.values() if container.state == "waiting"]

    def idle_trucks(self):
        return [truck for truck in self.trucks.values() if truck.plan is None]

    def has_service(self, destination: str) -> bool:
        return any(train.destination == destination and not train.departed and train.free > 0
                   and train.eta < self.horizon for train in self.trains.values())

    def loading_trains(self, destination: str):
        return sorted((train for train in self.berths.values()
                       if train.free and train.destination == destination),
                      key=lambda train: (train.departure, train.id))

    def service_windows(self):
        """Predict track occupancy, including services that queue beyond shift end."""
        track_open = {track: train.departure for track, train in self.berths.items()}
        for train in sorted(self.trains.values(), key=lambda t: (t.eta, t.id)):
            if train.docked is None:
                arrival = max(train.eta, self.now, track_open.get(train.track, self.now))
                departure = arrival + train.dwell
                track_open[train.track] = departure
            else:
                arrival, departure = train.docked, train.departure
            yield train, arrival, departure

    def forecast(self):
        schedules = defaultdict(list)
        for train, arrival, departure in self.service_windows():
            if not train.departed and train.free and departure <= self.horizon:
                schedules[train.destination].append((train, arrival, departure))
        for services in schedules.values():
            services.sort(key=lambda entry: (entry[2], entry[0].id))
        return schedules

    def make_plan(self, truck: Truck, container: Container | None, target: str, kind: str,
                  start: int, train: Train | None = None) -> Plan | None:
        if kind == "stage" and self.storage_free(target) <= 0:
            return None
        limit = min(self.horizon, start + 22 + 2 * max(0, self.track_count - 2))
        if train:
            limit = min(limit, train.departure - 1)
        reserve = self.travel_time(target, "charge") * EMPTY_ENERGY
        plan = plan_route(self.occupied, start, limit, truck.location, target, truck.id,
                          container.id if container else None, container.location if container else None,
                          kind, train.id if train else None, self.track_count,
                          energy_budget=truck.energy - reserve if self.policy == "optimized" else None)
        if plan and truck.energy >= plan.energy + reserve:
            return plan
        return None

    def travel_time(self, source: str, target: str):
        return travel_time(source, target, self.track_count)

    def dispatch(self, plan: Plan):
        truck = self.trucks[plan.truck_id]
        assert truck.plan is None and self.occupied.isdisjoint(plan.slots)
        self.occupied.update(plan.slots)
        truck.plan = plan
        container = self.containers[plan.container_id] if plan.container_id else None
        if container:
            assert container.state == "waiting"
            container.state = "assigned"
        if plan.train_id:
            train = self.trains[plan.train_id]
            assert train.free > 0
            train.reserved += 1
        if plan.kind == "stage":
            assert self.storage_free(plan.target) > 0
            self.staging[plan.target] += 1
        self.env.process(self.perform(truck, container, plan))

    def perform(self, truck: Truck, container: Container | None, plan: Plan):
        direct = container is not None and container.location == "gate"
        for segment in plan.segments:
            if segment.start > self.now:
                yield self.env.timeout(segment.start - self.now)
            if segment.kind == "charge":
                self.log("charge", f"{truck.id} started charging", "Charging bay reserved")
            yield self.env.timeout(segment.end - self.now)
            truck.location = segment.target
            truck.energy -= segment.energy
            self.energy += segment.energy
            assert 0 <= truck.energy <= truck.capacity
            if segment.kind == "pickup":
                self.inventory[container.location] -= 1
                container.state = "in_transit"
                container.location = truck.id
            elif segment.kind == "stage":
                self.staging[plan.target] -= 1
                self.inventory[plan.target] += 1
                container.state = "waiting"
                container.location = plan.target
                self.moves += 1
                self.log("storage", f"{container.id} staged in Storage {plan.target.title()}",
                         f"{truck.id} · {container.destination}")
            elif segment.kind == "load":
                train = self.trains[plan.train_id]
                assert self.berths[train.track] is train and self.now < train.departure
                train.reserved -= 1
                train.loaded.append(container.id)
                container.state = "loaded"
                container.location = train.id
                self.moves += 1
                self.direct += int(direct)
                method = "Direct from gate" if direct else "From storage"
                self.log("move", f"{container.id} loaded onto {train.id}", f"{method} · {truck.id}")
            elif segment.kind == "charge":
                truck.energy = truck.capacity
        truck.plan = None

    def update_trains(self, announced_delays: Sequence[Delay]):
        for delay in announced_delays:
            train = self.trains[delay.train_id]
            if train.departed:
                self.shifts_ignored += 1
                self.log("delay", f"{train.id} had already departed", "Delay ignored")
                continue
            train.delay += delay.minutes
            if train.docked is not None:
                train.departure += delay.minutes
            self.log("delay", f"{train.id} delayed by {delay.minutes} min",
                     f"{train.destination} · {'Departure held' if train.docked is not None else 'Arrival and departure shifted'}")

        for track, train in list(self.berths.items()):
            if train.departure > self.now:
                continue
            assert not train.reserved
            train.departed = True
            del self.berths[track]
            self.shipped += len(train.loaded)
            for id in train.loaded:
                container = self.containers[id]
                container.state = "departed"
                container.departed = self.now
            minimum = self.travel_time("gate", track) + SERVICE["pickup"] + SERVICE["load"]
            newly_missed = 0
            for container in self.containers.values():
                if (container.destination == train.destination and not container.missed
                        and container.state in ("waiting", "assigned", "in_transit")
                        and max(container.arrival, train.docked) + minimum < self.now):
                    container.missed = True
                    newly_missed += 1
            self.missed += newly_missed
            self.log("departure", f"{train.id} departed for {train.destination}",
                     f"{len(train.loaded)} loaded · {newly_missed} newly missed")

        for train in sorted(self.trains.values(), key=lambda t: (t.eta, t.id)):
            if train.docked is None and train.eta <= self.now and train.track not in self.berths:
                train.docked = self.now
                train.departure = self.now + train.dwell
                self.berths[train.track] = train
                self.log("arrival", f"{train.id} arrived at Track {train.track[-1].upper()}",
                         f"{train.destination} · {train.capacity} slots available")

    def metrics(self):
        arrivals = self.containers.values()
        dwell = sum(minute - c.arrival for c in arrivals
                    for minute in [c.departed if c.departed is not None else self.now])
        served_dwell = sum(c.departed - c.arrival for c in arrivals if c.departed is not None)
        return {
            "avg_dwell": round(dwell / len(arrivals), 1) if arrivals else 0,
            "shipped_avg_dwell": round(served_dwell / self.shipped, 1) if self.shipped else None,
            "moves": self.moves, "missed": self.missed, "energy": self.energy / 10,
            "direct": self.direct, "shipped": self.shipped, "arrived": len(arrivals),
        }

    def snapshot(self):
        forecasts = {train.id: (arrival, departure) for train, arrival, departure in self.service_windows()}
        trains = []
        for train in self.trains.values():
            arrival, departure = forecasts[train.id]
            status = "departed" if train.departed else "loading" if train.docked is not None else (
                "queued" if train.eta <= self.now else "delayed" if train.delay else "scheduled")
            trains.append({"id": train.id, "arrival": arrival, "departure": departure, "status": status,
                           "delay": max(0, arrival - train.spec.arrival, departure - train.spec.departure),
                           "loaded": len(train.loaded), "reserved": train.reserved})
        fleet = []
        for truck in self.trucks.values():
            plan = truck.plan
            segment = next((s for s in plan.segments if s.start <= self.now < s.end), None) if plan else None
            x, y = self.layout.nodes[truck.location]
            vx = vy = 0.0
            if segment and segment.origin != segment.target:
                target_x, target_y = self.layout.nodes[segment.target]
                duration = segment.end - segment.start
                vx, vy = (target_x - x) / duration, (target_y - y) / duration
                x += vx * (self.now - segment.start)
                y += vy * (self.now - segment.start)
            carried = self.containers[plan.container_id] if plan and plan.container_id else None
            fleet.append({"id": truck.id, "x": x, "y": y, "vx": vx, "vy": vy, "location": truck.location,
                          "energy": truck.energy / 10, "capacity": truck.capacity / 10,
                          "status": segment.kind if segment else ("waiting" if plan else "idle"),
                          "target": plan.target if plan else None,
                          "job": ({"container": plan.container_id, "train": plan.train_id,
                                   "action": plan.kind, "finish": plan.end,
                                   "route": [s.target for s in plan.segments
                                             if s.end > self.now and s.origin != s.target]}
                                  if plan else None),
                          "carrying": carried.id if carried and carried.state == "in_transit" else None})
        self.frames.append({"time": self.now, "fleet": fleet, "trains": trains,
                            "inventory": self.inventory.copy(), "metrics": self.metrics()})

    def reveal(self, arrivals: Sequence[ContainerSpec], delays: Sequence[Delay]):
        self.occupied = {slot for slot in self.occupied if slot[1] >= self.now}
        for spec in arrivals:
            self.containers[spec.id] = Container(spec)
            self.inventory["gate"] += 1
            self.log("gate", f"{spec.id} entered the yard", spec.destination)
        self.update_trains(delays)


def run(scenario: Scenario, policy: Policy, *, record: bool = False):
    yard = Yard(horizon=scenario.horizon, track_count=scenario.track_count, trains=scenario.trains,
                fleet_size=scenario.trucks, battery_kwh=scenario.battery_kwh,
                storage={"north": scenario.storage_north, "south": scenario.storage_south},
                policy=policy, record=record)
    arrivals: dict[int, list[ContainerSpec]] = defaultdict(list)
    disruptions: dict[int, list[Delay]] = defaultdict(list)
    for spec in sorted(scenario.containers, key=lambda c: (c.arrival, c.id)):
        arrivals[spec.arrival].append(spec)
    for delay in scenario.delays:
        disruptions[delay.at].append(delay)
    dispatch = greedy if policy == "greedy" else optimize

    def shift():
        for minute in range(yard.horizon + 1):
            if minute:
                yield yard.env.timeout(1)
                # Completions scheduled for this minute settle before berth and dispatch decisions.
                yield yard.env.timeout(0)
            yard.reveal(arrivals.pop(minute, ()), disruptions.pop(minute, ()))
            if minute < yard.horizon:
                dispatch(yard)
            if record:
                yard.snapshot()

    yard.env.run(until=yard.env.process(shift()))
    total = len(scenario.containers)
    # Only completed replay reports expose the unreleased workload size.
    for frame in yard.frames:
        frame["metrics"]["pending"] = total - frame["metrics"]["arrived"]
    metrics = yard.metrics()
    metrics["pending"] = total - metrics["arrived"]
    metrics["unshipped"] = total - yard.shipped
    metrics["ignored_delays"] = yard.shifts_ignored
    return {"metrics": metrics, "frames": yard.frames, "events": yard.events}


def compare(scenario: Scenario, *, record: bool = False):
    return {policy: run(scenario, policy, record=record) for policy in ("greedy", "optimized")}


def replay(scenario: Scenario):
    graph = layout(scenario.track_count)
    return {"scenario": scenario.model_dump(), "yard": {"nodes": graph.nodes, "roads": graph.roads,
                                                        "tracks": graph.tracks},
            "runs": compare(scenario, record=True)}
