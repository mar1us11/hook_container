import { memo, useEffect, useRef, useState, type PointerEvent } from 'react';
import { ArrowDownRight, ArrowRight, ArrowUpRight, ChevronDown, Container,
  DoorOpen, Info, TrainFront, TriangleAlert, Truck, Zap } from 'lucide-react';
import { clock, locations, truckStatus, type Frame, type Metrics, type Replay, type Run,
  type TrainSpec, type TrainState, type YardEvent } from './model';

const numbers = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });
const eventIcons = { move: Container, gate: DoorOpen, departure: TrainFront, arrival: TrainFront,
  delay: TriangleAlert, charge: Zap, storage: Container };
const statusName = { scheduled: 'Scheduled', delayed: 'Delayed', queued: 'Track queue', loading: 'At track', departed: 'Departed' };

export const MetricStrip = memo(function MetricStrip({ frame, total, frames }: { frame: Frame; total: number; frames: Frame[] }) {
  const items = [
    { label: 'Containers shipped', key: 'shipped', unit: `/ ${total}`, hint: 'Containers that have left the yard on a train.' },
    { label: 'Average dwell', key: 'avg_dwell', unit: 'min', hint: 'Mean time since gate arrival, measured through departure or the current minute.' },
    { label: 'Handling moves', key: 'moves', unit: '', hint: 'Completed transfers. Going through storage takes two transfers.' },
    { label: 'Missed departures', key: 'missed', unit: '', hint: 'Eligible containers left behind by a compatible service, counted once.' },
    { label: 'Energy used', key: 'energy', unit: 'kWh', hint: 'Energy spent driving and lifting cargo.' },
  ] as const;
  return <dl className="metric-strip panel" aria-label="Current shift metrics">
    {items.map(({ label, key, unit, hint }) => {
      const samples = Array.from({length: 25}, (_, i) => frames[Math.round(frame.time * i / 24)].metrics[key]);
      const high = Math.max(1, ...samples);
      const points = samples.map((value, i) => `${i * 2.5},${23 - value / high * 19}`).join(' ');
      return <div className="metric" key={key} title={hint}>
        <dt>{label}</dt><dd>{numbers.format(frame.metrics[key])} {unit && <small>{unit}</small>}</dd>
        <svg className="metric-history" viewBox="0 0 60 26" aria-label={label + ' since shift start'}>
          <polygon points={`0,26 ${points} 60,26`} fill="#e8f1e4"/>
          <polyline points={points} fill="none" stroke="#649778" strokeWidth="1.7"/>
        </svg></div>;
    })}
  </dl>;
});

function TrainDetail({ state, spec, start, onDelay, delayEnabled }: {
  state: TrainState; spec: TrainSpec; start: number; onDelay: (id: string) => void; delayEnabled: boolean;
}) {
  const planned = `${clock(spec.arrival, start)} – ${clock(spec.departure, start)}`;
  const current = `${clock(state.arrival, start)} – ${clock(state.departure, start)}`;
  const status = state.status === 'scheduled' && state.delay > 0 ? 'delayed' : state.status;
  return <div className="train-detail" aria-label={`${state.id} details`}>
    <div className="train-detail-title">
      <div><TrainFront size={16}/><strong>{state.id}</strong><span>Track {spec.track.slice(-1).toUpperCase()}</span></div>
      <span className={`service-status ${status}`}><i/>{statusName[status]}</span>
    </div>
    <dl className="train-detail-times">
      <div><dt>Scheduled</dt><dd>{planned}</dd></div>
      <div><dt>{state.status === 'departed' ? 'Actual' : 'Current window'}</dt><dd className={state.delay ? 'late-text' : ''}>{current}</dd></div>
    </dl>
    <div className="train-detail-bottom">
      <span>{state.loaded} loaded{state.reserved > 0 && ` · ${state.reserved} reserved`}</span>
      {state.status !== 'departed' && <button className="text-button" onClick={() => onDelay(state.id)} disabled={!delayEnabled}
        aria-label={`Delay ${state.id}`}>Add delay <ArrowRight size={14}/></button>}
    </div>
  </div>;
}

