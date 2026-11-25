import { useId, type KeyboardEvent } from 'react';
import { locations, type Frame, type Replay, type Track, type TrainState, type TruckState } from './model';

type Props = {
  frame: Frame; replay: Replay; fraction: number; selectedTruck: string | null; selectedTrain: string | null;
  onSelectTruck: (id: string) => void; onSelectTrain: (id: string) => void;
};

function activate(event: KeyboardEvent<SVGGElement>, action: () => void) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    action();
  }
}

function CargoBay({ x, y, width, label, count, capacity, gate = false }: {
  x: number; y: number; width: number; label: string; count: number; capacity?: number; gate?: boolean;
}) {
  const columns = 4;
  const slots = Math.min(capacity ?? 8, 8);
  const slotWidth = (width - 32) / columns;
  return <g transform={`translate(${x} ${y})`}>
    <rect width={width} height="83" rx="5" className={gate ? 'map-bay gate-bay' : 'map-bay'}/>
    <path d={`M 0 27 H ${width}`} stroke="#aeb9a8"/>
    <text x="11" y="18" className="bay-label">{label}</text>
    <text x={width - 10} y="18" className={gate ? 'bay-count gate-count' : 'bay-count'} textAnchor="end">
      {capacity === undefined ? count : `${count} / ${capacity}`}
    </text>
    {Array.from({ length: slots }, (_, index) => {
      const left = 10 + (index % columns) * (slotWidth + 4);
      const top = 34 + Math.floor(index / columns) * 21;
      const occupied = index < count;
      const overflow = index === slots - 1 && count > slots ? count - slots + 1 : 0;
      return <g key={index}>
        <rect x={left} y={top} width={slotWidth} height="16" rx="2"
          className={`cargo-slot ${occupied ? (gate ? 'occupied gate' : 'occupied') : ''}`}/>
        {occupied && <g stroke={gate ? '#79522f' : '#295f5a'}>
          <path d={`M ${left + 1} ${top + 14} h ${slotWidth - 2}`} opacity=".65"/>
          {[5, 9, 13, 17, 21, 25, 29, 33].filter(line => line < slotWidth - 2).map(line =>
            <path key={line} d={`M ${left + line} ${top + 3} v 9`} strokeWidth="1"/>)}
        </g>}
        {overflow > 0 && <g>
          <rect x={left + 1} y={top + 1} width={slotWidth - 2} height="14" rx="1.5" fill={gate ? '#835d36' : '#466e5e'}/>
          <text x={left + slotWidth / 2} y={top + 11.7} textAnchor="middle" fontFamily="monospace" fontSize="10" fontWeight="bold" fill="white">+{overflow}</text>
        </g>}
      </g>;
    })}
    {gate && <path d={`M 12 73 H ${width - 12}`} stroke="#bbb49b" strokeDasharray="3 4"/>}
  </g>;
}

function TrackLine({ letter, y, active }: { letter: string; y: number; active: boolean }) {
  return <g>
    <rect x="431" y={y - 33} width="19" height="19" rx="4" className={active ? 'track-chip active' : 'track-chip'}/>
    <text x="440.5" y={y - 20} textAnchor="middle" className={active ? 'track-letter active' : 'track-letter'}>{letter}</text>
    <text x="458" y={y - 20} className="track-label">Track {letter}</text>
    <path d={`M 426 ${y} H 880`} stroke="#c4c2b8" strokeWidth="20" strokeLinecap="round"/>
    <path d={`M 430 ${y} H 877`} stroke="#8d8679" strokeWidth="14" strokeDasharray="3 6"/>
    <path d={`M 427 ${y - 4} H 880 M 427 ${y + 4} H 880`} stroke="#52605b" strokeWidth="1.8"/>
    <path d={`M 426 ${y - 9} v 18 M 881 ${y - 9} v 18`} stroke="#53665f" strokeWidth="2.2"/>
  </g>;
}

