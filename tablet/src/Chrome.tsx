import { useEffect, useRef, type ReactNode } from 'react';
import { AccessibilityInfo, Animated, Easing, Pressable, StyleSheet, Text, View } from 'react-native';
import { pressed } from './bits';
import { Glass } from './Glass';
import { Icon, Needle, type IconName } from './Icon';
import type { MapInfo } from './station';
import { C, CTL } from './theme';

// Ce pluteste peste harta in afara panourilor: butoanele hartii si bara de file. Toate sunt sticla.

export type Tab = 'alerts' | 'fleet' | 'map';

function Badge({ n, style }: { n: number; style?: object }) {
  if (!n) return null;
  return (
    <View style={[st.badge, style]}>
      <Text style={st.badgeT}>{n}</Text>
    </View>
  );
}

export function RoundButton({
  label,
  onPress,
  disabled,
  badge,
  children,
}: {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  badge?: number;
  children: ReactNode;
}) {
  return (
    <View>
      <Glass kind="control" radius={CTL / 2} style={st.round}>
        <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: !!disabled }} disabled={disabled} onPress={onPress} style={(p) => [st.fill, pressed(p)]}>
          {children}
        </Pressable>
      </Glass>
      <Badge n={badge || 0} style={{ top: -4, right: -4 }} />
    </View>
  );
}

const BASE_NAMES: [string, string][] = [
  ['teren', 'Terrain'],
  ['sat', 'Satellite'],
  ['osm', 'Map'],
];

// Coloana din dreapta hartii: stilul hartii + relief 3D (lipite), tot traseul, nordul.
export function MapControls({
  info,
  menuOpen,
  onMenu,
  onBase,
  on3d,
  onFit,
  onNorth,
}: {
  info: MapInfo | null;
  menuOpen: boolean;
  onMenu: (open: boolean) => void;
  onBase: (base: string) => void;
  on3d: (on: boolean) => void;
  onFit: () => void;
  onNorth: () => void;
}) {
  const ok = !!info && info.ok;
  const can3d = ok && info.has3d;
  const on = ok && info.is3d;
  return (
    <View style={st.col}>
      <View>
        <Glass kind="control" radius={CTL / 2} style={st.pair}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Map style"
            accessibilityState={{ expanded: menuOpen, disabled: !ok }}
            disabled={!ok}
            onPress={() => onMenu(!menuOpen)}
            style={(p) => [st.pairBtn, pressed(p)]}>
            <Icon name="layers" size={20} color={ok ? '#fff' : C.muted} />
          </Pressable>
          <View style={st.pairLine} />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="3D relief"
            accessibilityState={{ selected: on, disabled: !can3d }}
            disabled={!can3d}
            onPress={() => on3d(!on)}
            style={(p) => [st.pairBtn, pressed(p)]}>
            <Text style={[st.d3, { color: !can3d ? C.muted : on ? C.washText : '#fff' }]}>3D</Text>
          </Pressable>
        </Glass>
        {menuOpen && info ? (
          <Glass radius={18} style={st.menu} accessibilityRole="menu" accessibilityLabel="Map style">
            {BASE_NAMES.map(([id, name]) => {
              const enabled = info.bases.includes(id);
              const checked = info.base === id;
              return (
                <Pressable
                  key={id}
                  accessibilityRole="menuitem"
                  accessibilityState={{ checked, disabled: !enabled }}
                  disabled={!enabled}
                  onPress={() => onBase(id)}
                  style={(p) => [st.menuItem, checked && st.menuOn, pressed(p)]}>
                  <Text style={[st.menuT, !enabled && { color: C.muted }]}>{name}</Text>
                  {checked ? <Icon name="check" size={18} /> : null}
                </Pressable>
              );
            })}
          </Glass>
        ) : null}
      </View>
      <RoundButton label="Show the whole route" disabled={!ok || !info.fit} onPress={onFit}>
        <Icon name="fit" size={20} color={ok && info.fit ? '#fff' : C.muted} />
      </RoundButton>
      <RoundButton label="Point the map north" disabled={!ok} onPress={onNorth}>
        <View style={{ transform: [{ rotate: -(info ? info.bearing : 0) + 'deg' }] }}>
          <Needle />
        </View>
      </RoundButton>
    </View>
  );
}