export function Schedule({ frame, replay, selected, onSelect, onDelay, delayEnabled, showAll, setShowAll }: {
  frame: Frame; replay: Replay; selected: string | null; onSelect: (id: string) => void;
  onDelay: (id: string) => void; delayEnabled: boolean;
  showAll: boolean; setShowAll: (value: boolean) => void;
}) {
  const manifest = new Map(replay.scenario.trains.map(spec => [spec.id, spec]));
  const all = frame.trains.map(state => ({ state, spec: manifest.get(state.id)! }))
    .sort((a, b) => Number(a.state.status === 'departed') - Number(b.state.status === 'departed')
      || a.state.arrival - b.state.arrival || a.state.id.localeCompare(b.state.id));
  const upcoming = all.filter(({ state }) => state.status !== 'departed');
  const visible = showAll ? all : upcoming;
  const active = visible.find(({ state }) => state.id === selected) ?? visible[0];
  const listRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const list = listRef.current;
    const row = list?.querySelector('tr.selected');
    if (!list || !row) return;
    const bounds = list.getBoundingClientRect();
    const rect = row.getBoundingClientRect();
    const heading = list.querySelector('thead')?.clientHeight ?? 0;
    if (rect.top < bounds.top + heading) list.scrollTop += rect.top - bounds.top - heading;
    else if (rect.bottom > bounds.bottom) list.scrollTop += rect.bottom - bounds.bottom;
  }, [active?.state.id, showAll]);
  const start = replay.scenario.starting_hour;
  return <section className="panel schedule" aria-labelledby="timetable-title">
    <div className="panel-head">
      <div><h2 id="timetable-title">Train timetable</h2><span className="panel-meta">{upcoming.length} {upcoming.length === 1 ? 'service' : 'services'} remaining</span></div>
      <div className="segmented timetable-filter" role="group" aria-label="Timetable filter">
        <button aria-pressed={!showAll} onClick={() => setShowAll(false)}>Upcoming</button>
        <button aria-pressed={showAll} onClick={() => setShowAll(true)}>All</button>
      </div>
    </div>
    <div className="schedule-list" ref={listRef}>
      {visible.length > 0 ? <table className="timetable">
        <thead><tr><th scope="col">Service</th><th scope="col">Arrives</th><th scope="col">Departs</th><th scope="col">Load</th></tr></thead>
        <tbody>{visible.map(({ state, spec }) => {
          const late = state.delay > 0;
          const selectedNow = active?.state.id === state.id;
          return <tr key={state.id} className={selectedNow ? 'selected' : undefined} onClick={() => onSelect(state.id)}>
            <th scope="row"><button className="service-button" aria-pressed={selectedNow}
              aria-label={`${state.id}, ${spec.destination}`}>
              <span className="service-name">{state.id}{late && <small className="late-label">+{state.delay}m</small>}</span>
              <span className="service-destination">{spec.destination} <i>·</i> Track {spec.track.slice(-1).toUpperCase()}</span>
            </button></th>
            <td className={state.arrival > spec.arrival ? 'late-text' : undefined}>{clock(state.arrival, start)}</td>
            <td className={state.departure > spec.departure ? 'late-text' : undefined}>{clock(state.departure, start)}</td>
            <td className="load-cell"><span>{state.loaded}<small>/{spec.capacity}</small></span>
              <progress value={state.loaded} max={spec.capacity} aria-label={`${state.id} loaded containers`}/></td>
          </tr>;
        })}</tbody>
      </table> : <p className="empty">All services have departed.</p>}
    </div>
    {active && <TrainDetail state={active.state} spec={active.spec} start={start} onDelay={onDelay} delayEnabled={delayEnabled}/>}
  </section>;
}

export function Fleet({ frame, selected, onSelect }: { frame: Frame; selected: string | null; onSelect: (id: string) => void }) {
  const active = frame.fleet.filter(t => t.status !== 'idle').length;
  return <section className="panel fleet" aria-labelledby="fleet-title">
    <div className="panel-head"><h2 id="fleet-title">Hook truck fleet</h2><span className="panel-meta">{active} of {frame.fleet.length} active</span></div>
    <div className="fleet-list">
      <table className="fleet-table"><thead><tr><th scope="col">Truck</th><th scope="col">Status</th><th scope="col">Position / target</th>
        <th scope="col">Cargo</th><th scope="col">Energy left</th></tr></thead>
        <tbody>{frame.fleet.map(truck => {
          const percent = Math.round(truck.energy / truck.capacity * 100);
          const from = locations[truck.location];
          const target = truck.target && truck.target !== truck.location ? locations[truck.target] : null;
          return <tr className={selected === truck.id ? 'selected' : undefined} key={truck.id}>
            <th scope="row"><button className="fleet-select" aria-pressed={selected === truck.id} onClick={() => onSelect(truck.id)}
              aria-label={`Select ${truck.id}`}><Truck size={16}/>{truck.id}</button></th>
            <td><span className={`truck-state ${truck.status}`}><i/>{truckStatus[truck.status]}</span></td>
            <td>{target ? <span className="fleet-target"><ArrowRight size={13}/>{target}</span> : from}</td>
            <td className="cargo-cell">{truck.carrying ?? '—'}</td>
            <td><div className={`battery ${percent < 25 ? 'low' : ''}`}>
              <progress value={truck.energy} max={truck.capacity} aria-label={`${truck.id} energy remaining`}/><span>{numbers.format(truck.energy)} kWh</span>
            </div></td>
          </tr>;
        })}</tbody>
      </table>
    </div>
  </section>;
}

