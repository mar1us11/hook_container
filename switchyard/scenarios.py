from random import Random

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .yard import TRACKS


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TrainSpec(Input):
    id: str = Field(min_length=1, max_length=32)
    destination: str = Field(min_length=1, max_length=32)
    track: str = Field(pattern=r"^rail-[a-f]$")
    arrival: int = Field(ge=0)
    departure: int = Field(gt=0)
    capacity: int = Field(ge=1, le=100)

    @model_validator(mode="after")
    def check_window(self):
        if self.departure <= self.arrival:
            raise ValueError("Train departure must follow arrival.")
        return self


class ContainerSpec(Input):
    id: str = Field(min_length=1, max_length=32)
    arrival: int = Field(ge=0)
    destination: str = Field(min_length=1, max_length=32)
    priority: int = Field(default=1, ge=1, le=3)


class Delay(Input):
    train_id: str = Field(min_length=1, max_length=32)
    at: int = Field(ge=0)
    minutes: int = Field(ge=1, le=180)


class Scenario(Input):
    name: str = Field(min_length=1, max_length=80)
    horizon: int = Field(ge=30, le=1440)
    starting_hour: int = Field(default=6, ge=0, le=23)
    trucks: int = Field(default=4, ge=1, le=12)
    track_count: int = Field(default=2, ge=1, le=6)
    battery_kwh: int = Field(default=42, ge=20, le=120)
    storage_north: int = Field(default=8, ge=0, le=40)
    storage_south: int = Field(default=8, ge=0, le=40)
    trains: list[TrainSpec] = Field(min_length=1, max_length=60)
    containers: list[ContainerSpec] = Field(min_length=1, max_length=400)
    delays: list[Delay] = Field(default_factory=list, max_length=60)

    @model_validator(mode="after")
    def check_manifest(self):
        train_ids = {train.id for train in self.trains}
        if any(train.track not in TRACKS[:self.track_count] for train in self.trains):
            raise ValueError("A train references a track outside this yard.")
        if len(train_ids) != len(self.trains) or len({c.id for c in self.containers}) != len(self.containers):
            raise ValueError("Train and container IDs must be unique within their lists.")
        if any(c.arrival >= self.horizon for c in self.containers):
            raise ValueError("All gate arrivals must occur before the end of the shift.")
        if any(d.train_id not in train_ids or d.at >= self.horizon for d in self.delays):
            raise ValueError("Delays must reference a train and occur within the shift.")
        return self


PRESETS = {
    "late-service": "Late service",
    "morning-rush": "Morning rush",
    "tight-capacity": "Tight capacity",
    "chisinau-baseline": "Chișinău + Visterniceni (CFM)",
    "chisinau-intermodal": "Chișinău + Visterniceni (Stress)",
}


class YardSettings(Input):
    track_count: int = Field(ge=1, le=6)
    train_count: int = Field(ge=1, le=60)
    container_count: int = Field(ge=1, le=160)
    trucks: int = Field(ge=1, le=8)
    train_capacity: int | None = Field(default=None, ge=1, le=24)


