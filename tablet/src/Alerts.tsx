import { useEffect, useRef, type ComponentRef, type ReactNode } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { CircleButton, Empty, Group, pressed, Tag, Title, Unit } from './bits';
import { Icon, type IconName } from './Icon';
import {
  accText,
  alertName,
  etaText,
  hasPos,
  hms,
  isOpen,
  kitPick,
  kitState,
  lost,
  NEAR_M,
  STATES,
  type Alert,
  type StationState,
} from './station';
import { C } from './theme';

// Ce poate cere panoul: aceleasi rute ca butoanele din pagina statiei.
export type Actions = {
  ack: (id: number) => void; // "Mark Help Called" -> POST /api/ack
  act: (id: number, action: 'confirm' | 'dismiss' | 'kit' | 'close' | 'undo', drone?: number) => void;
};

type Props = {
  s: StationState;
  linkOk: boolean;
  selected: string | null;
  kitSpeed: number | null;
  roomy: boolean; // panou lat (tableta in picioare): cifrele langa titlu, 4 casete pe rand, pasii unul langa altul
  reveal: { key: string; n: number } | null; // cardul ales de pe harta: il aducem in vedere
  bottomPad: number;
  onPick: (key: string) => void;
  onCollapse?: () => void;
  actions: Actions;
};

export function AlertsPanel({ s, linkOk, selected, kitSpeed, roomy, reveal, bottomPad, onPick, onCollapse, actions }: Props) {
  const dr = Object.values(s.drones);
  const live = dr.filter((d) => !lost(s, d)).length;
  const rev = s.alerts.filter((a) => a.status === 'review').length;
  // sus: alertele care asteapta o decizie si cea aleasa; restul, mai jos, pe un rand fiecare
  const top = s.alerts.filter((a) => isOpen(a) || selected === 'a' + a.id);
  const rest = s.alerts.filter((a) => !isOpen(a) && selected !== 'a' + a.id);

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

  const stats = (
    <View style={[st.stats, roomy && st.statsRoomy]}>
      <Stat value={String(rev)} unit={rev === 1 ? 'ALERT' : 'ALERTS'} label="to review" />
      <View style={st.statBar} />
      <Stat value={live + '/' + dr.length} unit="DRONES" label="live" />
      <View style={st.statBar} />
      <Stat value={hms(s.now)} label="last update" stale={!linkOk} />
    </View>
  );

  return (
    <>
      <View style={st.head}>
        <View style={st.headRow}>
          <Title>Alerts</Title>
          {roomy ? stats : null}
          {onCollapse ? <CircleButton icon="chev" label="Collapse alerts panel" onPress={onCollapse} /> : null}
        </View>
        {roomy ? null : stats}
      </View>
      <ScrollView
        ref={scroll}
        style={st.scroll}
        contentContainerStyle={[st.list, { paddingBottom: bottomPad }]}
        showsVerticalScrollIndicator={false}>
        {/* fara alerte statia nu spune "totul e in regula": spune doar ce stie (daca aude drone sau nu) */}
        {!s.alerts.length ? (
          live ? (
            <Empty icon="bell" title="No Alerts" text="Detected help signals and fallen runners appear here for review." />
          ) : (
            <Empty icon="drone" title="No Drones Live" text="Nothing can be detected until a drone reports in." />
          )
        ) : !s.alerts.some(isOpen) ? (
          <View style={st.clear}>
            <View style={st.okc}>
              <Icon name="check" size={18} color={C.done} />
            </View>
            <Text style={st.clearT}>Nothing is waiting for a decision.</Text>
          </View>
        ) : null}
        {top.map((a) => (
          <View key={a.id} onLayout={(e) => (ys.current['a' + a.id] = e.nativeEvent.layout.y)}>
            <AlertCard s={s} a={a} sel={selected === 'a' + a.id} roomy={roomy} kitSpeed={kitSpeed} onPick={onPick} actions={actions} />
          </View>
        ))}
        {rest.length ? (
          <>
            <Text style={st.sec} accessibilityRole="header">
              Earlier
            </Text>
            <Group>
              {rest.map((a, i) => (
                <EarlierRow key={a.id} a={a} first={!i} onPick={onPick} />
              ))}
            </Group>
          </>
        ) : null}
      </ScrollView>
    </>
  );
}