export function ActivityFeed({ events, minute, start }: { events: YardEvent[]; minute: number; start: number }) {
  const [filter, setFilter] = useState('all');
  const visible = events.filter(event => event.time <= minute &&
    (filter === 'all' || (filter === 'move' ? ['storage', 'move'].includes(event.kind) : event.kind === filter))).slice(-30).reverse();
  return <section className="panel activity" aria-labelledby="activity-title">
    <div className="panel-head"><h2 id="activity-title">Activity log</h2>
      <div className="select-wrap activity-filter">
        <select aria-label="Activity filter" value={filter} onChange={event => setFilter(event.target.value)}>
          <option value="all">All events</option><option value="delay">Delays</option>
          <option value="move">Cargo moves</option><option value="departure">Departures</option>
        </select><ChevronDown size={14}/>
      </div>
    </div>
    <div className="activity-list">
      {visible.length === 0 && <p className="empty">No matching events at this point in the shift.</p>}
      {visible.map((event, index) => {
        const Icon = eventIcons[event.kind];
        return <article className="event-row" key={`${event.time}-${event.title}-${index}`}>
          <time>{clock(event.time, start)}</time>
          <span className={`event-icon ${event.kind}`}><Icon size={15}/></span>
          <div><strong>{event.title}</strong><span>{event.detail}</span></div>
        </article>;
      })}
    </div>
  </section>;
}

const comparisonRows: { key: keyof Metrics; label: string; unit?: string; up?: boolean }[] = [
  { key: 'avg_dwell', label: 'Average dwell', unit: 'min' },
  { key: 'moves', label: 'Handling moves' },
  { key: 'missed', label: 'Missed departures' },
  { key: 'energy', label: 'Energy used', unit: 'kWh' },
  { key: 'shipped', label: 'Containers shipped', up: true },
  { key: 'unshipped', label: 'Containers unshipped' },
  { key: 'direct', label: 'Direct to rail', up: true },
  { key: 'shipped_avg_dwell', label: 'Shipped-only dwell', unit: 'min' },
];

function ResultTable({ greedy, optimized }: { greedy: Run; optimized: Run }) {
  return <section className="panel result-panel" aria-labelledby="results-title">
    <div className="panel-head"><div><h2 id="results-title">End-of-shift results</h2><span className="panel-meta">Optimized versus first-come-first-served</span></div></div>
    <div className="result-scroll"><table className="results-table">
      <thead><tr><th scope="col">Metric</th><th scope="col">Greedy</th><th scope="col">Optimized</th><th scope="col">Difference</th></tr></thead>
      <tbody>{comparisonRows.map(({ key, label, unit, up }) => {
        const before = greedy.metrics[key];
        const after = optimized.metrics[key];
        const diff = before == null || after == null ? null : Math.round((after - before) * 10) / 10;
        const improved = diff != null && (up ? diff > 0 : diff < 0);
        return <tr key={key} className={key === 'avg_dwell' || key === 'moves' ? 'judged-metric' : undefined}>
          <th scope="row">{label} {unit && <small>{unit}</small>}</th>
          <td>{before == null ? '—' : numbers.format(before)}</td>
          <td><strong>{after == null ? '—' : numbers.format(after)}</strong></td>
          <td>{diff == null || diff === 0 ? <span className="delta-neutral">{diff === 0 ? 'No change' : '—'}</span>
            : <span className={`delta ${improved ? 'improved' : 'declined'}`}>{diff < 0 ? <ArrowDownRight size={15}/> : <ArrowUpRight size={15}/>}
              {diff > 0 ? '+' : '−'}{numbers.format(Math.abs(diff))}</span>}</td>
        </tr>;
      })}</tbody>
    </table></div>
  </section>;
}

