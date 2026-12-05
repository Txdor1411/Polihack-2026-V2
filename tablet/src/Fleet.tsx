import { useEffect, useRef, type ComponentRef, useState, type ReactNode } from 'react';
import { Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { CircleButton, Empty, Group, pressed, Tag, Title, Unit } from './bits';
import { Icon } from './Icon';
import { cameraLabel, hasPos, lost, type Drone, type MapInfo, type StationState } from './station';
import { C } from './theme';

type Props = {
  s: StationState;
  selected: string | null;
  legend: MapInfo['legend'] | null;
  station: string;
  reveal: { key: string; n: number } | null;
  bottomPad: number;
  onPick: (key: string) => void;
  onCollapse?: () => void;
  onChangeStation: () => void;
};

const BASE_LEGEND: MapInfo['legend'] = [
  { k: 'drone', t: 'Drone' },
  { k: 'r', t: 'Alert to review' },
  { k: 'c', t: 'Confirmed alert' },
];

export function FleetPanel({ s, selected, legend, station, reveal, bottomPad, onPick, onCollapse, onChangeStation }: Props) {
  const dr = Object.values(s.drones).sort((a, b) => a.id - b.id);
  const [radio, setRadio] = useState(false);

  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const ys = useRef<Record<string, number>>({});
  useEffect(() => {
    if (!reveal) return;
    const t = setTimeout(() => {
      const y = ys.current[reveal.key];
      if (y !== undefined) scroll.current?.scrollTo({ y: Math.max(0, y - 6), animated: true });
    }, 90);
    return () => clearTimeout(t);
  }, [reveal]);

  return (
    <>
      <View style={st.head}>
        <Title>Fleet</Title>
        {onCollapse ? <CircleButton icon="back" label="Collapse fleet panel" onPress={onCollapse} /> : null}
      </View>
      <ScrollView ref={scroll} style={st.scroll} contentContainerStyle={[st.list, { paddingBottom: bottomPad }]} showsVerticalScrollIndicator={false}>
        {dr.length ? (
          <Group>
            {dr.map((d, i) => (
              <View key={d.id} onLayout={(e) => (ys.current['d' + d.id] = e.nativeEvent.layout.y)}>
                <DroneRow s={s} d={d} first={!i} sel={selected === 'd' + d.id} onPick={onPick} />
              </View>
            ))}
          </Group>
        ) : (
          <Empty soft title="Waiting for the First Drone" text="Drones appear here as soon as the station hears from them." />
        )}

        <View style={st.legend} accessibilityLabel="Map legend">
          {(legend && legend.length ? legend : BASE_LEGEND).map((l) => (
            <View key={l.k + l.t} style={st.legendRow}>
              <View style={st.legendMark}>
                <LegendMark k={l.k} />
              </View>
              <Text style={st.small}>{l.t}</Text>
            </View>
          ))}
        </View>

        <View style={st.radio}>
          <Pressable
            accessibilityRole="button"
            accessibilityState={{ expanded: radio }}
            onPress={() => setRadio(!radio)}
            style={(p) => [st.radioHead, pressed(p)]}>
            <Icon name={radio ? 'down' : 'chev'} size={14} color={C.text2} />
            <Text style={st.small}>Last Radio Packets</Text>
          </Pressable>
          {radio ? <Text style={st.raw}>{s.raw.join('\n') || 'No packets yet.'}</Text> : null}
          <View style={st.stationRow}>
            <View style={{ flex: 1 }}>
              <Text style={st.stationL}>Station</Text>
              <Text style={st.stationA} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.8}>
                {station.replace(/^https?:\/\//, '')}
              </Text>
            </View>
            <Pressable accessibilityRole="button" accessibilityLabel="Change station address" onPress={onChangeStation} hitSlop={6} style={(p) => [st.change, pressed(p)]}>
              <Text style={st.changeT}>Change</Text>
            </Pressable>
          </View>
        </View>
      </ScrollView>
    </>
  );
}

function LegendMark({ k }: { k: string }) {
  if (k === 'route') return <View style={{ width: 22, height: 5, borderRadius: 3, backgroundColor: C.route }} />;
  if (k === 'sector')
    return (
      <Svg width={22} height={6} viewBox="0 0 22 6">
        <Path d="M1 3h20" stroke="#15161a" strokeWidth={5} strokeLinecap="round" />
        <Path d="M2 3h18" stroke="#fff" strokeWidth={2.4} strokeDasharray="4 3.2" />
      </Svg>
    );
  return <View style={[st.dot, { backgroundColor: k === 'r' ? C.review : k === 'c' ? C.alarm : C.accent }]} />;
}

function DroneRow({ s, d, first, sel, onPick }: { s: StationState; d: Drone; first: boolean; sel: boolean; onPick: (key: string) => void }) {
  const L = lost(s, d);
  const low = d.battery !== 255 && d.battery < 25;
  const ago = Math.max(0, Math.round(s.now - d.seen));
  const job = s.alerts.find((a) => a.kit && a.kit.drone === d.id && a.status === 'confirmed');
  const sub = sel ? C.washSub : C.text2;
  const txt = (t: string, color: string = sub) => <Text style={[st.meta, { color }]}>{t}</Text>;

  const segs: ReactNode[] = L
    ? [txt('No signal', C.warn), txt('last heard ' + (ago < 90 ? ago + ' s' : Math.round(ago / 60) + ' min') + ' ago')]
    : [
        d.battery === 255 ? (
          txt('Battery unknown')
        ) : (
          <View style={st.batt}>
            <Icon name="batt" size={15} color={sub} />
            <Text style={[st.meta, { color: sub }]}>
              {d.battery}
              <Unit>%</Unit>
            </Text>
          </View>
        ),
        job ? (
          <View style={st.batt}>
            {txt('Sent to ' + cameraLabel(job))}
            <Tag>DEMO</Tag>
          </View>
        ) : low ? (
          txt('Low battery', C.review)
        ) : (
          txt(hasPos(d) ? 'Live' : 'No position')
        ),
      ];

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: sel }}
      accessibilityHint={hasPos(d) ? 'Shows it on the map' : 'No position, not on the map'}
      onPress={() => onPick('d' + d.id)}
      style={(p) => [st.row, sel && st.rowSel, pressed(p)]}>
      {first ? null : <View style={st.rowLine} />}
      <View style={[st.num, L && { backgroundColor: C.fill }]}>
        <Text style={[st.numT, L && { color: C.pillText }]}>{d.id}</Text>
      </View>
      <View style={st.tt}>
        <View style={st.nm}>
          <Text style={st.nmT}>{d.camera_test ? 'Camera' : 'Drone'} {d.id}</Text>
          {d.sim ? <Tag>SIM</Tag> : null}
        </View>
        {/* segmentele trec pe randul urmator intregi; linia despartitoare de la inceput de rand ramane ascunsa */}
        <View style={st.segs}>
          {segs.map((seg, i) => (
            <View key={i} style={st.seg}>
              <View style={st.segBar} />
              {seg}
            </View>
          ))}
        </View>
      </View>
      {sel ? <Icon name="check" size={18} color={C.washText} /> : null}
    </Pressable>
  );
}

