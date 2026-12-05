// Aceleasi culori si dimensiuni ca pagina statiei (base_station.py, :root). Daca se schimba acolo, se schimba si aici.
export const C = {
  bg: '#1b1c1f',
  card: 'rgba(11,12,15,0.34)',
  tile: 'rgba(255,255,255,0.075)',
  fill: 'rgba(255,255,255,0.14)',
  hair: 'rgba(255,255,255,0.1)',
  text: '#ffffff',
  text2: '#c4c4cc',
  text3: '#dcdce2',
  muted: '#8a8a92',
  accent: '#60a0f8',
  accentInk: '#0a1a2f',
  wash: 'rgba(96,160,248,0.18)',
  washText: '#8cbbfa',
  washSub: '#b9c6da',
  review: '#f7e674',
  reviewInk: '#1c1b10',
  alarm: '#d23c45',
  warn: '#ffa0a6',
  done: '#6fdb8c',
  doneWash: 'rgba(111,219,140,0.14)',
  doneSoft: 'rgba(111,219,140,0.16)',
  doneSub: '#c3e6cd',
  pillText: '#e4e4e9',
  route: '#e8692b',
  // fara Liquid Glass (iPadOS mai vechi de 26, Android): aceleasi panouri, opace
  solidPanel: '#222327',
  solidCtl: '#3c3d43',
  rim: 'rgba(255,255,255,0.14)',
} as const;

export const WIDE = 960; // de la latimea asta in sus: doua panouri laterale; sub ea: panou jos + file
export const MID = 1200; // intre WIDE si MID panoul Fleet sta strans pana il deschide omul
export const GAP = 12;
export const CTL = 48;
