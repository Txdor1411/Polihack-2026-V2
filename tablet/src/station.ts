// Datele statiei (GET /api/state) si regulile cu care pagina le citeste. Sunt aceleasi functii ca in pagina statiei
// (base_station.py): daca regulile se schimba acolo, se schimba si aici.

export type Status = 'review' | 'confirmed' | 'closed' | 'dismissed';

export type Alert = {
  simulated_location?: boolean;
  camera_test?: boolean;
  id: number;
  kind: string;
  drone: number;
  track: number;
  lat: number;
  lon: number;
  gps: boolean;
  here?: string; // pozitia e locul laptopului statiei (camera de test): "browser" sau "typed"; "" = pozitia din pachet
  acc?: number | null; // cat de precis e acel loc, in metri
  sim: boolean;
  dist: number;
  bearing: number;
  conf: number;
  time: number;
  ack: boolean;
  status: Status;
  help: number;
  kit: { drone: number; time: number } | null;
};

export type Drone = {
  camera_test?: boolean;
  id: number;
  lat: number;
  lon: number;
  battery: number; // 255 = necunoscut
  gps: boolean;
  here?: string;
  sim: boolean;
  seen: number;
};

export type StationState = {
  alerts: Alert[];
  drones: Record<string, Drone>;
  raw: string[];
  now: number;
};

// Ce spune harta din WebView despre ea insasi (mesajul "map" trimis de pagina).
export type MapInfo = {
  ok: boolean;
  loading?: boolean;
  base: string;
  is3d: boolean;
  has3d: boolean;
  fit: boolean;
  bearing: number;
  kitSpeed: number;
  bases: string[];
  legend: { k: string; t: string }[];
};

export const NAMES: Record<string, string> = { FALLEN: 'Fallen Runner', X_SIGN: 'X Sign', ARM_UP: 'Raised arm' };
export const STATES: Record<Status, string> = {
  review: 'To Review',
  confirmed: 'Confirmed',
  closed: 'Closed',
  dismissed: 'False Alarm',
};
export const NEAR_M = 15;

type Pos = { lat: number; lon: number };

export const hasPos = (o: Pos) => !!(o.lat || o.lon) && Math.abs(o.lat) <= 90 && Math.abs(o.lon) <= 180;
export const lost = (s: StationState, d: Drone) => s.now - d.seen >= 6;
export const isOpen = (a: Alert) => a.status === 'review' || a.status === 'confirmed';
export const droneLabel = (a: Alert) => 'Drone ' + a.drone;
export const alertName = (a: Alert) => NAMES[a.kind] || 'Alert';
// O alerta, recunoscuta si dupa o repornire a statiei (numerele ei o iau atunci de la 1).
export const alertKey = (a: Alert) => a.id + ':' + a.time;
export const accText = (m: number) => (m < 1000 ? m + ' m' : (m / 1000).toFixed(1) + ' km');

export function meters(a: Pos, b: Pos) {
  const k = Math.PI / 180;
  return Math.hypot((b.lon - a.lon) * k * Math.cos(((a.lat + b.lat) / 2) * k), (b.lat - a.lat) * k) * 6371000;
}

const two = (n: number) => String(n).padStart(2, '0');
export function hms(t: number) {
  const d = new Date(t * 1000);
  return two(d.getHours()) + ':' + two(d.getMinutes()) + ':' + two(d.getSeconds());
}

export function etaParts(m: number, kitSpeed: number): [number, number] {
  const sec = Math.max(10, Math.round(m / kitSpeed / 10) * 10);
  return [Math.floor(sec / 60), sec % 60];
}
export function etaText(m: number, kitSpeed: number) {
  const p = etaParts(m, kitSpeed);
  return [p[0] ? p[0] + ' min' : '', p[1] ? p[1] + ' s' : ''].filter(Boolean).join(' ');
}

// Drona propusa pentru trusa: cea mai apropiata drona activa cu pozitie, de preferat alta decat cea care a semnalat.
// O camera de test nu e drona: nu duce trusa.
export function kitPick(s: StationState, a: Alert) {
  if (!hasPos(a)) return null;
  const busy = new Set(s.alerts.filter((x) => x.status === 'confirmed' && x.kit).map((x) => x.kit!.drone));
  let best: { d: Drone; m: number; other: boolean } | null = null;
  for (const d of Object.values(s.drones)) {
    if (d.camera_test || busy.has(d.id) || lost(s, d) || !hasPos(d)) continue;
    const m = meters(d, a);
    const other = d.id !== a.drone;
    if (!best || (other && !best.other) || (other === best.other && m < best.m)) best = { d, m, other };
  }
  return best;
}

// Unde e drona cu trusa. kitSpeed vine de la pagina statiei; pana ajunge, nu spunem un timp inventat.
export function kitState(s: StationState, a: Alert, kitSpeed: number | null) {
  const d = a.kit ? s.drones[String(a.kit.drone)] : undefined;
  if (!d || lost(s, d)) return 'no signal';
  if (!hasPos(d) || !hasPos(a)) return 'no position';
  const m = meters(d, a);
  if (m < NEAR_M) return 'at the alert position';
  return kitSpeed ? 'about ' + etaText(m, kitSpeed) + ' away' : null;
}

export function looksLikeStation(s: any): s is StationState {
  return !!s && Array.isArray(s.alerts) && typeof s.drones === 'object' && s.drones !== null && typeof s.now === 'number';
}

// Adresa scrisa de om -> http://gazda:port, fara bara la sfarsit. Portul statiei e 8000 daca nu e scris altul.
export function cleanAddress(text: string) {
  let t = text.trim().replace(/\/+$/, '');
  if (!t) return '';
  if (!/^https?:\/\//i.test(t)) t = 'http://' + t;
  const m = /^(https?:\/\/)(\[[^\]]+\]|[^/:]+)(:\d+)?(\/.*)?$/i.exec(t);
  if (!m) return '';
  return m[1].toLowerCase() + m[2] + (m[3] || ':8000');
}
