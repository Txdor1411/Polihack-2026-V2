import Svg, { Path } from 'react-native-svg';

// Aceleasi desene ca in pagina statiei (PATHS), ca aplicatia si pagina sa arate la fel.
const PATHS = {
  check: 'M5 12.5l4.5 4.5L19 7.5',
  bell: 'M12 4a6 6 0 0 0-6 6v4l-2 3h16l-2-3v-4a6 6 0 0 0-6-6z M10 20h4',
  drone:
    'M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M10.6 10.6L7.3 7.3 M13.4 10.6l3.3-3.3 M10.6 13.4l-3.3 3.3 M13.4 13.4l3.3 3.3 M3 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M3 18.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16 18.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0',
  chev: 'M9 6l6 6-6 6',
  back: 'M15 6l-6 6 6 6',
  down: 'M6 9l6 6 6-6',
  bang: 'M12 6v7 M12 17v.5',
  x: 'M7 7l10 10 M17 7L7 17',
  batt: 'M3 8h15v8H3z M21 11v2',
  phone: 'M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z',
  kit: 'M4 8h16v11H4z M9 8V5h6v3 M12 11v5 M9.5 13.5h5',
  layers: 'M12 4l9 5-9 5-9-5z M3 14l9 5 9-5',
  fit: 'M4 9V5h4 M16 5h4v4 M20 15v4h-4 M8 19H4v-4',
  map: 'M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2z M9 4v14 M15 6v14',
  nolink: 'M5 18v-2 M10 18v-6 M15 18V8 M20 18V4 M3 4l18 17',
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 18, color = '#fff', width = 2 }: { name: IconName; size?: number; color?: string; width?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path d={PATHS[name]} stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

// Acul busolei: jumatatea alba arata nordul.
export function Needle({ size = 22 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path d="M12 3.5l3.6 8.5H8.4z" fill="#fff" />
      <Path d="M12 20.5L8.4 12h7.2z" fill="#8a8a92" />
    </Svg>
  );
}
