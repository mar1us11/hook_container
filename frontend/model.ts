export const presets = [
  { id: 'late-service', name: 'Late service' },
  { id: 'morning-rush', name: 'Morning rush' },
  { id: 'tight-capacity', name: 'Tight capacity' },
  { id: 'chisinau-baseline', name: 'Chișinău + Visterniceni (CFM)' },
  { id: 'chisinau-intermodal', name: 'Chișinău + Visterniceni (Stress)' },
] as const;

export type Preset = typeof presets[number]['id'];
export type Policy = 'optimized' | 'greedy';
export type Point = [number, number];
export type Track = string;
export type YardSettings = { track_count: number; train_count: number; container_count: number; trucks: number; train_capacity: number | null };
export type TrainSpec = { id: string; destination: string; track: Track; arrival: number; departure: number; capacity: number };
export type Delay = { train_id: string; at: number; minutes: number };
export type TrainState = { id: string; arrival: number; departure: number; delay: number; loaded: number; reserved: number;
  status: 'loading' | 'scheduled' | 'delayed' | 'queued' | 'departed' };
export type TruckState = { id: string; x: number; y: number; vx: number; vy: number; energy: number; capacity: number;
  location: string; target: string | null; carrying: string | null; status: string;
  job: { container: string | null; train: string | null; action: string; finish: number; route: string[] } | null };
export type Metrics = { avg_dwell: number; shipped_avg_dwell: number | null; moves: number; missed: number;
  energy: number; direct: number; shipped: number; arrived: number; pending: number; unshipped?: number };
export type Frame = { time: number; fleet: TruckState[]; trains: TrainState[];
  inventory: { gate: number; north: number; south: number }; metrics: Metrics };
export type YardEvent = { time: number; title: string; detail: string;
  kind: 'delay' | 'gate' | 'arrival' | 'departure' | 'charge' | 'move' | 'storage' };
export type Run = { frames: Frame[]; metrics: Metrics; events: YardEvent[] };
export type Replay = {
  scenario: { name: string; horizon: number; starting_hour: number; trucks: number; track_count: number; trains: TrainSpec[];
    containers: { id: string; destination: string; arrival: number; priority: number }[];
    storage_north: number; storage_south: number; delays: Delay[] };
  yard: { nodes: Record<string, Point>; roads: [string, string, number][]; tracks: { id: Track; y: number }[] };
  runs: Record<Policy, Run>;
};

export const locations: Record<string, string> = {
  gate: 'Inbound gate', north: 'Storage North', south: 'Storage South', charge: 'Charging bay',
  'rail-a': 'Track A', 'rail-b': 'Track B', west: 'West junction', junction: 'Yard junction',
  east: 'East junction', turn: 'East turn', upper: 'North junction',
  extension: 'North access road',
  ...Object.fromEntries(Array.from('cdef', letter => ['rail-' + letter, 'Track ' + letter.toUpperCase()])),
  ...Object.fromEntries(Array.from('cdef', letter => ['access-' + letter, 'Track ' + letter.toUpperCase() + ' access'])),
};

export const clock = (minute: number, start = 6) => {
  const total = Math.floor(start * 60 + minute);
  const day = Math.floor(total / 1440);
  const time = [Math.floor(total / 60) % 24, total % 60].map(value => String(value).padStart(2, '0')).join(':');
  return day ? `${time} (+${day}d)` : time;
};

export const truckStatus: Record<string, string> = {
  idle: 'Standby', drive: 'En route', haul: 'Hauling', pickup: 'Picking up',
  load: 'Loading rail', stage: 'Staging', waiting: 'Waiting for lane', charge: 'Charging',
};
