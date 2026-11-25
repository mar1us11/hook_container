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
def route(source: str, target: str, track_count: int = 2) -> tuple[tuple[str, str, int], ...]:
    yard = layout(track_count)
    edges = {node: [] for node in yard.nodes}
    for left, right, duration in yard.roads:
        edges[left].append((right, duration))
        edges[right].append((left, duration))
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
               train_id: str | None = None, track_count: int = 2) -> Plan | None:
    junctions = layout(track_count).junctions
    steps = []
    if pickup is not None:
        steps.extend((a, b, length, "drive", EMPTY_ENERGY * length)
                     for a, b, length in route(origin, pickup, track_count))
        steps.append((pickup, pickup, SERVICE["pickup"], "pickup", LIFT_ENERGY))
        steps.extend((a, b, length, "haul", LOADED_ENERGY * length)
                     for a, b, length in route(pickup, target, track_count))
    else:
        steps.extend((a, b, length, "drive", EMPTY_ENERGY * length)
                     for a, b, length in route(origin, target, track_count))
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
