from dataclasses import dataclass
from functools import cache
from heapq import heappop, heappush

BASE_NODES = {
    "gate": (133, 215),
    "west": (281, 215),
    "junction": (455, 215),
    "east": (644, 215),
    "turn": (787, 215),
    "upper": (644, 124),
    "north": (281, 124),
    "south": (455, 315),
    "charge": (644, 315),
    "rail-a": (644, 92),
    "rail-b": (787, 158),
}

BASE_ROADS = (
    ("gate", "west", 1), ("west", "junction", 2), ("junction", "east", 2),
    ("east", "turn", 1), ("turn", "rail-b", 1), ("east", "upper", 1),
    ("upper", "rail-a", 1), ("north", "upper", 3),
    ("west", "north", 1), ("junction", "south", 1), ("east", "charge", 1),
    ("south", "charge", 2),
)
JUNCTIONS = {"west", "junction", "east", "turn", "upper"}
SERVICE = {"pickup": 1, "load": 2, "stage": 1, "charge": 7}
EMPTY_ENERGY = 4  # Tenths of a kWh per minute of driving.
LOADED_ENERGY = 7
LIFT_ENERGY = 2
Slot = tuple[str, int]
RoadPath = tuple[tuple[str, str, int], ...]

TRACKS = tuple(f"rail-{letter}" for letter in "abcdef")


@dataclass
class Layout:
    nodes: dict[str, tuple[int, int]]
    roads: tuple[tuple[str, str, int], ...]
    junctions: set[str]
    tracks: list[dict]


@cache
def layout(track_count: int) -> Layout:
    """Extend the northern access road with a shared junction at each new loading bay."""
    nodes = BASE_NODES.copy()
    if track_count == 1:
        del nodes["rail-b"]
    roads = [edge for edge in BASE_ROADS if edge[0] in nodes and edge[1] in nodes]
    tracks = [{"id": "rail-a", "y": 61}]
    junctions = JUNCTIONS.copy()
    if track_count >= 2:
        tracks.append({"id": "rail-b", "y": 151})
    previous = "extension"
    if track_count > 2:
        nodes[previous] = (891, 215)
        roads.append(("turn", previous, 1))
        junctions.add(previous)
    for index in range(2, track_count):
        track = TRACKS[index]
        aisle = f"access-{track[-1]}"
        y = 61 - (index - 1) * 78
        nodes[aisle] = (891, y + 23)
        nodes[track] = (770, y + 23)
        roads.extend([(previous, aisle, 3 if index == 2 else 1), (aisle, track, 1)])
        tracks.append({"id": track, "y": y})
        junctions.add(aisle)
        previous = aisle
    return Layout(nodes, tuple(roads), junctions, tracks)


@cache
def road_neighbors(track_count: int) -> dict[str, list[tuple[str, int]]]:
    yard = layout(track_count)
    edges = {node: [] for node in yard.nodes}
    for left, right, duration in yard.roads:
        edges[left].append((right, duration))
        edges[right].append((left, duration))
    return edges


@cache
def route(source: str, target: str, track_count: int = 2) -> RoadPath:
    edges = road_neighbors(track_count)
    queue = [(0, source, ())]
    seen = set()
    while queue:
        cost, node, path = heappop(queue)
        if node == target:
            return path
        if node in seen:
            continue
        seen.add(node)
        for neighbor, duration in edges[node]:
            if neighbor not in seen:
                heappush(queue, (cost + duration, neighbor, (*path, (node, neighbor, duration))))
    raise ValueError(f"No route from {source} to {target}.")


@cache
def travel_time(source: str, target: str, track_count: int = 2) -> int:
    return sum(duration for _, _, duration in route(source, target, track_count))


@cache
def short_routes(source: str, target: str, track_count: int) -> tuple[RoadPath, ...]:
    """List simple detours with at most two extra minutes of driving."""
    shortest = route(source, target, track_count)
    limit = travel_time(source, target, track_count) + 2
    neighbors = road_neighbors(track_count)
    routes = [shortest]

    def visit(node: str, cost: int, path: RoadPath, seen: set[str]) -> None:
        if node == target:
            if path != shortest:
                routes.append(path)
            return
        for other, duration in neighbors[node]:
            if other not in seen and cost + duration + travel_time(other, target, track_count) <= limit:
                visit(other, cost + duration, (*path, (node, other, duration)), seen | {other})

    visit(source, 0, (), {source})
    return tuple(sorted(routes, key=lambda path: sum(leg[2] for leg in path)))


