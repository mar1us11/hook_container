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
}


class YardSettings(Input):
    track_count: int = Field(ge=1, le=6)
    train_count: int = Field(ge=1, le=60)
    container_count: int = Field(ge=1, le=120)
    trucks: int = Field(ge=1, le=8)
    train_capacity: int | None = Field(default=None, ge=1, le=24)


def make_scenario(preset: str = "late-service", seed: int = 42, settings: YardSettings | None = None) -> Scenario:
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