def _make_chisinau_scenario(preset: str, seed: int, settings: YardSettings | None) -> Scenario:
    rng = Random(seed)
    stress = preset == "chisinau-intermodal"
    horizon = 600 if stress else 480
    default_tracks = 4
    track_count = settings.track_count if settings else default_tracks
    tracks = TRACKS[:track_count]

    if not stress:
        raw_trains = [
            ("CFM-3901", "Giurgiulesti", "rail-a", 35, 95, 8),
            ("CFM-3912", "Ungheni", "rail-d", 50, 110, 8),
            ("CFM-3903", "Basarabeasca", "rail-b", 115, 175, 10),
            ("CFM-3914", "Balti", "rail-d", 155, 220, 9),
            ("CFM-3905", "Giurgiulesti", "rail-a", 210, 275, 12),
            ("CFM-3906", "Ungheni", "rail-c", 250, 310, 10),
            ("CFM-3907", "Basarabeasca", "rail-b", 320, 380, 10),
            ("CFM-3908", "Giurgiulesti", "rail-a", 375, 445, 11),
        ]
        corridor_weights = [("Giurgiulesti", 25), ("Ungheni", 18), ("Basarabeasca", 13), ("Balti", 8)]
        default_containers = 64
        default_trucks = 3
        storage = 18
        base_delays = [
            ("CFM-3901", 20, 35),
            ("CFM-3912", 60, 25),
            ("CFM-3905", 175, 45),
            ("CFM-3906", 225, 40),
        ]
    else:
        raw_trains = [
            ("CFM-4101", "Giurgiulesti", "rail-a", 28, 74, 10),
            ("CFM-4102", "Ungheni", "rail-d", 36, 82, 9),
            ("CFM-4103", "Basarabeasca", "rail-b", 62, 108, 10),
            ("CFM-4104", "Balti", "rail-c", 88, 134, 9),
            ("CFM-4105", "Giurgiulesti", "rail-a", 118, 166, 12),
            ("CFM-4106", "Ungheni", "rail-d", 132, 180, 10),
            ("CFM-4107", "Basarabeasca", "rail-b", 168, 216, 11),
            ("CFM-4108", "Giurgiulesti", "rail-c", 198, 248, 12),
            ("CFM-4109", "Ungheni", "rail-a", 232, 280, 11),
            ("CFM-4110", "Balti", "rail-d", 256, 304, 10),
            ("CFM-4111", "Giurgiulesti", "rail-b", 290, 342, 12),
            ("CFM-4112", "Basarabeasca", "rail-c", 322, 370, 11),
            ("CFM-4113", "Ungheni", "rail-d", 358, 408, 11),
            ("CFM-4114", "Giurgiulesti", "rail-a", 392, 444, 13),
            ("CFM-4115", "Basarabeasca", "rail-b", 435, 486, 12),
            ("CFM-4116", "Ungheni", "rail-c", 478, 534, 13),
        ]
        corridor_weights = [("Giurgiulesti", 52), ("Ungheni", 42), ("Basarabeasca", 32), ("Balti", 19)]
        default_containers = 145
        default_trucks = 4
        storage = 28
        base_delays = [
            ("CFM-4101", 14, 32),
            ("CFM-4102", 45, 28),
            ("CFM-4105", 98, 48),
            ("CFM-4108", 175, 55),
            ("CFM-4110", 240, 36),
            ("CFM-4114", 360, 60),
        ]

    trains = [
        TrainSpec(
            id=tid,
            destination=dest,
            track=trk if trk in tracks else tracks[idx % track_count],
            arrival=arr,
            departure=dep,
            capacity=cap,
        )
        for idx, (tid, dest, trk, arr, dep, cap) in enumerate(raw_trains)
    ]
    if settings:
        generated = []
        span = horizon - 115
        for index in range(settings.train_count):
            source = trains[index % len(trains)]
            dwell = source.departure - source.arrival
            arrival = source.arrival if settings.train_count == len(trains) else (
                28 + round(span * index / max(1, settings.train_count - 1))
            )
            generated.append(TrainSpec(
                id=source.id if index < len(trains) else f"CFM-G{index + 1:02d}",
                destination=source.destination,
                track=source.track if (settings.train_count == len(trains) and source.track in tracks)
                else tracks[index % track_count],
                arrival=arrival,
                departure=min(horizon - 5, arrival + dwell),
                capacity=settings.train_capacity or source.capacity,
            ))
        trains = generated

    total_containers = settings.container_count if settings else default_containers
    base_pool = [dest for dest, count in corridor_weights for _ in range(count)]
    corridor_pool = [base_pool[i % len(base_pool)] for i in range(total_containers)]
    rng.shuffle(corridor_pool)

    manifests = []
    w1 = round(total_containers * 0.38)
    w2 = round(total_containers * 0.72)
    t1_end = 95 if stress else 70
    t2_end = 265 if stress else 205
    t3_end = 445 if stress else 350
    for i, dest in enumerate(corridor_pool):
        if i < w1:
            arr = rng.randint(0, t1_end)
        elif i < w2:
            arr = rng.randint(t1_end + 5, t2_end)
        else:
            arr = rng.randint(t2_end + 5, t3_end)
        prio = 3 if i % (6 if stress else 7) == 0 else (2 if i % 3 == 0 else 1)
        manifests.append((dest, arr, prio))

    manifests.sort(key=lambda c: c[1])
    prefix = "MDX" if stress else "MD"
    containers = [
        ContainerSpec(id=f"{prefix}-{idx:03d}", arrival=arr, destination=dest, priority=prio)
        for idx, (dest, arr, prio) in enumerate(manifests, start=1)
    ]

    valid_ids = {t.id for t in trains}
    delays = [Delay(train_id=tid, at=at, minutes=mins) for tid, at, mins in base_delays if tid in valid_ids]

    return Scenario(
        name=PRESETS[preset],
        horizon=horizon,
        starting_hour=7,
        trucks=settings.trucks if settings else default_trucks,
        track_count=track_count,
        battery_kwh=120,
        storage_north=storage,
        storage_south=storage,
        trains=trains,
        containers=containers,
        delays=delays,
    )


