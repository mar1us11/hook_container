# Switchyard

Switchyard is a freight-terminal simulator for the “Hook the container” challenge in row 56 of the **Software only** catalogue. It compares a first-come-first-served dispatcher with a proactive OR-Tools scheduler on the same SimPy terminal. Each run sees the same disruptions at the same simulated minutes.

## Run locally

Use Python 3.11–3.13 with OR-Tools wheels for your platform and Node.js 22 or newer. On Windows with PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npm run build
.\.venv\Scripts\python.exe -m uvicorn switchyard.api:app --host 127.0.0.1 --port 8000
```

Open [the dashboard](http://127.0.0.1:8000/). The initial view pauses partway through the **Late service** scenario. Use the playhead or **Reset** to replay from the beginning. **Inject train delay** applies at the selected minute and recalculates the replays. Open **Benchmark** to compare Greedy and Optimized.

For frontend development, keep FastAPI running and use `npm run dev` in a second terminal. Vite forwards requests to FastAPI. The [API schema](http://127.0.0.1:8000/docs) documents the preset, replay and custom-scenario endpoints.

**Shift setup** generates a workload with 1–6 loading tracks, 1–60 train services, 1–120 inbound containers and 1–8 hook trucks. Use the timetable's train capacities or choose a common load limit. Changing only track count keeps the train windows and cargo arrivals comparable. **Run shift** starts a fresh replay. **Reset shift** keeps your configuration and clears manually injected delays.

From **Benchmark**, **Run shift** refreshes the comparison on the same tab. **Default benchmark** restores the built-in Late service settings and clears manually injected delays.

Select a truck to trace its reserved route and see its job completion time. The **Track board** shows predicted berth occupancy using the information available at the replay minute. **Next rail update** shows the next expected arrival or departure and stops playback at an intervening delay announcement. Delay markers appear after the delay is announced. After injecting a delay, the impact strip compares full-shift results before and after that change for the selected dispatcher.

## Benchmark

```powershell
.\.venv\Scripts\python.exe -m switchyard.benchmark
.\.venv\Scripts\python.exe -m switchyard.benchmark --suite
.\.venv\Scripts\python.exe -m switchyard.benchmark --suite --seed 101
.\.venv\Scripts\python.exe -m switchyard.benchmark --scenario input.json --json
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Each suite uses five seeds for each of three presets. The CLI and dashboard run the same Greedy and Optimized policies. The table reports means per shift.

| Suite | Dwell min, greedy → optimized | Moves, greedy → optimized | Missed departures | Energy kWh | Shipped |
|---|---:|---:|---:|---:|---:|
| Seeds 42–46 | 129.6 → 115.4 | 56.5 → 48.7 | 28.9 → 27.2 | 268.8 → 285.9 | 28.2 → 33.4 |
| Seeds 101–105 | 126.1 → 110.9 | 57.1 → 48.8 | 28.5 → 27.1 | 272.2 → 289.4 | 28.2 → 34.0 |

The optimizer reduced dwell and handling moves and shipped more containers on all 30 of these generated schedules. It used more energy on average across both suites. Exact results depend on the train windows, arrival patterns and fleet. These are local results using the model below. The organizer simulator and hidden schedules remain unverified.

## Dispatch and operating rules

- **Greedy** dispatches by container arrival order. It loads a compatible berthed train when feasible and otherwise stages a gate container when a future service has space.
- **Optimized** uses proactive CP-SAT to choose compatible truck and cargo assignments every minute. It weighs train departures, queue age, priority, travel time and energy. It can stage cargo for the next compatible train while an earlier train is loading if that could help it catch a tight loading window. It considers short detours that beat waiting on a reserved road while leaving enough energy to reach the charger. It targets trains expected to depart by shift end and commits only jobs starting in the current minute.
- A truck carries one container. Undirected road sections, shared junctions, loading bays and the charging bay take one truck reservation at a time. Passing and off-lane waiting use modeled pullouts. Rail overpasses separate trains from truck roads. A dispatch reserves its intersections, bay and capacity through completion.
- Storage and train capacity are measured in container slots. Each track serves one train at a time. A delay before docking shifts arrival and departure. A delay after docking extends the loading window. Occupied tracks queue trains in revised arrival order. Containers can take any eligible service for their destination.
- **Dwell** is time from gate arrival through rail departure. Unshipped cargo contributes observed time through the shift end. Shipped-only dwell is reported separately. **Moves** count completed pickup-to-drop transfers. **Missed departures** count each eligible container once when it first misses a compatible service, provided it arrived with at least the theoretical minimum loading lead time. **Energy** counts traction and handling, in kWh. A truck must have enough energy to complete its job and reach the charging bay. Low battery can trigger charging during idle time even when the gate is empty. Charging takes seven simulated minutes and replenishes the battery. Idling has zero modeled draw.

## Supply a schedule

Send a JSON scenario to `POST /api/custom` for a full replay, or pass the same file to the benchmark CLI. All timetable values are elapsed minutes from shift start. The train timetable is public. The simulation driver keeps the future arrival and disruption calendars outside the yard state passed to the dispatchers, then releases only the events due at the current minute. The replay API is for inspection and returns the completed run.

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
