from collections import defaultdict
from dataclasses import replace
from typing import TYPE_CHECKING

from ortools.sat.python import cp_model

from .yard import Plan, SERVICE

if TYPE_CHECKING:
    from .simulation import Yard


def greedy(yard: "Yard") -> None:
    """Dispatch first-come, first-served, staging when no train can load now."""
    waiting = yard.waiting()
    for truck in yard.idle_trucks():
        for container in waiting:
            if container.state != "waiting":
                continue
            options = [yard.make_plan(truck, container, train.track, "load", yard.now, train)
                       for train in yard.loading_trains(container.destination)]
            plan = min((p for p in options if p), key=lambda p: p.end, default=None)
            if plan is None and container.location == "gate" and yard.has_service(container.destination):
                options = [yard.make_plan(truck, container, bank, "stage", yard.now) for bank in yard.storage]
                plan = min((p for p in options if p), key=lambda p: p.end, default=None)
            if plan:
                yard.dispatch(plan)
                break
        else:
            if truck.energy <= int(truck.capacity * 0.65):
                plan = yard.make_plan(truck, None, "charge", "charge", yard.now)
                if plan:
                    yard.dispatch(plan)


def optimize(yard: "Yard") -> None:
    trucks = yard.idle_trucks()
    waiting = yard.waiting()
    if not trucks:
        return

    forecasts = yard.forecast() if waiting else {}
    groups = defaultdict(list)
    for container in waiting:
        groups[(container.destination, container.location)].append(container)

    candidates: list[Plan] = []
    for (destination, location), group in groups.items():
        services = forecasts.get(destination, [])
        if not services:
            continue
        group.sort(key=lambda c: (-min(80, yard.now - c.arrival) - 7 * c.priority, c.arrival, c.id))
        loading = [train for train in yard.loading_trains(destination)
                   if train.departure <= yard.scenario.horizon]
        first_departure = services[0][2]
        # Prepare for the next train even while an earlier train is still being loaded.
        staging_service = next((entry for entry in services
                                if entry[0].docked is None and entry[1] >= yard.now + 3), services[0])
        stage_train, stage_arrival, stage_departure = staging_service
        rail_minutes = yard.travel_time(location, stage_train.track) + SERVICE["pickup"] + SERVICE["load"]
        loading_window = stage_departure - max(stage_arrival, yard.now)
        competing = any(other_destination != destination and other_arrival < stage_departure
                        and other_departure > stage_arrival
                        for other_destination, timetable in forecasts.items()
                        for _, other_arrival, other_departure in timetable)
        # Allow one extra gate transfer's worth of time for shared lane contention.
        gate_work = min(len(group), stage_train.free) * 7 + rail_minutes + 7 * (competing + 1)
        stage_helps = (
            location == "gate" and len(group) >= 2 and stage_train.docked is None
            and 3 <= stage_arrival - yard.now <= 45 and gate_work > loading_window
        )
        for container in group[:max(3, len(trucks))]:
            age = min(80, yard.now - container.arrival)
            for truck in trucks:
                for train in loading:
                    later = [departure for other, _, departure in services if departure > train.departure]
                    opportunity = min(75, (min(later) - train.departure) if later else 75)
                    for offset in (0, 2):
                        plan = yard.make_plan(truck, container, train.track, "load", yard.now + offset, train)
                        if plan:
                            slack = train.departure - plan.end
                            score = (train.capacity + 190 + 3 * opportunity + max(0, 22 - slack)
                                     + age + 10 * container.priority - 3 * (plan.end - yard.now)
                                     - plan.energy // 4 - 2 * offset - (train.departure - first_departure))
                            candidates.append(replace(plan, score=score))
                if stage_helps:
                    for bank in yard.storage:
                        saved = rail_minutes - yard.travel_time(bank, stage_train.track) - SERVICE["pickup"] - SERVICE["load"]
                        if saved < 0:
                            continue
                        plan = yard.make_plan(truck, container, bank, "stage", yard.now)
                        if plan and plan.end <= stage_arrival + 3:
                            score = 15 + 14 * saved + age // 3 - 2 * (plan.end - yard.now) - plan.energy // 5
                            candidates.append(replace(plan, score=score))

    for truck in trucks:
        if truck.energy < int(truck.capacity * 0.62):
            plan = yard.make_plan(truck, None, "charge", "charge", yard.now)
            if plan:
                score = 18 + (int(truck.capacity * 0.62) - truck.energy) // 2 - (plan.end - yard.now)
                candidates.append(replace(plan, score=score))

    candidates = [plan for plan in candidates if plan.score > 0]
    if candidates:
        for plan in select_batch(yard, candidates):
            if plan.start == yard.now:
                yard.dispatch(plan)


def select_batch(yard: "Yard", candidates: list[Plan]) -> list[Plan]:
    model = cp_model.CpModel()
    variables = [model.new_bool_var(f"plan_{index}") for index in range(len(candidates))]
    buckets = defaultdict(list)
    for index, plan in enumerate(candidates):
        buckets[("truck", plan.truck_id)].append(index)
        if plan.container_id:
            buckets[("container", plan.container_id)].append(index)
        if plan.train_id:
            buckets[("train", plan.train_id)].append(index)
        if plan.kind == "stage":
            buckets[("storage", plan.target)].append(index)
        for slot in sorted(plan.slots):
            buckets[("resource", slot)].append(index)

    limits = {}
    for key, members in buckets.items():
        kind, id = key
        capacity = 1
        if kind == "train":
            capacity = yard.trains[id].free
        if kind == "storage":
            capacity = yard.storage_free(id)
        if len(members) > capacity:
            model.add(sum(variables[index] for index in members) <= capacity)
            limits[key] = capacity
    # The tie break is smaller than one point of dispatch score across the whole batch.
    scale = len(candidates) * (len(yard.trucks) + 1)
    model.maximize(sum((plan.score * scale + len(candidates) - index) * variables[index]
                       for index, plan in enumerate(candidates)))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_deterministic_time = 0.035
    status = solver.solve(model)
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return [plan for index, plan in enumerate(candidates) if solver.value(variables[index])]
    if status != cp_model.UNKNOWN:
        raise RuntimeError(f"Dispatch model failed with status {solver.status_name(status)}.")

    memberships = defaultdict(list)
    for key in limits:
        for index in buckets[key]:
            memberships[index].append(key)
    chosen = []
    for index in sorted(range(len(candidates)), key=lambda index: -candidates[index].score):
        if candidates[index].start == yard.now and all(limits[key] for key in memberships[index]):
            chosen.append(candidates[index])
            for key in memberships[index]:
                limits[key] -= 1
    return chosen
