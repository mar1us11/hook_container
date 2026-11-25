import { useEffect, useRef, useState, type CSSProperties, type FormEvent, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { AlertCircle, ArrowRight, ChevronDown, Clock3, GanttChart, MapPinned, Minus, Pause, Play, Plus,
  Route, Settings2, TrainFront, RotateCcw, SkipForward, TriangleAlert, X } from 'lucide-react';
import { ActivityFeed, Benchmark, Fleet, MetricStrip, Schedule } from './Panels';
import { YardMap } from './YardMap';
import { ShiftSetup, TrackBoard } from './ShiftSetup';
import { clock, locations, presets, truckStatus, type Delay, type Frame, type Metrics, type Policy, type Preset, type Replay, type TrainState, type YardSettings } from './model';
import '@fontsource-variable/dm-sans/wght.css';
import './styles.css';

const SPEEDS = [1, 2, 4, 8, 16];
const DEFAULT_PRESET: Preset = 'late-service';
const DEFAULT_REPLAY_MINUTE = 44;

async function loadReplay(preset: Preset, disruptions: Delay[] = [], settings: YardSettings | null = null): Promise<Replay> {
  const response = disruptions.length || settings
    ? await fetch('/api/replay', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ preset, disruptions, settings }) })
    : await fetch(`/api/replay?preset=${preset}`);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : `Replay request failed (${response.status}).`);
  }
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The simulation API is unavailable. Start the FastAPI server on port 8000.');
  }
  return response.json();
}

function Logo() {
  return <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
    <rect width="32" height="32" rx="6" fill="currentColor"/>
    <path d="M8 10h6c4 0 5 5 10 5M8 16h16M8 22h6c4 0 5-5 10-5"
      fill="none" stroke="#172b25" strokeLinecap="round" strokeWidth="1.8"/>
    <path d="M11 8v4m0 2v4m0 2v4m10-11v6" stroke="#172b25" strokeLinecap="round" strokeWidth="1.4"/>
  </svg>;
}

function DelayDrawer({ replay, trains, minute, preferredTrain, pending, submit, close, error }: {
  replay: Replay; trains: TrainState[]; minute: number; preferredTrain: string | null; pending: boolean;
  submit: (delay: Delay) => void; close: () => void; error: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const eligible = trains.filter(train => train.status !== 'departed').sort((a, b) => a.arrival - b.arrival);
  const [train, setTrain] = useState(eligible.find(item => item.id === preferredTrain)?.id ?? eligible[0]?.id ?? '');
  const [duration, setDuration] = useState(20);
  const service = eligible.find(item => item.id === train);
  const start = replay.scenario.starting_hour;
  const holding = service?.status === 'loading';
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => { dialog?.close(); };
  }, []);

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit({ train_id: train, minutes: duration, at: minute });
  }

  return <dialog className="delay-drawer" ref={ref} onCancel={event => { event.preventDefault(); if (!pending) close(); }}
    aria-labelledby="delay-title">
    <form onSubmit={apply}>
      <div className="drawer-top">
        <div className="drawer-icon"><TriangleAlert size={21}/></div>
        <button type="button" className="icon-button quiet" onClick={close} disabled={pending} aria-label="Close delay controls"><X size={21}/></button>
      </div>
      <h2 id="delay-title">Inject train delay</h2>
      <p className="drawer-intro">Apply a delay at <strong>{clock(minute, start)}</strong>. Both dispatchers learn about it at that minute.</p>
      <div className="drawer-fields">
        <label htmlFor="delay-train">Train service</label>
        <div className="select-wrap">
          <select id="delay-train" value={train} onChange={event => setTrain(event.target.value)} required disabled={pending}>
            {eligible.map(state => {
              const spec = replay.scenario.trains.find(item => item.id === state.id)!;
              return <option key={state.id} value={state.id}>{state.id} · {spec.destination}</option>;
            })}
          </select><ChevronDown size={15}/>
        </div>
        <label htmlFor="delay-duration">Delay in minutes</label>
        <input id="delay-duration" type="number" min="1" max="180" step="1" value={duration || ''}
          onChange={event => setDuration(Number(event.target.value))} required disabled={pending}/>
        <div className="delay-options">{[10, 20, 30, 60].map(value =>
          <button type="button" key={value} aria-pressed={duration === value}
            onClick={() => setDuration(value)} disabled={pending}>+{value} min</button>)}</div>
        {service && <div className="delay-preview">
          <Clock3 size={17}/>
          <div><strong>{holding ? 'Hold the departure' : 'Shift the arrival window'}</strong>
            <p>{holding ? 'The train is already at the track. Its loading window stays open longer.'
              : 'Arrival and departure shift together. The timetable also accounts for track availability.'}</p>
            {holding && duration > 0 && duration <= 180 && <div className="delay-preview-times">
              {clock(service.departure, start)} <ArrowRight size={14}/> {clock(service.departure + duration, start)}
            </div>}
          </div>
        </div>}
      </div>
      {error && <p className="error-banner" role="alert"><AlertCircle size={16}/>{error}</p>}
      <div className="drawer-actions">
        <button type="button" className="button secondary" disabled={pending} onClick={close}>Cancel</button>
        <button type="submit" className="button primary" disabled={!train || pending}>{pending ? 'Replanning…' : 'Apply delay'}<ArrowRight size={16}/></button>
      </div>
    </form>
  </dialog>;
}