function RailCars({ y, train, capacity, selected, onSelect }: {
  y: number; train: TrainState; capacity: number; selected: boolean; onSelect: () => void;
}) {
  const wagons = Math.min(capacity, 7);
  const width = 280 / wagons;
  return <g transform={`translate(467 ${y - 9})`} className="map-entity rail-entity" role="button" tabIndex={0}
    aria-label={`Inspect ${train.id}`} aria-pressed={selected} onClick={onSelect}
    onKeyDown={event => activate(event, onSelect)}>
    <title>{train.id} · {train.loaded}/{capacity} loaded</title>
    <rect className="entity-focus" x="-5" y="-5" width="369" height="28" rx="6"/>
    {Array.from({ length: wagons }, (_, index) => {
      const loaded = index < Math.ceil(train.loaded / capacity * wagons);
      const wagonWidth = width - 5;
      return <g key={index} transform={`translate(${index * width} 0)`}>
        <rect x="0" width={wagonWidth} height="18" rx="2" fill={loaded ? '#458878' : '#c1cec4'} stroke="#3b5d50"/>
        {loaded ? Array.from({length: Math.floor((wagonWidth - 7) / 4)}, (_, rib) =>
          <path key={rib} d={`M ${5 + rib * 4} 3v12`} stroke="#95b9a7" strokeWidth="1"/>)
          : <path d={`M3 3h${wagonWidth - 6}l-${wagonWidth - 6} 12h${wagonWidth - 6}Z`} fill="none" stroke="#96a99a" strokeWidth="1.15"/>}
        <path d={`M ${wagonWidth} 9 H ${width}`} stroke="#54675e" strokeWidth="2"/>
      </g>;
    })}
    <path d="M280-1h64l14 6v8l-14 6h-64Z" fill="#234e45" stroke="#153e36"/>
    <path d="M345 3l8 4v4l-8 4zM320 3h11v12h-11z" fill="#93c9b9"/>
    <rect x="285" y="3" width="28" height="12" rx="2" fill="#577d6e"/>
    {[289,293,297,301,305,309].map(x => <path key={x} d={`M${x} 5v8`} stroke="#294b40"/>)}
    <path d="M338 1v16" stroke="#e6b65f" strokeWidth="3"/>
    <rect x="45" y="-24" width="60" height="16" rx="4" className="rail-plate"/>
    <text x="75" y="-13" textAnchor="middle" className="rail-id">{train.id}</text>
  </g>;
}

function TruckMarker({ truck, x, y, selected, onSelect }: {
  truck: TruckState; x: number; y: number; selected: boolean; onSelect: () => void;
}) {
  const angle = truck.vx || truck.vy ? Math.atan2(truck.vy, truck.vx) * 180 / Math.PI : 0;
  return <g transform={`translate(${x} ${y})`}
    className={`map-entity truck-entity ${truck.carrying ? 'loaded' : ''} ${truck.status === 'idle' ? 'idle' : ''}`}
    onClick={onSelect} role="button" tabIndex={0} aria-label={`Inspect ${truck.id}`} aria-pressed={selected}
    onKeyDown={event => activate(event, onSelect)}>
    <title>{truck.id}{truck.target ? ` → ${locations[truck.target]}` : ''}</title>
    <circle r="20" className="entity-focus"/>
    <g transform={`rotate(${angle})`}>
      <path d="M-10-8h4m12 0h4M-10 8h4m12 0h4" stroke="#253831" strokeWidth="4" strokeLinecap="round"/>
      <rect x="-14" y="-6" width="23" height="12" rx="2" fill="#53635a" stroke="#364a3f"/>
      {truck.carrying ? <g><rect x="-15" y="-7.5" width="20" height="15" rx="1.6" fill="#d7974f" stroke="#8c5b2b"/>
        <path d="M-12-5v10m4-10v10m4-10v10m4-10v10" stroke="#a46a36" strokeWidth="1.2"/></g>
        : <path d="M-12-3h9l4 3-4 3h-8" fill="none" stroke="#9ab4a3" strokeWidth="2"/>}
      <rect x="5" y="-7" width="10" height="14" rx="2.7" className="truck-body"/>
      <path d="M10-5h2.5v10H10z" className="truck-window"/>
      <path d="M15-4v2m0 4v2" stroke="#fff1bc" strokeWidth="1.5"/>
    </g>
    <rect x="-21" y="13" width="42" height="15" rx="4" className="truck-plate"/>
    <text x="0" y="24" textAnchor="middle" className="truck-id">{truck.id}</text>
  </g>;
}

