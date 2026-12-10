from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from .scenarios import PRESETS, Delay, Input, Scenario, YardSettings, make_scenario
from .simulation import replay

Preset = Literal[
    "late-service",
    "morning-rush",
    "tight-capacity",
    "chisinau-baseline",
    "chisinau-intermodal",
]
app = FastAPI(title="Switchyard", version="0.1.0")


class RunRequest(Input):
    preset: Preset = "late-service"
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    disruptions: list[Delay] = Field(default_factory=list, max_length=40)
    settings: YardSettings | None = None


@lru_cache(maxsize=12)
def preset_replay(preset: str, seed: int):
    return JSONResponse(replay(make_scenario(preset, seed)))


@app.get("/api/presets")
def presets():
    return [{"id": id, "name": name} for id, name in PRESETS.items()]


@app.get("/api/replay")
def get_replay(preset: Preset = "late-service",
               seed: Annotated[int, Query(ge=0, le=2_147_483_647)] = 42):
    return preset_replay(preset, seed)


@app.post("/api/replay")
def get_disrupted_replay(request: RunRequest):
    scenario = make_scenario(request.preset, request.seed, request.settings)
    payload = scenario.model_dump()
    payload["delays"].extend(delay.model_dump() for delay in request.disruptions)
    try:
        scenario = Scenario.model_validate(payload)
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=422)
    return JSONResponse(replay(scenario))


@app.post("/api/custom")
def get_custom_replay(scenario: Scenario):
    return JSONResponse(replay(scenario))


dist = Path(__file__).resolve().parent.parent / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="dashboard")
