# Switchyard

Switchyard is a freight-terminal simulator for the “Hook the container” challenge in row 56 of the **Software only** catalogue. It compares a first-come-first-served dispatcher with an adaptive OR-Tools scheduler on the same SimPy terminal. The dashboard replays both shifts with the same disruptions, down to the minute.

## Run locally

Use Python 3.11–3.13 with OR-Tools wheels for your platform and Node.js 22 or newer. On Windows with PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npm run build
.\.venv\Scripts\python.exe -m uvicorn switchyard.api:app --host 127.0.0.1 --port 8000
```

Open [the dashboard](http://127.0.0.1:8000/). The initial view pauses partway through the **Late service** scenario. Use the playhead or **Reset** to replay from the beginning. **Inject train delay** applies at the selected minute and recalculates both policies. The **Benchmark** tab shows full-shift results for the chosen scenario and disruptions.

For frontend development, keep FastAPI running and use `npm run dev` in a second terminal. Vite forwards requests to FastAPI. The [API schema](http://127.0.0.1:8000/docs) documents the preset, replay and custom-scenario endpoints.

**Shift setup** generates a workload with 1–6 loading tracks, 1–60 train services, 1–120 inbound containers and 1–8 hook trucks. Use the timetable's train capacities or choose a common load limit. Changing only track count keeps the train windows and cargo arrivals comparable. **Run shift** starts a fresh replay. **Reset shift** keeps your configuration and clears manually injected delays.

Select a truck to trace its reserved route and see its job completion time. The **Track board** shows predicted berth occupancy through shift end. **Next rail event** advances playback to the next arrival, departure or delay. After injecting a delay, the impact strip compares full-shift results before and after that change for the selected scheduler.

## Benchmark

```powershell
.\.venv\Scripts\python.exe -m switchyard.benchmark
.\.venv\Scripts\python.exe -m switchyard.benchmark --suite
.\.venv\Scripts\python.exe -m switchyard.benchmark --suite --seed 101
.\.venv\Scripts\python.exe -m switchyard.benchmark --scenario input.json --json
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Each suite uses five seeds for each of three presets. Results are means per shift.

| Suite | Dwell min, greedy → optimized | Moves, greedy → optimized | Missed departures | Energy kWh | Shipped |
|---|---:|---:|---:|---:|---:|
| Seeds 42–46 | 129.6 → 121.7 | 56.5 → 44.9 | 28.9 → 28.2 | 268.8 → 264.2 | 28.2 → 31.3 |
| Seeds 101–105 | 126.1 → 119.8 | 57.1 → 44.4 | 28.5 → 28.5 | 272.2 → 261.6 | 28.2 → 31.0 |

The optimizer improved dwell on 27 of these 30 generated schedules and handling moves on all 30. Exact results depend on the train windows, arrival patterns and fleet. These are local results using the model below. The organizer simulator and hidden schedules remain unverified.

## Dispatch and operating rules

- **Greedy** dispatches by container arrival order. It loads a compatible berthed train when feasible and otherwise stages a gate container when a future service has space.
- **Optimized** uses CP-SAT to choose compatible truck–container–route assignments every minute. It weighs earlier service, the gap to the next service, queue age, priority, movement duration and energy. It stages cargo only when forecast congestion and the remaining loading window justify moving it closer to a track. Near-future proposals help score the current batch. Only current-minute jobs are committed.
- A truck carries one container. Undirected road sections, shared junctions, loading bays and the charging bay take one truck reservation at a time. Passing and off-lane waiting use modeled pullouts. Rail overpasses separate trains from truck roads. A dispatch reserves its intersections, bay and capacity through completion.
- Storage and train capacity are measured in container slots. Each track serves one train at a time. A delay before docking shifts arrival and departure. A delay after docking extends the loading window. Occupied tracks queue trains in revised arrival order. Containers can take any eligible service for their destination.
- **Dwell** is time from gate arrival through rail departure. Unshipped cargo contributes observed time through the shift end. Shipped-only dwell is reported separately. **Moves** count completed pickup-to-drop transfers. **Missed departures** count each eligible container once when it first misses a compatible service, provided it arrived with at least the theoretical minimum loading lead time. **Energy** counts traction and handling, in kWh. A truck must have enough energy to complete its job and reach the charging bay. Charging takes seven simulated minutes and replenishes the battery. Idling has zero modeled draw.

## Supply a schedule

Send a JSON scenario to `POST /api/custom` for a full replay, or pass the same file to the benchmark CLI. All timetable values are elapsed minutes from shift start. Disruptions are revealed to both policies at `at` and never forecast before then.

The optional `track_count` field defaults to 2. Track names run from `rail-a` through `rail-f` within the configured count. For generated workloads, `POST /api/replay` accepts a `settings` object with `track_count`, `train_count`, `container_count`, `trucks`, and optional `train_capacity`.

```json
{
  "name": "Hamburg test",
  "horizon": 120,
  "starting_hour": 6,
  "trucks": 3,
  "battery_kwh": 42,
  "storage_north": 6,
  "storage_south": 6,
  "trains": [
    {"id": "RX-104", "destination": "Hamburg", "track": "rail-a", "arrival": 25, "departure": 56, "capacity": 6}
  ],
  "containers": [
    {"id": "CX-001", "destination": "Hamburg", "arrival": 10, "priority": 2}
  ],
  "delays": [
    {"train_id": "RX-104", "at": 16, "minutes": 20}
  ]
}
```