function Stat({ value, unit, label, stale }: { value: string; unit?: string; label: string; stale?: boolean }) {
  return (
    <View>
      <Text style={[st.statB, stale && { color: C.warn }]}>
        {value}
        {unit ? <Unit>{unit}</Unit> : null}
      </Text>
      <Text style={st.statS}>{label}</Text>
    </View>
  );
}

function AlertTitle({ a, size }: { a: Alert; size: number }) {
  return (
    <View style={st.nm}>
      <Text style={[st.nmT, { fontSize: size }]}>
        {alertName(a)} <Text style={st.nmN}>#{a.id}</Text>
      </Text>
      {a.sim ? <Tag>SIM</Tag> : null}
      {a.camera_test ? <Tag>Camera test</Tag> : null}
    </View>
  );
}

const ICO: Record<string, { bg: string; fg: string }> = {
  review: { bg: C.review, fg: C.reviewInk },
  confirmed: { bg: C.alarm, fg: '#fff' },
  closed: { bg: C.doneSoft, fg: C.done },
  dismissed: { bg: C.fill, fg: C.pillText },
};

function AlertCard({
  s,
  a,
  sel,
  roomy,
  kitSpeed,
  onPick,
  actions,
}: {
  s: StationState;
  a: Alert;
  sel: boolean;
  roomy: boolean;
  kitSpeed: number | null;
  onPick: (key: string) => void;
  actions: Actions;
}) {
  const pos = hasPos(a);
  const status = a.status;
  const ico = ICO[status];
  const helpDone = a.help ? <Step grow={roomy} kind="done" icon="check" title="Help Called" lines={['Marked at ' + hms(a.help)]} /> : null;
  const kitNow = status === 'confirmed' ? kitState(s, a, kitSpeed) : null;
  const kitDone = a.kit ? (
    <Step
      grow={roomy}
      kind="done"
      icon="check"
      title="Kit Drone Sent"
      demo
      lines={[
        'Drone ' + a.kit.drone + (kitNow ? ' · ' + kitNow : ''),
        'Recorded here only. The drone is not commanded yet.',
      ]}
    />
  ) : null;

  let acts: ReactNode;
  if (status === 'review') {
    acts = (
      <View style={st.acts}>
        <Pressable accessibilityRole="button" onPress={() => actions.act(a.id, 'confirm')} style={(p) => [st.btn, st.btnPri, pressed(p)]}>
          <Text style={[st.btnT, { color: C.accentInk }]}>Confirm</Text>
        </Pressable>
        <Pressable accessibilityRole="button" onPress={() => actions.act(a.id, 'dismiss')} style={(p) => [st.btn, pressed(p)]}>
          <Text style={st.btnT}>False Alarm</Text>
        </Pressable>
      </View>
    );
  } else if (status === 'confirmed') {
    const c = kitPick(s, a);
    acts = (
      <>
        <View style={[st.steps, roomy && st.stepsRoomy]}>
          {helpDone || (
            <Step grow={roomy} icon="phone" title="Mark Help Called" lines={['Call the medical team first, then tap here']} onPress={() => actions.ack(a.id)} />
          )}
          {kitDone ||
            (c ? (
              <Step
                grow={roomy}
                icon="kit"
                title="Send Kit Drone"
                lines={[
                  'Drone ' +
                    c.d.id +
                    ' is ' +
                    (c.other ? 'closest' : 'the only live drone') +
                    (c.m < NEAR_M ? ', already at the alert position' : kitSpeed ? ', about ' + etaText(c.m, kitSpeed) + ' away' : ''),
                ]}
                onPress={() => actions.act(a.id, 'kit', c.d.id)}
              />
            ) : (
              <Step grow={roomy} kind="off" icon="kit" title="Send Kit Drone" lines={[pos ? 'No live drone with a position' : 'This alert has no position to fly to']} />
            ))}
        </View>
        <View style={st.foot}>
          <LinkButton onPress={() => actions.act(a.id, 'undo')}>{a.help || a.kit ? 'Start Over' : 'Undo'}</LinkButton>
          <Pressable accessibilityRole="button" onPress={() => actions.act(a.id, 'close')} style={(p) => [st.btn, st.btnSm, pressed(p)]}>
            <Text style={[st.btnT, { fontSize: 14 }]}>Close Alert</Text>
          </Pressable>
        </View>
      </>
    );
  } else if (status === 'closed') {
    acts = (
      <>
        {helpDone || kitDone ? (
          <View style={[st.steps, roomy && st.stepsRoomy]}>
            {helpDone}
            {kitDone}
          </View>
        ) : (
          <Text style={st.note}>Closed without a recorded intervention.</Text>
        )}
        <LinkButton onPress={() => actions.act(a.id, 'undo')}>Reopen</LinkButton>
      </>
    );
  } else {
    acts = <LinkButton onPress={() => actions.act(a.id, 'undo')}>Undo</LinkButton>;
  }

  return (
    <View style={[st.card, sel && st.cardSel]} accessibilityLabel={alertName(a) + ' ' + a.id + ', ' + STATES[status]}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ selected: sel }}
        accessibilityHint={pos ? 'Shows it on the map' : 'No position, not on the map'}
        onPress={() => onPick('a' + a.id)}
        style={(p) => [st.cardHead, pressed(p)]}>
        <View style={[st.ico, { backgroundColor: ico.bg }]}>
          <Icon name={status === 'closed' ? 'check' : a.kind === 'X_SIGN' ? 'x' : 'bang'} size={20} color={ico.fg} />
        </View>
        <View style={st.tt}>
          <View style={st.topRow}>
            <View style={{ flex: 1 }}>
              <AlertTitle a={a} size={17} />
            </View>
            <View style={[st.pill, status === 'review' && { backgroundColor: C.review }, status === 'confirmed' && { backgroundColor: C.alarm }, status === 'closed' && { backgroundColor: C.doneSoft }]}>
              <Text style={[st.pillT, status === 'review' && { color: C.reviewInk }, status === 'confirmed' && { color: '#fff' }, status === 'closed' && { color: C.done }]}>
                {STATES[status]}
              </Text>
            </View>
          </View>
          <Text style={st.meta}>
            {a.camera_test ? 'Camera' : 'Drone'} {a.drone} {'·'} runner #{a.track} {'·'} {hms(a.time)}
          </Text>
        </View>
      </Pressable>
      <View style={st.tiles}>
        <Tile roomy={roomy} value={String(a.conf)} unit="%" label={a.camera_test ? 'person confidence' : 'confidence'} />
        <Tile roomy={roomy} value={a.camera_test ? '—' : a.dist.toFixed(1)} unit={a.camera_test ? undefined : 'M'} label="distance" />
        <Tile roomy={roomy} value={a.camera_test ? '—' : Math.round(a.bearing) + '°'} label="bearing" />
        <Tile
          roomy={roomy}
          value={pos ? (a.here ? 'Laptop' : a.gps ? 'GPS' : 'Manual') : 'None'}
          label={pos ? a.lat.toFixed(5) + ', ' + a.lon.toFixed(5) : 'no position sent'}
          oneLine={pos}
        />
      </View>
      <Text style={st.note}>
        {pos
          ? a.here
            ? "Position is the station laptop's location" +
              (a.acc != null ? ' (within ' + accText(a.acc) + ')' : '') +
              ", where the test camera is. It is not the runner's measured spot."
            : a.gps
              ? "Position is the drone's GPS when it reported, not the runner's confirmed spot."
              : 'Position was typed in on the drone, not measured.'
          : 'No position was sent with this alert, so it has no pin on the map.'}
      </Text>
      {acts}
    </View>
  );
}