function Playback({ replay, time, speed, playing, pending, onTime, onSpeed, onPlay, onReset }: {
  replay: Replay; time: number; speed: number; playing: boolean; pending: boolean;
  onTime: (time: number) => void; onSpeed: (speed: number) => void; onPlay: () => void; onReset: () => void;
}) {
  const { horizon, starting_hour, delays } = replay.scenario;
  const progress = time / horizon * 100;
  return <div className="playback" aria-label="Shift playback">
    <div className="transport">
      <button className="icon-button transport-play" onClick={onPlay} disabled={pending}
        title={playing ? 'Pause playback' : 'Play simulation'} aria-label={playing ? 'Pause playback' : 'Play simulation'}>
        {playing ? <Pause size={17} fill="currentColor"/> : <Play size={16} fill="currentColor"/>}
        <span>{playing ? 'Pause' : time >= horizon ? 'Replay' : 'Play'}</span>
      </button>
      <button className="icon-button quiet" onClick={() => onTime(Math.min(horizon, Math.floor(time) + 1))}
        aria-label="Step one minute" title="Step one minute" disabled={pending || time >= horizon}><SkipForward size={17}/></button>
      <button className="icon-button quiet" onClick={onReset} disabled={pending}
        title="Reset shift and clear injected delays" aria-label="Reset shift"><RotateCcw size={16}/></button>
    </div>
    <div className="playback-clock">
      <time>{clock(time, starting_hour)}</time>
      <small>{playing ? 'Playing' : time >= horizon ? 'Complete' : 'Paused'}</small>
    </div>
    <div className="scrub">
      <div className="scrub-track">
        <input aria-label="Simulation timeline" aria-valuetext={clock(time, starting_hour)} type="range" min="0" max={horizon}
          disabled={pending} value={Math.floor(time)} onChange={event => onTime(Number(event.target.value))}
          style={{ '--progress': `${progress}%` } as CSSProperties}/>
        {delays.filter(delay => delay.at <= time).map((delay, index) => <button type="button" key={index} disabled={pending}
          aria-label={`Jump to ${delay.train_id} delay at ${clock(delay.at, starting_hour)}`}
          title={`${delay.train_id} delay · ${clock(delay.at, starting_hour)}`} className="timeline-marker"
          onClick={() => onTime(delay.at)} style={{ left: `${delay.at / horizon * 100}%` }}/>)}
      </div>
      <div className="scrub-labels"><span>{clock(0, starting_hour)}</span><span>{clock(horizon, starting_hour)}</span></div>
    </div>
    <div className="select-wrap speed-select">
      <select aria-label="Playback speed" disabled={pending} value={speed} onChange={event => onSpeed(Number(event.target.value))}>
        {SPEEDS.map(rate => <option key={rate} value={rate}>{rate}×</option>)}
      </select><ChevronDown size={13}/>
    </div>
  </div>;
}