export function YardMap({ frame, replay, fraction, selectedTruck, selectedTrain, onSelectTruck, onSelectTrain }: Props) {
  const grid = useId();
  const stripe = useId();
  const { nodes, roads } = replay.yard;
  const { scenario } = replay;
  const parked = new Map<string, number>();
  const moving = frame.fleet.filter(truck => truck.vx || truck.vy);
  const manifest = new Map(scenario.trains.map(spec => [spec.id, spec]));
  const trainForTrack = (track: Track) => frame.trains.find(train => train.status === 'loading' && manifest.get(train.id)?.track === track);
  const tracks = replay.yard.tracks;
  const top = Math.min(0, ...tracks.map(t => t.y - 61));
  const followed = frame.fleet.find(truck => truck.id === selectedTruck);
  const routePoints = followed?.job && [
    [followed.x + fraction * followed.vx, followed.y + fraction * followed.vy],
    ...followed.job.route.map(node => nodes[node]),
  ];
  const lines = roads.map(([a, b]) => `M ${nodes[a].join(' ')} L ${nodes[b].join(' ')}`).join(' ');
  return <svg viewBox={`0 ${top} 920 ${390 - top}`} className="yard-svg" aria-label="Animated plan of the freight terminal">
    <defs>
      <pattern id={grid} width="18" height="18" patternUnits="userSpaceOnUse">
        <circle cx="1" cy="1" r=".75" fill="#9daea1"/>
      </pattern>
      <pattern id={stripe} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <path d="M 0 0 V 6" stroke="#aab5a6" strokeWidth="1.1"/>
      </pattern>
    </defs>

    <rect y={top} width="920" height={390 - top} fill="#e8e9df"/>
    <rect y={top} width="920" height={390 - top} fill={`url(#${grid})`} opacity=".38"/>
    {top < 0 && <path d={`M410 20 V${top + 15} H904 V30`} fill="#edf0e9" stroke="#b3c1b3" strokeDasharray="5 4"/>}
    {top < 0 && <g transform={`translate(45 ${top + 19})`} className="apron-sign">
      <rect width="314" height="62" rx="5" fill="#263f33"/>
      <path d="M145 10v42" stroke="#54715c"/>
      <text x="15" y="19">Berths in use</text>
      <text x="15" y="47" className="apron-number">{frame.trains.filter(t => t.status === 'loading').length} / {tracks.length}</text>
      <text x="160" y="19">Waiting for a track</text>
      <text x="160" y="47" className="apron-number">{frame.trains.filter(t => t.status === 'queued').length}</text>
    </g>}
    <path d="M0 38h107l25-18h83v14h129l27-14h513l15 15v326l-13 12H620l-18-9H359l-24 9H47l-24-24V246H0"
      fill="#efeee4" stroke="#b5b9a7" strokeDasharray="5 4" strokeWidth="1.4"/>
    <path d="M36 102h111l24 18v20l-22 18H36z M39 281h269v66H62l-23-18z M732 259h151v87H732z"
      fill="#e1e8dd" stroke="#cdd8ca"/>
    <path d="M56 299h228m-228 16h228m-228 16h228m462-54h124m-124 15h124m-124 15h124m-124 15h124"
      stroke="#ccd8cb" strokeDasharray="2 5"/>
    <g transform="translate(53 64)" className="map-orientation">
      <text x="0" y="-14" textAnchor="middle">N</text>
      <path d="M0-9l5 12L0 0l-5 3z" fill="#51695e"/>
      <circle r="10" cy="4" fill="none" stroke="#96a99b"/>
    </g>

    <path d={`M 0 215 H 133 ${lines}`} fill="none" stroke="#b2b9b0" strokeWidth="31" strokeLinecap="round" strokeLinejoin="round"/>
    <path d={`M 0 215 H 133 ${lines}`} fill="none" stroke="#d4dad4" strokeWidth="27" strokeLinecap="round" strokeLinejoin="round"/>
    <path d={`M 0 215 H 133 ${lines}`} fill="none" stroke="#f9f9ed" strokeWidth="1.7" strokeDasharray="8 6"/>
    {['west', 'junction', 'east', 'turn', 'upper'].map(node =>
      <circle key={node} cx={nodes[node][0]} cy={nodes[node][1]} r="4.5" fill="#f8f9f4" stroke="#9cb1a3" strokeWidth="1.4"/>)}
    <path d="M393 205l6 0m-3-3 3 3-3 3 M554 225h6m-3-3-3 3 3 3 M706 205h7m-3-3 3 3-3 3"
      fill="none" stroke="#889f93" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"/>
    <text x="363" y="263" textAnchor="middle" className="map-road-label">Main haul road</text>

    <path d="M424 89h173l19 15v13H439l-15-12z M692 175h75v23h-75z"
      fill={`url(#${stripe})`} stroke="#aebbae"/>
    {tracks.map(track => {
      const train = trainForTrack(track.id);
      const [x, y] = nodes[track.id];
      return <g key={track.id} data-track={track.id}>
        <rect x={x - 12} y={y - 9} width="24" height="18" rx="2" className="load-pad"/>
        <TrackLine letter={track.id.slice(-1).toUpperCase()} y={track.y} active={!!train}/>
        {train && <RailCars y={track.y} train={train} capacity={manifest.get(train.id)!.capacity}
          selected={selectedTrain === train.id} onSelect={() => onSelectTrain(train.id)}/>}
      </g>;
    })}
    <g transform="translate(60 295)" className="yard-shed">
      <path d="M4 5h192v38H4z" fill="#bdcabd"/>
      <rect width="192" height="38" rx="2" fill="#d3ddd2" stroke="#a8b8ab"/>
      <path d="M3 19h186M10 2v34m20-34v34m20-34v34m20-34v34m20-34v34m20-34v34m20-34v34m20-34v34m20-34v34" stroke="#bdcbbd"/>
      {[14,62,110,158].map(x => <rect key={x} x={x} y="8" width="21" height="8" fill="#e2e9df" stroke="#bbcbbb"/>)}
    </g>
    <g transform="translate(746 274)" fill="#ced8ca" stroke="#aebda9">
      <path d="M0 7 9 0h93v49h-93l-9-7Z"/>
      <path d="M9 24.5h92M9 0v49" fill="none"/>
      {[21,41,61,81].map(x => <path key={x} d={`M${x} 3v43`} stroke="#bdcbbb"/>)}
      {[18,46,74].map(x => <rect key={x} x={x} y="8" width="11" height="7" fill="#e2e8df"/>)}
    </g>

    <CargoBay x={42} y={174} width={177} label="Inbound gate" count={frame.inventory.gate} gate/>
    <CargoBay x={188} y={45} width={182} label="Storage North" count={frame.inventory.north} capacity={scenario.storage_north}/>
    <CargoBay x={364} y={276} width={183} label="Storage South" count={frame.inventory.south} capacity={scenario.storage_south}/>
    <g transform="translate(574 276)">
      <rect width="140" height="83" rx="5" className="map-bay"/>
      <path d="M 0 27 H 140" stroke="#b9c7be"/>
      <text x="11" y="18" className="bay-label">Charging bay</text>
      <rect x="43" y="33" width="55" height="40" rx="3" fill="#d6e7db" stroke="#8daea0" strokeDasharray="3 2"/>
      <path d="M73 40l-10 14h7l-2 11 10-15h-7z" fill="#477967"/>
    </g>

    {routePoints && routePoints.length > 1 && <g className="reserved-route" pointerEvents="none">
      <polyline points={routePoints.map(point => point.join(',')).join(' ')} fill="none" stroke="white" strokeWidth="7" strokeLinejoin="round"/>
      <polyline points={routePoints.map(point => point.join(',')).join(' ')} fill="none" stroke="#267552" strokeWidth="3.5"
        strokeDasharray="7 4" strokeLinejoin="round" strokeLinecap="round"/>
      <circle cx={routePoints.at(-1)![0]} cy={routePoints.at(-1)![1]} r="6" fill="white" stroke="#267552" strokeWidth="2.5"/>
    </g>}
    {frame.fleet.map(truck => {
      const traveling = truck.vx !== 0 || truck.vy !== 0;
      const offset = parked.get(truck.location) ?? 0;
      if (!traveling) parked.set(truck.location, offset + 1);
      const pullout = !traveling && moving.some(other => Math.hypot(other.x - truck.x, other.y - truck.y) < 30);
      const x = truck.x + truck.vx * fraction + (traveling ? 0 : (offset % 4) * 45) + (pullout ? 27 : 0);
      const y = truck.y + truck.vy * fraction + (traveling ? 0 : Math.floor(offset / 4) * 34) + (pullout ? 13 : 0);
      return <TruckMarker key={truck.id} truck={truck} x={x} y={y} selected={selectedTruck === truck.id}
        onSelect={() => onSelectTruck(truck.id)}/>;
    })}
  </svg>;
}