function Tile({ value, unit, label, roomy, oneLine }: { value: string; unit?: string; label: string; roomy: boolean; oneLine?: boolean }) {
  return (
    <View style={[st.tile, { flexBasis: roomy ? '22%' : '45%' }]}>
      <Text style={st.tileB}>
        {value}
        {unit ? <Unit>{unit}</Unit> : null}
      </Text>
      <Text style={st.tileS} numberOfLines={oneLine ? 1 : undefined}>
        {label}
      </Text>
    </View>
  );
}

function Step({
  icon,
  title,
  lines,
  kind,
  demo,
  grow,
  onPress,
}: {
  grow?: boolean;
  icon: IconName;
  title: string;
  lines: string[];
  kind?: 'done' | 'off';
  demo?: boolean;
  onPress?: () => void;
}) {
  const fg = kind === 'done' ? C.done : kind === 'off' ? C.text2 : C.washText;
  const sub = kind === 'done' ? C.doneSub : kind === 'off' ? C.text2 : C.washSub;
  const bg = kind === 'done' ? C.doneWash : kind === 'off' ? C.tile : C.wash;
  const body = (
    <>
      <Icon name={icon} size={20} color={fg} />
      <View style={{ flex: 1 }}>
        <View style={st.stepTitle}>
          <Text style={[st.stepB, { color: fg }]}>{title}</Text>
          {demo ? <Tag>DEMO</Tag> : null}
        </View>
        {lines.map((l) => (
          <Text key={l} style={[st.stepS, { color: sub }]}>
            {l}
          </Text>
        ))}
      </View>
    </>
  );
  if (!onPress) return <View style={[st.step, grow && st.stepGrow, { backgroundColor: bg }]}>{body}</View>;
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={(p) => [st.step, grow && st.stepGrow, { backgroundColor: bg }, pressed(p)]}>
      {body}
    </Pressable>
  );
}