function Yard({ replay, frame, time, policy, selectedTruck, selectedTrain, selectTruck, selectTrain, setPolicy, playback, jump }: {
  replay: Replay; frame: Frame; time: number; policy: Policy; selectedTruck: string | null; selectedTrain: string | null;
  selectTruck: (id: string) => void; selectTrain: (id: string) => void; setPolicy: (policy: Policy) => void; playback: ReactNode; jump: (time: number) => void;
}) {
  const [zoomed, setZoomed] = useState(false);
  const [board, setBoard] = useState(false);
  const truck = frame.fleet.find(item => item.id === selectedTruck);
  const job = truck?.job;
  const cargo = job?.container ? replay.scenario.containers.find(c => c.id === job.container) : null;
  const service = job?.train ? replay.scenario.trains.find(s => s.id === job.train) : null;
  const assignment = cargo && service ? `Deliver ${cargo.id} to ${service.id} for ${service.destination}.`
    : cargo && truck?.target ? `Stage ${cargo.id} at ${locations[truck.target]} for a train to ${cargo.destination}.`
    : job?.action === 'charge' ? 'Recharge at the charging bay.'
    : truck ? 'Parked at ' + locations[truck.location] + '.' : 'Select a truck on the map or in the fleet.';
  const expected = frame.trains
    .filter(train => train.status !== 'departed')
    .map(train => train.status === 'loading'
      ? { time: train.departure, title: `${train.id} departure` }
      : { time: train.arrival, title: `${train.id} arrival` })
    .filter(event => event.time > time && event.time <= replay.scenario.horizon)
    .sort((a, b) => a.time - b.time)[0];

  function jumpToRailUpdate() {
    const update = replay.runs[policy].events.find(event => event.time > time &&
      (event.kind === 'delay' || event.kind === 'arrival' || event.kind === 'departure'));
    jump(update?.time ?? replay.scenario.horizon);
  }
  return <section className="panel map-panel" aria-labelledby="map-title">
    <div className="panel-head map-head">
      <div><h2 id="map-title">{board ? 'Track occupancy' : 'Terminal map'}</h2>
        <span className="panel-meta">{replay.yard.tracks.length} {replay.yard.tracks.length === 1 ? 'track' : 'tracks'} · {frame.fleet.length} {frame.fleet.length === 1 ? 'truck' : 'trucks'} · {frame.inventory.gate} at gate</span></div>
      <div className="map-actions">
        <div className="segmented" aria-label="Dispatch policy" role="group">
          <button onClick={() => setPolicy('optimized')} aria-pressed={policy === 'optimized'}>Optimized</button>
          <button onClick={() => setPolicy('greedy')} aria-pressed={policy === 'greedy'}>Greedy</button>
        </div>
        <button className="map-mode" aria-pressed={board} onClick={() => setBoard(!board)}>
          {board ? <MapPinned size={15}/> : <GanttChart size={15}/>} {board ? 'Map' : 'Track board'}</button>
        {!board && <button className="icon-button map-zoom" onClick={() => setZoomed(value => !value)}
          aria-label={zoomed ? 'Fit terminal map' : 'Zoom terminal map'} title={zoomed ? 'Fit map' : 'Zoom map'}>
          {zoomed ? <Minus size={16}/> : <Plus size={16}/>}
        </button>}
      </div>
    </div>
    {board ? <TrackBoard replay={replay} frame={frame} time={time} selected={selectedTrain} onSelect={selectTrain}/> : <>
    <div className={`map-viewport ${zoomed ? 'zoomed' : ''}`} tabIndex={0} role="region" aria-label="Scrollable terminal map">
      <YardMap frame={frame} replay={replay} fraction={time - Math.floor(time)} selectedTruck={selectedTruck}
        selectedTrain={selectedTrain} onSelectTruck={selectTruck} onSelectTrain={selectTrain}/>
    </div>
    <div className="map-legend" aria-label="Map legend">
      <span><i className="key key-truck"/> Hook truck</span>
      <span><i className="key key-loaded"/> Hauling cargo</span>
      <span><i className="key key-rail"/> Berthed train</span>
      <span><i className="key key-storage"/> Occupied slot</span>
      <small className="map-pan-hint">Swipe to pan</small>
    </div></>}
    <div className="dispatch-strip">
      <Route size={19}/>
      <div><strong>{truck ? `${truck.id} · ${truckStatus[truck.status]}` : 'Follow a truck'}</strong>
        <span>{assignment}</span></div>
      {job && <time>Due {clock(job.finish, replay.scenario.starting_hour)}</time>}
    </div>
    {playback}
    {time < replay.scenario.horizon && <button className="next-event" onClick={jumpToRailUpdate}>
      <TrainFront size={15}/><span>Next rail update</span>
      {expected && <><strong>Expected {expected.title}</strong>
        <time>{clock(expected.time, replay.scenario.starting_hour)}</time></>}
      <SkipForward size={14}/>
    </button>}
  </section>;
}