def make_scenario(preset: str = "late-service", seed: int = 42, settings: YardSettings | None = None) -> Scenario:
    if preset in ("chisinau-baseline", "chisinau-intermodal"):
        return _make_chisinau_scenario(preset, seed, settings)
    rng = Random(seed)
    rush = preset == "morning-rush"
    tight = preset == "tight-capacity"
    timetable = [
        ("RX-104", "Hamburg", "rail-a", 23, 48, 6),
        ("RX-218", "Rotterdam", "rail-b", 33, 62, 7),
        ("RX-307", "Hamburg", "rail-a", 52, 81, 7),
        ("RX-412", "Antwerp", "rail-b", 68, 99, 8),
        ("RX-523", "Rotterdam", "rail-a", 92, 125, 9),
        ("RX-606", "Hamburg", "rail-b", 114, 147, 9),
        ("RX-711", "Antwerp", "rail-a", 135, 174, 9),
        ("RX-829", "Rotterdam", "rail-b", 161, 200, 9),
        ("RX-902", "Hamburg", "rail-a", 180, 220, 10),
        ("RX-944", "Antwerp", "rail-b", 204, 232, 10),
    ]
    trains = [
        TrainSpec(id=id, destination=destination, track=track, arrival=arrival,
                  departure=departure, capacity=capacity - int(tight) * 2)
        for id, destination, track, arrival, departure, capacity in timetable
    ]
    if settings:
        generated = []
        for index in range(settings.train_count):
            source = trains[index % len(trains)]
            arrival = source.arrival if settings.train_count == len(trains) else (
                23 + round(181 * index / max(1, settings.train_count - 1)))
            generated.append(TrainSpec(
                id=source.id if index < len(trains) else f"RX-G{index + 1:02}",
                arrival=arrival, departure=arrival + source.departure - source.arrival,
                capacity=settings.train_capacity or source.capacity, destination=source.destination,
                track=TRACKS[index % settings.track_count],
            ))
        trains = generated
    destinations = list(dict.fromkeys(train.destination for train in trains))
    manifests = [
        (destination, arrival, 3 if index % 9 == 0 else 2 if index % 5 == 0 else 1)
        for index in range(settings.container_count if settings else (44 if rush else 36))
        for destination, arrival in [(
            destinations[index % len(destinations)],
            rng.randint(0, 12 if rush else 23) if index < (22 if rush else 15) else rng.randint(25, 111),
        )]
    ]
    containers = [
        ContainerSpec(id=f"CX-{index:03}", arrival=arrival, destination=destination, priority=priority)
        for index, (destination, arrival, priority) in enumerate(sorted(manifests, key=lambda c: c[1]), start=1)
    ]
    delays = [] if rush else [Delay(train_id="RX-104", at=13, minutes=26)]
    if tight and len(trains) >= 4:
        delays.append(Delay(train_id=trains[3].id, at=trains[3].arrival + 2, minutes=24))
    return Scenario(name=PRESETS[preset], horizon=238, trucks=settings.trucks if settings else (3 if tight else 4),
                    track_count=settings.track_count if settings else 2,
                    battery_kwh=33 if tight else 42, storage_north=4 if tight else 8,
                    storage_south=5 if tight else 8, trains=trains, containers=containers, delays=delays)