const TABS: [Tab, string, IconName][] = [
  ['alerts', 'Alerts', 'bell'],
  ['fleet', 'Fleet', 'drone'],
  ['map', 'Map', 'map'],
];
export const TAB_H = 68;

// Bara de file (ecran ingust): fila aleasa e o pastila care aluneca de la una la alta.
export function TabBar({ tab, onTab, review, width }: { tab: Tab; onTab: (t: Tab) => void; review: number; width: number }) {
  const bw = Math.min(104, Math.floor((width - 24 - 12 - 8) / 3));
  const idx = Math.max(0, TABS.findIndex((t) => t[0] === tab));
  const x = useRef(new Animated.Value(idx * (bw + 4))).current;
  const reduce = useRef(false);
  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled().then((v) => (reduce.current = v));
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', (v) => (reduce.current = v));
    return () => sub.remove();
  }, []);
  useEffect(() => {
    Animated.timing(x, {
      toValue: idx * (bw + 4),
      duration: reduce.current ? 0 : 420,
      easing: Easing.bezier(0.16, 1, 0.3, 1),
      useNativeDriver: true,
    }).start();
  }, [idx, bw, x]);
  return (
    <Glass radius={36} style={st.tabs} accessibilityRole="tablist">
      <Animated.View style={[st.lens, { width: bw, transform: [{ translateX: x }] }]} />
      {TABS.map(([id, name, icon]) => {
        const on = id === tab;
        return (
          <Pressable
            key={id}
            accessibilityRole="tab"
            accessibilityLabel={name + (id === 'alerts' && review ? ', ' + review + ' to review' : '')}
            accessibilityState={{ selected: on }}
            onPress={() => onTab(id)}
            style={(p) => [st.tab, { width: bw }, pressed(p)]}>
            <Icon name={icon} size={22} color={on ? '#fff' : 'rgba(255,255,255,0.8)'} />
            <Text style={[st.tabT, on && { color: '#fff' }]}>{name}</Text>
            {id === 'alerts' ? <Badge n={review} style={{ top: 4, right: Math.max(8, bw / 2 - 32) }} /> : null}
          </Pressable>
        );
      })}
    </Glass>
  );
}

const st = StyleSheet.create({
  fill: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  round: { width: CTL, height: CTL },
  col: { alignItems: 'center', gap: 12 },
  pair: { width: CTL },
  pairBtn: { width: CTL, height: CTL, alignItems: 'center', justifyContent: 'center' },
  pairLine: { height: 1, backgroundColor: C.hair },
  d3: { fontSize: 15, fontWeight: '700' },
  menu: { position: 'absolute', right: CTL + 10, top: 0, minWidth: 172, padding: 6, gap: 2 },
  menuItem: { minHeight: 44, paddingHorizontal: 12, borderRadius: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  menuOn: { backgroundColor: 'rgba(96,160,248,0.32)' },
  menuT: { color: '#fff', fontSize: 15, fontWeight: '500' },
  badge: { position: 'absolute', pointerEvents: 'none', minWidth: 20, height: 20, paddingHorizontal: 6, borderRadius: 10, backgroundColor: C.review, alignItems: 'center', justifyContent: 'center' },
  badgeT: { color: C.reviewInk, fontSize: 12, fontWeight: '700', fontVariant: ['tabular-nums'] },
  tabs: { flexDirection: 'row', gap: 4, padding: 6 },
  lens: { position: 'absolute', left: 6, top: 6, height: 56, borderRadius: 30, backgroundColor: 'rgba(255,255,255,0.16)' },
  tab: { height: 56, borderRadius: 30, alignItems: 'center', justifyContent: 'center', gap: 2 },
  tabT: { color: 'rgba(255,255,255,0.8)', fontSize: 12, fontWeight: '600' },
});