@dataclass(frozen=True, slots=True)
class Segment:
    start: int
    end: int
    origin: str
    target: str
    kind: str
    energy: int
    slots: frozenset[Slot]


@dataclass(frozen=True, slots=True)
class Plan:
    truck_id: str
    container_id: str | None
    train_id: str | None
    target: str
    kind: str
    start: int
    end: int
    energy: int
    segments: tuple[Segment, ...]
    slots: frozenset[Slot]
    score: int = 0


def plan_route(occupied: set[Slot], start: int, limit: int, origin: str, target: str,
               truck_id: str, container_id: str | None, pickup: str | None, kind: str,
               train_id: str | None = None, track_count: int = 2, *,
               energy_budget: int | None = None) -> Plan | None:
    """Follow the shortest path, or consider detours within a supplied energy budget."""
    first_stop = target if pickup is None else pickup
    empty = route(origin, first_stop, track_count)
    loaded = () if pickup is None else route(pickup, target, track_count)
    best = _reserve_route(occupied, start, limit, truck_id, container_id, target, pickup, kind,
                          train_id, track_count, empty, loaded)
    if energy_budget is None:
        return best
    if best and best.energy > energy_budget:
        # The shortest trip also consumes the least energy.
        return None

    handling_time = SERVICE[kind] + (SERVICE["pickup"] if pickup is not None else 0)
    minimum_end = start + handling_time + sum(duration for _, _, duration in (*empty, *loaded))
    if not occupied or (best and best.end <= minimum_end):
        return best

    empty_options = short_routes(origin, first_stop, track_count)
    loaded_options = ((),) if pickup is None else short_routes(pickup, target, track_count)
    for empty_option in empty_options:
        for loaded_option in loaded_options:
            if (empty_option, loaded_option) == (empty, loaded):
                continue
            # Keep the shortest route on ties and consider only earlier finishes.
            deadline = min(limit, best.end - 1) if best else limit
            candidate = _reserve_route(occupied, start, deadline, truck_id, container_id, target, pickup,
                                       kind, train_id, track_count, empty_option, loaded_option)
            if candidate and candidate.energy <= energy_budget:
                best = candidate
                if best.end == minimum_end:
                    return best
    return best


def _reserve_route(occupied: set[Slot], start: int, limit: int, truck_id: str, container_id: str | None,
                   target: str, pickup: str | None, kind: str, train_id: str | None,
                   track_count: int, empty: RoadPath, loaded: RoadPath) -> Plan | None:
    junctions = layout(track_count).junctions
    steps = [(a, b, length, "drive", EMPTY_ENERGY * length) for a, b, length in empty]
    if pickup is not None:
        steps.append((pickup, pickup, SERVICE["pickup"], "pickup", LIFT_ENERGY))
        steps.extend((a, b, length, "haul", LOADED_ENERGY * length) for a, b, length in loaded)
    steps.append((target, target, SERVICE[kind], kind, 0 if kind == "charge" else LIFT_ENERGY))

    time = start
    segments = []
    reserved: set[Slot] = set()
    for a, b, length, action, energy in steps:
        resource = f"road:{'/'.join(sorted((a, b)))}" if a != b else f"bay:{a}"
        while time + length <= limit:
            slots = {(resource, minute) for minute in range(time, time + length)}
            if a != b and a in junctions:
                slots.add((f"cross:{a}", time))
            if a != b and b in junctions:
                slots.add((f"cross:{b}", time + length))
            if occupied.isdisjoint(slots):
                break
            time += 1
        else:
            return None
        segments.append(Segment(time, time + length, a, b, action, energy, frozenset(slots)))
        reserved.update(slots)
        time += length
    return Plan(truck_id, container_id, train_id, target, kind, start, time,
                sum(segment.energy for segment in segments), tuple(segments), frozenset(reserved))