function ShipmentChart({ replay }: { replay: Replay }) {
  const { horizon, starting_hour } = replay.scenario;
  const [probe, setProbe] = useState<number | null>(null);
  const max = replay.scenario.containers.length;
  const x = (t: number) => 47 + t * 564 / horizon;
  const y = (n: number) => 236 - n * 165 / max;
  const minute = Math.min(probe ?? horizon, horizon);
  const optimized = replay.runs.optimized.frames[minute].metrics.shipped;
  const greedy = replay.runs.greedy.frames[minute].metrics.shipped;
  const yValues = Array.from(new Set([0, 1, 2, 3, 4].map(i => Math.round(max * i / 4))));

  function line(run: Run) {
    let previous = 0;
    const path = [`M ${x(0)} ${y(0)}`];
    for (const frame of run.frames) {
      if (previous !== frame.metrics.shipped) {
        path.push(`H ${x(frame.time)} V ${y(frame.metrics.shipped)}`);
        previous = frame.metrics.shipped;
      }
    }
    return path.join(' ') + ` H ${x(horizon)}`;
  }

  function pointerMove(event: PointerEvent<SVGRectElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const time = Math.round((event.clientX - rect.left) / rect.width * horizon);
    setProbe(Math.max(0, Math.min(horizon, time)));
  }

  return <section className="panel shipment-panel" aria-labelledby="shipments-title">
    <div className="panel-head"><div><h2 id="shipments-title">Containers shipped</h2><span className="panel-meta">Cumulative rail departures</span></div>
      <time className="chart-time">{clock(minute, starting_hour)}</time></div>
    <div className="chart-legend">
      <span><i className="series-optimized"/> Optimized <strong>{optimized}</strong></span>
      <span><i className="series-greedy"/> Greedy <strong>{greedy}</strong></span>
    </div>
    <svg viewBox="0 45 638 233" className="shipment-chart" role="img"
      aria-label={`Cumulative departures. Optimized ${replay.runs.optimized.metrics.shipped} containers and greedy ${replay.runs.greedy.metrics.shipped} containers at shift end.`}>
      {yValues.map(value => <g key={value}><path d={`M 47 ${y(value)} H 611`} className="chart-guide"/>
        <text x="35" y={y(value) + 4} textAnchor="end">{value}</text></g>)}
      {[0, 1, 2, 3, 4].map(mark => <text key={mark} x={x(horizon * mark / 4)} y="262" textAnchor="middle">
        {clock(horizon * mark / 4, starting_hour)}
      </text>)}
      <path d={line(replay.runs.greedy)} className="chart-greedy"/>
      <path d={line(replay.runs.optimized)} className="chart-optimized"/>
      {probe != null && <path d={`M ${x(minute)} 58 V 236`} className="chart-guide probe"/>}
      <circle cx={x(minute)} cy={y(greedy)} r="4" className="dot-greedy"/>
      <circle cx={x(minute)} cy={y(optimized)} r="4" className="dot-optimized"/>
      <rect x="47" y="58" width="564" height="178" fill="transparent" onPointerMove={pointerMove} onPointerLeave={() => setProbe(null)}/>
    </svg>
  </section>;
}

export function Benchmark({ replay }: { replay: Replay }) {
  const { greedy, optimized } = replay.runs;
  const { horizon, containers, delays, starting_hour } = replay.scenario;
  return <>
    <dl className="benchmark-context panel" aria-label="Benchmark inputs">
      <div><dt>Shift window</dt><dd>{clock(0, starting_hour)}–{clock(horizon, starting_hour)}</dd></div>
      <div><dt>Containers</dt><dd>{containers.length}</dd></div>
      <div><dt>Hook trucks</dt><dd>{replay.scenario.trucks}</dd></div>
      <div><dt>Delay events</dt><dd>{delays.length}</dd></div>
    </dl>
    <div className="benchmark-grid">
      <ResultTable greedy={greedy} optimized={optimized}/>
      <ShipmentChart replay={replay}/>
    </div>
    <details className="panel benchmark-methods">
      <summary><Info size={17}/><strong>How the comparison works</strong><ChevronDown size={16}/></summary>
      <div className="method-grid">
        <div><h3>Greedy dispatch</h3><p>Processes containers in arrival order. Loads compatible trains when possible and stages gate containers when a train is unavailable.</p></div>
        <div><h3>Optimized dispatch</h3><p>Uses CP-SAT to match trucks to jobs while reserving lanes, loading bays and storage. Replans each minute as train windows and demand change.</p></div>
        <div><h3>Metric definitions</h3><p>Dwell runs from gate arrival to rail departure. Unshipped containers count through shift end. Each transfer is one move and each eligible container can count as missed once.</p></div>
      </div>
    </details>
  </>;
}