function LinkButton({ children, onPress }: { children: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} hitSlop={4} style={(p) => [st.link, pressed(p)]}>
      <Text style={st.linkT}>{children}</Text>
    </Pressable>
  );
}

function EarlierRow({ a, first, onPick }: { a: Alert; first: boolean; onPick: (key: string) => void }) {
  const d = a.status === 'dismissed';
  const what = d ? 'False alarm' : [a.help ? 'Help called' : '', a.kit ? 'Kit drone sent' : ''].filter(Boolean).join(' · ') || 'Closed, nothing recorded';
  return (
    <Pressable accessibilityRole="button" onPress={() => onPick('a' + a.id)} style={(p) => [st.row, pressed(p)]}>
      {first ? null : <View style={st.rowLine} />}
      <View style={[st.ico, st.icoSm, { backgroundColor: d ? C.fill : C.doneSoft }]}>
        <Icon name={d ? (a.kind === 'X_SIGN' ? 'x' : 'bang') : 'check'} size={18} color={d ? C.pillText : C.done} />
      </View>
      <View style={st.tt}>
        <AlertTitle a={a} size={16} />
        <Text style={st.meta}>
          {a.camera_test ? 'Camera' : 'Drone'} {a.drone} {'·'} runner #{a.track} {'·'} {hms(a.time)} {'·'} {what}
          {hasPos(a) ? '' : ' · No position'}
        </Text>
      </View>
      <Icon name="chev" size={18} color="#9a9aa2" />
    </Pressable>
  );
}

