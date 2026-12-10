import { useEffect, useRef, useState } from 'react';
import { ArrowRight, Boxes, Clock3, Settings2, TrainFront, Truck, X } from 'lucide-react';
import { clock, type Frame, type Replay, type YardSettings } from './model';

const inputs = [
  { key: 'track_count', label: 'Loading tracks', max: 6, hint: 'One train can load on each track.', icon: TrainFront },
  { key: 'train_count', label: 'Train services', max: 60, hint: 'Spread across the shift timetable.', icon: Clock3 },
  { key: 'container_count', label: 'Inbound containers', max: 160, hint: 'Cargo arriving through the gate.', icon: Boxes },
  { key: 'trucks', label: 'Hook trucks', max: 8, hint: 'Vehicles shared by all tracks.', icon: Truck },
] as const;

export function ShiftSetup({ replay, settings, busy, error, close, run }: {
  replay: Replay; settings: YardSettings | null; busy: boolean; error: string;
  close: () => void; run: (settings: YardSettings) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { scenario } = replay;
  const [draft, setDraft] = useState<YardSettings>(settings ?? {
    track_count: scenario.track_count, train_count: scenario.trains.length,
    container_count: scenario.containers.length, trucks: scenario.trucks, train_capacity: null,
  });
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  return <dialog ref={dialog} className="setup-dialog" aria-labelledby="setup-title"
    onCancel={e => { e.preventDefault(); if (!busy) close(); }}>
    <form onSubmit={e => { e.preventDefault(); run(draft); }}>
      <div className="setup-title"><div><Settings2 size={18}/><span>{scenario.name}</span></div>
        <button disabled={busy} type="button" className="icon-button quiet" aria-label="Close shift setup" onClick={close}><X size={18}/></button></div>
      <h2 id="setup-title">Build a shift</h2>
      <p className="setup-intro">Set the yard size and workload. Every dispatcher gets the same timetable and cargo.</p>
      <fieldset disabled={busy}>
        {inputs.map(({ key, label, max, hint, icon: Icon }) => <div className="setup-field" key={key}>
          <Icon size={18}/><div><label htmlFor={'setup-' + key}>{label}</label><small>{hint}</small>
            <input type="range" aria-label={label + ' slider'} min={1} max={max} value={draft[key] || 1}
              onChange={e => setDraft({ ...draft, [key]: Number(e.target.value) })}/></div>
          <input id={'setup-' + key} type="number" required min={1} max={max} step={1} value={draft[key] || ''}
            onChange={e => setDraft({ ...draft, [key]: Number(e.target.value) })}/>
        </div>)}
        <div className="capacity-field"><label htmlFor="capacity">Load slots per train</label>
          <select id="capacity" value={draft.train_capacity ?? ''} onChange={e => setDraft({ ...draft, train_capacity: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Use timetable capacities</option>{Array.from({length: 24}, (_, i) => i + 1).map(n =>
              <option key={n} value={n}>{n} {n === 1 ? 'slot' : 'slots'} per service</option>)}
          </select></div>
      </fieldset>
      <p className="setup-note">Starts a new shift and clears manually added delays.</p>
      {error && <p role="alert" className="error-banner">{error}</p>}
      <div className="drawer-actions"><button type="button" disabled={busy} className="button secondary" onClick={close}>Cancel</button>
        <button disabled={busy} type="submit" className="button primary">{busy ? 'Comparing dispatchers…' : 'Run shift'} <ArrowRight size={15}/></button></div>
    </form>
  </dialog>;
}

export function TrackBoard({ replay, frame, time, selected, onSelect }: {
  replay: Replay; frame: Frame; time: number; selected: string | null; onSelect: (id: string) => void;
}) {
  const start = replay.scenario.starting_hour;
  const horizon = replay.scenario.horizon;
  const specs = new Map(replay.scenario.trains.map(train => [train.id, train]));
  const outsideShift = frame.trains.filter(train => train.arrival >= horizon).length;
  return <div className="track-board">
    <div className="board-axis"><span>Track</span><div>{[0, .25, .5, .75, 1].map(mark =>
      <time key={mark}>{clock(Math.round(horizon * mark), start)}</time>)}</div></div>
    {replay.yard.tracks.map(track => <div key={track.id} className="board-row">
      <strong>{track.id.slice(-1).toUpperCase()}</strong><div className="board-lane">
        {frame.trains.filter(train => specs.get(train.id)?.track === track.id && train.arrival < horizon).map(train => {
          const width = (Math.min(train.departure, horizon) - train.arrival) / horizon * 100;
          const label = train.id + ' · ' + clock(train.arrival, start) + '–' + clock(train.departure, start);
          return <button key={train.id} type="button" className={'board-service ' + train.status + (train.delay ? ' late' : '')}
            aria-label={'Inspect window ' + label} title={label + (train.delay ? ' · +' + train.delay + ' min' : '')}
            aria-pressed={selected === train.id} onClick={() => onSelect(train.id)}
            style={{ left: train.arrival / horizon * 100 + '%', width: width + '%' }}>
            {width >= 7 ? train.id : ''}
          </button>;
        })}
        <i className="board-now" style={{ left: time / horizon * 100 + '%' }}/>
      </div>
    </div>)}
    <div className="board-key"><span><i/>Loading window</span><span><i/>Delayed</span><span><i/>Replay time</span></div>
    <p>Windows use the latest known times. Select a service to see its original schedule.
      {outsideShift > 0 && ` ${outsideShift} ${outsideShift === 1 ? 'service starts' : 'services start'} after shift end.`}</p>
  </div>;
}