function App() {
  const [preset, setPreset] = useState<Preset>(DEFAULT_PRESET);
  const [settings, setSettings] = useState<YardSettings | null>(null);
  const [setup, setSetup] = useState(false);
  const [setupError, setSetupError] = useState('');
  const [showAll, setShowAll] = useState(false);
  const [impact, setImpact] = useState<{ delay: Delay; before: Record<Policy, Metrics> } | null>(null);
  const [replay, setReplay] = useState<Replay | null>(null);
  const [userDelays, setUserDelays] = useState<Delay[]>([]);
  const [time, setTime] = useState(0);
  const [speed, setSpeed] = useState(4);
  const [playing, setPlaying] = useState(false);
  const [policy, setPolicy] = useState<Policy>('optimized');
  const [view, setView] = useState<'yard' | 'benchmark'>('yard');
  const [selectedTruck, setSelectedTruck] = useState<string | null>('HT-01');
  const [selectedTrain, setSelectedTrain] = useState<string | null>('RX-104');
  const [dialog, setDialog] = useState(false);
  const [drawerTrain, setDrawerTrain] = useState<string | null>(null);
  const [pending, setPending] = useState(true);
  const [error, setError] = useState('');
  const [delayError, setDelayError] = useState('');
  const retryReplay = useRef<(() => void) | null>(null);
  const horizon = replay?.scenario.horizon ?? 0;
  const minute = Math.floor(time);
  const frame = replay?.runs[policy].frames[minute];
  const canDelay = !!frame && !pending && minute < horizon && frame.trains.some(train => train.status !== 'departed');

  useEffect(() => {
    let active = true;
    loadReplay(DEFAULT_PRESET).then(data => {
      if (active) { setReplay(data); setTime(DEFAULT_REPLAY_MINUTE); }
    }).catch((err: Error) => { if (active) setError(err.message); })
      .finally(() => { if (active) setPending(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!playing || !horizon) return;
    let id: number;
    let previous = performance.now();
    function advance(now: number) {
      const interval = Math.min(100, now - previous) / 1000;
      previous = now;
      setTime(current => Math.min(horizon, current + interval * speed));
      id = requestAnimationFrame(advance);
    }
    id = requestAnimationFrame(advance);
    return () => cancelAnimationFrame(id);
  }, [playing, horizon, speed]);

  useEffect(() => { if (time >= horizon) setPlaying(false); }, [time, horizon]);

  async function replaceReplay(next: Preset, disruptions: Delay[], jumpTo: number, fromDialog = false,
                              config: YardSettings | null = settings, newShift = false) {
    retryReplay.current = () => void replaceReplay(next, disruptions, jumpTo, fromDialog, config, newShift);
    setPending(true);
    setPlaying(false);
    setError('');
    setDelayError('');
    setSetupError('');
    try {
      const data = await loadReplay(next, disruptions, config);
      setSettings(config);
      setImpact(fromDialog && replay ? { delay: disruptions[disruptions.length - 1],
        before: { greedy: replay.runs.greedy.metrics, optimized: replay.runs.optimized.metrics } } : null);
      setReplay(data);
      setPreset(next);
      setUserDelays(disruptions);
      setTime(Math.min(jumpTo, data.scenario.horizon));
      if (next !== preset || newShift || !disruptions.length) {
        setSelectedTruck('HT-01');
        setShowAll(false);
        setSelectedTrain(data.scenario.trains[0]?.id ?? null);
      }
      if (fromDialog) {
        setSelectedTrain(disruptions.at(-1)?.train_id ?? null);
        setDialog(false);
      }
      if (newShift) {
        setSetup(false);
        setPlaying(view === 'yard');
      }
    } catch (err) {
      (fromDialog ? setDelayError : newShift ? setSetupError : setError)(err instanceof Error ? err.message : 'Could not run this scenario.');
    } finally {
      setPending(false);
    }
  }

  function changeView(next: 'yard' | 'benchmark') {
    setView(next);
    if (next === 'benchmark') setPlaying(false);
  }

  function togglePlay() {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (time >= horizon) setTime(0);
    setPlaying(true);
  }

  function scrub(position: number) {
    setPlaying(false);
    setTime(position);
  }

  function openDelay(trainId: string | null) {
    setPlaying(false);
    setDelayError('');
    setDrawerTrain(trainId);
    setDialog(true);
  }

  function selectTruck(id: string) {
    setSelectedTruck(current => current === id ? null : id);
  }

  function selectTrain(id: string) {
    setSelectedTrain(id);
    if (frame?.trains.find(train => train.id === id)?.status === 'departed') setShowAll(true);
  }

  return <>
    <header className="app-header">
      <div className="header-inner">
        <button className="brand" onClick={() => changeView('yard')} aria-label="Switchyard operations"><Logo/><span>Switchyard</span></button>
        <nav aria-label="Main navigation">
          <button aria-current={view === 'yard' ? 'page' : undefined} onClick={() => changeView('yard')}>Operations</button>
          <button aria-current={view === 'benchmark' ? 'page' : undefined} onClick={() => changeView('benchmark')}>Benchmark</button>
        </nav>
        <div className="header-status" role="status">
          <MapPinned size={15}/><span>Terminal 01</span>
          <div className="header-divider"/>
          <span className="connection"><i className={replay && !pending ? 'ready' : ''}/>
            {pending ? 'Calculating' : replay ? 'Simulation online' : 'API unavailable'}</span>
        </div>
      </div>
    </header>
    <main>
      <div className="page-heading">
        <div>
          <h1>{view === 'yard' ? 'Yard control' : 'Scheduler benchmark'}</h1>
          <p>{view === 'yard' ? (replay
            ? `Follow ${replay.scenario.containers.length} ${replay.scenario.containers.length === 1 ? 'container' : 'containers'} from the gate to outbound trains as the scheduler dispatches trucks.`
            : 'Freight terminal simulation')
            : 'Full-shift comparison on the same arrivals, fleet, and disruptions.'}</p>
        </div>
        <div className={`heading-actions${view === 'benchmark' ? ' benchmark-actions' : ''}`}>
          <div className="select-wrap scenario-select">
            <select aria-label="Scenario" value={preset} disabled={pending}
              onChange={event => void replaceReplay(event.target.value as Preset, [], 0, false, null)}>
              {presets.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select><ChevronDown size={15}/>
          </div>
          <button className="button secondary" disabled={!replay || pending} onClick={() => { setPlaying(false); setSetupError(''); setSetup(true); }}>
            <Settings2 size={16}/> Shift setup</button>
          {view === 'yard' ? <button className="button primary" onClick={() => openDelay(selectedTrain)} disabled={!canDelay}>
            <TriangleAlert size={17}/> Inject train delay
          </button> : <>
            <button className="button secondary" disabled={pending}
              onClick={() => void replaceReplay(DEFAULT_PRESET, [], DEFAULT_REPLAY_MINUTE, false, null)}>
              <RotateCcw size={15}/> Default benchmark
            </button>
            <button className="button secondary" onClick={() => changeView('yard')}>Back to yard <ArrowRight size={16}/></button>
          </>}
        </div>
      </div>

      {error && <div className="error-banner" role="alert"><AlertCircle size={17}/>{error}
        <button className="button secondary" onClick={() => {
          if (retryReplay.current) retryReplay.current();
          else void replaceReplay(DEFAULT_PRESET, [], DEFAULT_REPLAY_MINUTE, false, null);
        }}>Retry</button></div>}
      {!replay && !error && <div className="replay-loading panel" role="status"><span/> Calculating the shift…</div>}
      {replay && frame && (view === 'benchmark' ? <Benchmark replay={replay}/> : <>
        {impact && minute >= impact.delay.at && <section className="impact-strip" aria-label="Delay impact" role="status">
          <TriangleAlert size={20}/><div><strong>{impact.delay.train_id} · +{impact.delay.minutes} min</strong>
          <span>End-of-shift impact · {policy === 'optimized' ? 'optimized dispatch' : 'greedy dispatch'}</span></div>
          {(['avg_dwell','moves','shipped'] as const).map((key, index) => <div key={key}>
            <span>{['Dwell (min)','Handling moves','Shipped'][index]}</span>
            <b>{impact.before[policy][key]} → {replay.runs[policy].metrics[key]}</b></div>)}
        </section>}
        <MetricStrip frame={frame} frames={replay.runs[policy].frames} total={replay.scenario.containers.length}/>
        <div className="operations-grid">
          <Yard replay={replay} frame={frame} time={time} policy={policy} setPolicy={setPolicy}
            selectedTruck={selectedTruck} selectedTrain={selectedTrain} selectTruck={selectTruck} selectTrain={selectTrain} jump={scrub}
            playback={<Playback replay={replay} time={time} speed={speed} playing={playing} pending={pending}
              onTime={scrub} onSpeed={setSpeed} onPlay={togglePlay} onReset={() => void replaceReplay(preset, [], 0)}/>}/>
          <Schedule frame={frame} replay={replay} selected={selectedTrain} onSelect={selectTrain} showAll={showAll} setShowAll={setShowAll}
            onDelay={openDelay} delayEnabled={canDelay}/>
        </div>
        <div className="support-grid">
          <Fleet frame={frame} selected={selectedTruck} onSelect={selectTruck}/>
          <ActivityFeed events={replay.runs[policy].events} minute={minute} start={replay.scenario.starting_hour}/>
        </div>
      </>)}
      {setup && replay && <ShiftSetup replay={replay} settings={settings} busy={pending} error={setupError}
        close={() => setSetup(false)} run={config => void replaceReplay(preset, [], 0, false, config, true)}/>}
      {dialog && replay && frame && <DelayDrawer replay={replay} trains={frame.trains} minute={minute}
        preferredTrain={drawerTrain} pending={pending} close={() => setDialog(false)} error={delayError}
        submit={delay => void replaceReplay(preset, [...userDelays, delay], minute, true)}/>}
    </main>
  </>;
}

createRoot(document.getElementById('root')!).render(<App/>);