const st = StyleSheet.create({
  head: { paddingHorizontal: 16, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, minHeight: 44 },
  scroll: { flexGrow: 0, flexShrink: 1 },
  list: { paddingHorizontal: 16, paddingTop: 2, gap: 14 },
  small: { color: C.text2, fontSize: 13 },

  row: { minHeight: 64, paddingVertical: 10, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 12 },
  rowSel: { backgroundColor: 'rgba(96,160,248,0.16)' },
  rowLine: { position: 'absolute', left: 60, right: 0, top: 0, height: 1, backgroundColor: C.hair },
  num: { width: 34, height: 34, borderRadius: 17, backgroundColor: C.accent, alignItems: 'center', justifyContent: 'center' },
  numT: { color: C.accentInk, fontSize: 14, fontWeight: '700', fontVariant: ['tabular-nums'] },
  tt: { flex: 1, gap: 2 },
  nm: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', columnGap: 8, rowGap: 2 },
  nmT: { color: C.text, fontSize: 16, fontWeight: '600' },
  meta: { fontSize: 13, fontVariant: ['tabular-nums'] },
  segs: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 17, rowGap: 3, overflow: 'hidden' },
  seg: { marginLeft: -17, paddingLeft: 17, justifyContent: 'center' },
  segBar: { position: 'absolute', left: 8, top: '50%', width: 1, height: 12, marginTop: -6, backgroundColor: 'rgba(255,255,255,0.18)' },
  batt: { flexDirection: 'row', alignItems: 'center', gap: 5 },

  legend: { gap: 8, paddingHorizontal: 6, paddingTop: 2 },
  legendRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  legendMark: { width: 22, alignItems: 'center' },
  dot: { width: 14, height: 14, borderRadius: 7, borderWidth: 2, borderColor: '#fff' },

  radio: { paddingHorizontal: 6 },
  radioHead: { minHeight: 44, flexDirection: 'row', alignItems: 'center', gap: 6 },
  raw: {
    marginBottom: 8,
    padding: 10,
    borderRadius: 12,
    backgroundColor: C.card,
    color: C.text3,
    fontSize: 11.5,
    lineHeight: 16,
    fontFamily: Platform.select({ ios: 'Menlo', default: 'monospace' }),
  },
  stationRow: { minHeight: 56, paddingTop: 6, flexDirection: 'row', alignItems: 'center', gap: 10, borderTopWidth: 1, borderTopColor: C.hair },
  stationL: { color: C.text2, fontSize: 12.5 },
  stationA: { color: C.text3, fontSize: 14, fontVariant: ['tabular-nums'] },
  change: { minHeight: 44, justifyContent: 'center' },
  changeT: { color: C.washText, fontSize: 14, fontWeight: '600' },
});