const st = StyleSheet.create({
  head: { paddingHorizontal: 16, gap: 14 },
  headRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, minHeight: 44 },
  stats: { flexDirection: 'row', alignItems: 'stretch', gap: 13, paddingHorizontal: 4, paddingBottom: 12, borderBottomWidth: 1, borderBottomColor: C.hair },
  statsRoomy: { marginLeft: 'auto', paddingHorizontal: 0, paddingBottom: 0, borderBottomWidth: 0 },
  statBar: { width: 1, backgroundColor: 'rgba(255,255,255,0.12)' },
  statB: { color: C.text, fontSize: 19, fontWeight: '600', fontVariant: ['tabular-nums'] },
  statS: { color: C.text2, fontSize: 13 },
  scroll: { flexGrow: 0, flexShrink: 1 },
  list: { paddingHorizontal: 16, paddingTop: 2, gap: 14 },
  clear: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 10, paddingHorizontal: 14, borderRadius: 20, backgroundColor: C.card },
  clearT: { flex: 1, color: C.text3, fontSize: 14 },
  okc: { width: 34, height: 34, borderRadius: 17, backgroundColor: C.doneSoft, alignItems: 'center', justifyContent: 'center' },
  sec: { marginTop: 6, marginBottom: -4, marginLeft: 4, color: C.text, fontSize: 19, fontWeight: '700' },

  card: { backgroundColor: C.card, borderRadius: 20, padding: 12, gap: 12, borderWidth: 2, borderColor: 'transparent' },
  cardSel: { borderColor: C.accent },
  cardHead: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  ico: { width: 38, height: 38, borderRadius: 11, alignItems: 'center', justifyContent: 'center' },
  icoSm: { width: 34, height: 34, borderRadius: 10 },
  tt: { flex: 1, gap: 2 },
  topRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  nm: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', columnGap: 8, rowGap: 2 },
  nmT: { color: C.text, fontWeight: '600' },
  nmN: { color: C.text2, fontWeight: '400' },
  pill: { paddingVertical: 4, paddingHorizontal: 10, borderRadius: 999, backgroundColor: C.fill },
  pillT: { color: C.pillText, fontSize: 12, fontWeight: '700' },
  meta: { color: C.text2, fontSize: 13, fontVariant: ['tabular-nums'] },

  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  tile: { flexGrow: 1, minWidth: 0, backgroundColor: C.tile, borderRadius: 12, paddingVertical: 9, paddingHorizontal: 12 },
  tileB: { color: C.text, fontSize: 17, fontWeight: '600', fontVariant: ['tabular-nums'] },
  tileS: { color: C.text2, fontSize: 12.5, fontVariant: ['tabular-nums'] },
  note: { color: C.text3, fontSize: 13, lineHeight: 18 },

  acts: { flexDirection: 'row', gap: 8 },
  btn: { flex: 1, minHeight: 46, paddingHorizontal: 16, borderRadius: 999, backgroundColor: C.fill, alignItems: 'center', justifyContent: 'center' },
  btnPri: { backgroundColor: C.accent },
  btnSm: { flex: 0, minHeight: 44, paddingHorizontal: 18 },
  btnT: { color: '#fff', fontSize: 15, fontWeight: '600' },
  steps: { gap: 8 },
  stepsRoomy: { flexDirection: 'row' },
  stepGrow: { flex: 1 },
  step: { minHeight: 56, paddingVertical: 8, paddingHorizontal: 14, borderRadius: 16, flexDirection: 'row', alignItems: 'center', gap: 12 },
  stepTitle: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  stepB: { fontSize: 15, fontWeight: '600' },
  stepS: { fontSize: 12.5, lineHeight: 17 },
  foot: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  link: { alignSelf: 'flex-start', minHeight: 44, paddingHorizontal: 6, justifyContent: 'center' },
  linkT: { color: C.washText, fontSize: 14, fontWeight: '600' },

  row: { minHeight: 64, paddingVertical: 10, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 12 },
  rowLine: { position: 'absolute', left: 60, right: 0, top: 0, height: 1, backgroundColor: C.hair },
});
