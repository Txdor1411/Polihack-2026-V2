import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants from 'expo-constants';
import { StatusBar } from 'expo-status-bar';
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Animated, KeyboardAvoidingView, Linking, Pressable, StyleSheet, Text, TextInput, useWindowDimensions, View, type StyleProp, type ViewProps, type ViewStyle } from 'react-native';
import { SafeAreaProvider, useSafeAreaInsets } from 'react-native-safe-area-context';
import { WebView, type WebViewMessageEvent } from 'react-native-webview';
import { AlertsPanel, type Actions } from './src/Alerts';
import { pressed } from './src/bits';
import { MapControls, RoundButton, TAB_H, TabBar, type Tab } from './src/Chrome';
import { FleetPanel } from './src/Fleet';
import { Glass } from './src/Glass';
import { Icon } from './src/Icon';
import { AlertNotice, NOTICE_MS, useBellPulse } from './src/Notice';
import { alertKey, cleanAddress, looksLikeStation, type Alert, type MapInfo, type StationState } from './src/station';
import { C, CTL, GAP, MID, WIDE } from './src/theme';

// Aplicatia de tableta a statiei de baza. Harta e pagina statiei (base_station.py), incarcata intr-un WebView in modul
// "doar harta" (?embed=1). Panourile, bara de file si butoanele hartii sunt native, din Liquid Glass-ul sistemului.
// Aplicatia citeste aceleasi date (GET /api/state, o data pe secunda) si apasa aceleasi butoane (POST /api/alert).

const SAVED = 'station';

// Statia ruleaza pe acelasi laptop care serveste aplicatia in Expo Go, pe portul 8000.
function guessStation() {
  const uri = Constants.expoConfig?.hostUri || '';
  const host = uri.replace(/^[a-z]+:\/\//i, '').split('/')[0].replace(/:\d+$/, '');
  if (!host || /\.exp\.direct$|ngrok|\.expo\.dev$/.test(host)) return '';
  return 'http://' + host + ':8000';
}

async function getState(base: string): Promise<StationState> {
  const ctl = new AbortController();
  const stop = setTimeout(() => ctl.abort(), 2500);
  try {
    const j = await (await fetch(base + '/api/state', { signal: ctl.signal })).json();
    if (!looksLikeStation(j)) throw new Error('not a station');
    return j;
  } finally {
    clearTimeout(stop);
  }
}

const clamp = (lo: number, v: number, hi: number) => Math.max(lo, Math.min(v, hi));

export default function App() {
  return (
    <SafeAreaProvider>
      <StatusBar style="light" />
      <Station />
    </SafeAreaProvider>
  );
}

function Station() {
  const { width: W, height: H } = useWindowDimensions();
  const ins = useSafeAreaInsets();

  // ---- adresa statiei
  const [station, setStation] = useState('');
  const [ready, setReady] = useState(false);
  const cands = useRef<string[]>([]);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState('');
  const [bad, setBad] = useState(false);
  useEffect(() => {
    AsyncStorage.getItem(SAVED)
      .catch(() => null)
      .then((saved) => {
        const list = [saved || '', guessStation()].filter((a, i, all) => a && all.indexOf(a) === i);
        cands.current = list;
        setStation(list[0] || '');
        setDraft((list[0] || '').replace(/^http:\/\//, ''));
        setReady(true);
      });
  }, []);

  // ---- datele statiei: aceeasi intrebare ca pagina, o data pe secunda
  const [s, setS] = useState<StationState | null>(null);
  const [linkOk, setLinkOk] = useState(false);
  const [everOk, setEverOk] = useState(false);
  const everRef = useRef(false);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (!station) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const loop = async () => {
      try {
        const j = await getState(station);
        if (!alive) return;
        setS(j);
        setLinkOk(true);
        if (!everRef.current) {
          everRef.current = true;
          setEverOk(true);
        }
      } catch {
        if (!alive) return;
        setLinkOk(false);
        setTries((n) => n + 1);
        // inainte de prima legatura incercam pe rand adresa salvata si cea a laptopului care serveste aplicatia
        const list = cands.current;
        if (!everRef.current && list.length > 1) {
          const next = list[(list.indexOf(station) + 1) % list.length];
          if (next !== station) {
            setStation(next);
            return;
          }
        }
      }
      timer = setTimeout(loop, 1000);
    };
    loop();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [station]);

  const connect = () => {
    const a = cleanAddress(draft);
    if (!a) {
      setBad(true);
      return;
    }
    setBad(false);
    setEditing(false);
    AsyncStorage.setItem(SAVED, a).catch(() => {});
    if (a === station && everRef.current) return;
    cands.current = [a];
    everRef.current = false;
    setEverOk(false);
    setTries(0);
    setS(null);
    setInfo(null);
    setWebReady(0);
    setStation(a);
  };

  // ---- harta (WebView) si puntea cu pagina
  const web = useRef<WebView<{}>>(null);
  const [webReady, setWebReady] = useState(0);
  const [info, setInfo] = useState<MapInfo | null>(null);
  const js = useCallback((code: string) => {
    web.current?.injectJavaScript('try{' + code + '}catch(e){};true;');
  }, []);

  // ---- ce e ales si ce panouri sunt deschise
  const [selected, setSelected] = useState<string | null>(null);
  const selRef = useRef<string | null>(null);
  const [reveal, setReveal] = useState<{ key: string; n: number } | null>(null);
  const [tab, setTab] = useState<Tab>('alerts');
  const [alertsOpen, setAlertsOpen] = useState(true);
  const [alertsHeight, setAlertsHeight] = useState(0);
  const [fleetPref, setFleetPref] = useState<boolean | null>(null); // null = cum cere latimea ferestrei
  const [menuOpen, setMenuOpen] = useState(false);

  const select = (key: string | null) => {
    selRef.current = key;
    setSelected(key);
  };
  // apasare pe un card: evidentiaza markerul si duce harta la el
  const pickCard = useCallback(
    (key: string) => {
      const next = selRef.current === key ? null : key;
      select(next);
      js('station.select(' + JSON.stringify(next) + ',true)');
    },
    [js],
  );
  const onMessage = (e: WebViewMessageEvent) => {
    let m: any;
    try {
      m = JSON.parse(e.nativeEvent.data);
    } catch {
      return;
    }
    if (m && m.type === 'map') setInfo(m as MapInfo);
    else if (m && m.type === 'pick') {
      // apasare pe un marker: evidentiaza cardul si deschide panoul lui
      const key: string | null = typeof m.key === 'string' ? m.key : null;
      select(key);
      if (!key) return;
      if (key[0] === 'a') {
        setAlertsOpen(true);
        setTab('alerts');
      } else {
        setFleetPref(true);
        setTab('fleet');
      }
      setReveal({ key, n: Date.now() });
    }
  };

  const post = useCallback(
    async (path: string) => {
      try {
        await fetch(station + path, { method: 'POST' });
      } catch {}
      js('tick()');
      try {
        setS(await getState(station));
      } catch {}
    },
    [station, js],
  );
  const actions = useMemo<Actions>(
    () => ({
      act: (id, action, drone) => post('/api/alert?id=' + id + '&action=' + action + (drone === undefined ? '' : '&drone=' + drone)),
    }),
    [post],
  );

  // ---- asezarea: aceleasi praguri de latime ca pagina
  const wide = W >= WIDE;
  const mid = wide && W < MID;
  const fleetOpen = wide && (fleetPref ?? !mid);
  const alertsShown = wide && alertsOpen;
  const top = ins.top + GAP;
  const L = ins.left + GAP;
  const R = ins.right + GAP;
  const fleetW = clamp(248, Math.round(W * 0.22), 300);
  const alertsW = 392;
  const bottom = Math.max(ins.bottom, 8) + (wide ? GAP : 8);
  const stageL = fleetOpen ? L + fleetW + GAP : L;
  const stageR = alertsShown ? R + alertsW + GAP : R;
  const sheetTop = Math.round(H * 0.44);
  const tabBottom = W <= 600 ? bottom + 64 : bottom;
  const sheetGap = tabBottom + TAB_H + 10; // panoul de jos se opreste deasupra barei de file
  const sheetW = W - ins.left - ins.right - 16;
  const showSheet = !wide && tab !== 'map';
  const alertBottom = alertsShown && alertsHeight > 0 ? top + alertsHeight : 0;

  // Spunem paginii cat loc liber are harta: acolo isi aseaza notele, scara si video si tot acolo incadreaza traseul.
  const emb = wide
    ? { t: top, r: stageR, b: bottom, l: stageL, pad: 0, notes: fleetOpen ? 0 : CTL + GAP }
    : showSheet
      ? { t: top, r: R, b: H - sheetTop + GAP, l: L, pad: Math.max(0, H - sheetTop + GAP - 42), notes: 0 }
      : { t: top, r: R, b: tabBottom + TAB_H + GAP, l: L, pad: 0, notes: 0 };
  useEffect(() => {
    if (!webReady) return;
    js('station.insets(' + [emb.t, emb.r, emb.b, emb.l, emb.pad, emb.notes, alertBottom, R].map(Math.round).join(',') + ')');
  }, [webReady, emb.t, emb.r, emb.b, emb.l, emb.pad, emb.notes, alertBottom, R, js]);
  useEffect(() => {
    if (webReady) js('station.select(' + JSON.stringify(selRef.current) + ',false)');
  }, [webReady, js]);

  // ---- alerta noua: cat timp panoul de alerte nu se vede, iese ca nota din clopotel (src/Notice.tsx)
  const alertsVisible = wide ? alertsShown : tab === 'alerts';
  const known = useRef<Set<string> | null>(null); // alertele vazute deja; cele gasite la pornire nu sunt "noi"
  const [queue, setQueue] = useState<string[]>([]); // alertele noi care asteapta sa fie aratate, cea mai veche prima
  useEffect(() => {
    known.current = null;
    setQueue([]);
  }, [station]);
  useEffect(() => {
    if (!s) return;
    const first = !known.current;
    const seen = known.current || (known.current = new Set<string>());
    const fresh = s.alerts.filter((a) => !seen.has(alertKey(a)));
    fresh.forEach((a) => seen.add(alertKey(a)));
    const waiting = new Set(s.alerts.filter((a) => a.status === 'review').map(alertKey));
    const add =
      first || alertsVisible
        ? []
        : fresh
            .filter((a) => a.status === 'review')
            .sort((x, y) => x.time - y.time || x.id - y.id)
            .map(alertKey);
    setQueue((q) => {
      const next = alertsVisible ? [] : [...q.filter((k) => waiting.has(k)), ...add];
      return next.length === q.length && next.every((k, i) => k === q[i]) ? q : next;
    });
  }, [s, alertsVisible]);
  const notice = useMemo(() => (s && queue.length ? s.alerts.find((a) => alertKey(a) === queue[0]) || null : null), [s, queue]);
  const noticeKey = notice ? alertKey(notice) : null;
  const drop = useCallback((a: Alert) => setQueue((q) => q.filter((k) => k !== alertKey(a))), []);
  useEffect(() => {
    if (!noticeKey) return;
    const t = setTimeout(() => setQueue((q) => q.filter((k) => k !== noticeKey)), NOTICE_MS);
    return () => clearTimeout(t);
  }, [noticeKey]);
  const bell = useBellPulse(wide ? noticeKey : null);
  const noticeW = Math.min(344, W - L - R - CTL - GAP);
  const openNotice = (a: Alert) => {
    const key = 'a' + a.id;
    select(key);
    js('station.select(' + JSON.stringify(key) + ',true)');
    if (wide) setAlertsOpen(true);
    else setTab('alerts');
    setReveal({ key, n: Date.now() });
  };

  const review = s ? s.alerts.filter((a) => a.status === 'review').length : 0;
  const kitSpeed = info && info.kitSpeed > 0 ? info.kitSpeed : null;

  const alerts = s ? (
    <AlertsPanel
      s={s}
      linkOk={linkOk}
      selected={selected}
      kitSpeed={kitSpeed}
      roomy={!wide && sheetW >= 560}
      reveal={reveal && reveal.key[0] === 'a' ? reveal : null}
      bottomPad={16}
      onPick={pickCard}
      onCollapse={wide ? () => setAlertsOpen(false) : undefined}
      actions={actions}
    />
  ) : null;
  const fleet = s ? (
    <FleetPanel
      s={s}
      selected={selected}
      legend={info ? info.legend : null}
      station={station}
      reveal={reveal && reveal.key[0] === 'd' ? reveal : null}
      bottomPad={16}
      onPick={pickCard}
      onCollapse={wide ? () => setFleetPref(false) : undefined}
      onChangeStation={() => {
        setDraft(station.replace(/^http:\/\//, ''));
        setBad(false);
        setEditing(true);
      }}
    />
  ) : null;

  const host = station.replace(/^https?:\/\//, '');
  const askAddress = ready && (!everOk || editing);

  return (
    <View style={st.root}>
      {everOk && station ? (
        <WebView<{}>
          key={station}
          ref={web}
          source={{ uri: station + '/?embed=1' }}
          style={st.web}
          containerStyle={st.web}
          originWhitelist={['*']}
          onMessage={onMessage}
          onLoadStart={() => { setInfo(null); setWebReady(0); select(null); }}
          onLoadEnd={() => setWebReady((n) => n + 1)}
          onContentProcessDidTerminate={() => web.current?.reload()}
          // linkurile din atribuirea hartii se deschid in Safari, nu peste harta
          onShouldStartLoadWithRequest={(req) => {
            if (req.url.startsWith(station) || req.url.startsWith('about:')) return true;
            if (req.navigationType === 'click') Linking.openURL(req.url).catch(() => {});
            return false;
          }}
          renderError={() => <View style={[StyleSheet.absoluteFill, { backgroundColor: C.bg }]} />}
          allowsInlineMediaPlayback
          mediaPlaybackRequiresUserAction={false}
          bounces={false}
          scrollEnabled={false}
          overScrollMode="never"
          contentInsetAdjustmentBehavior="never"
          automaticallyAdjustContentInsets={false}
          allowsLinkPreview={false}
          setSupportMultipleWindows={false}
          textInteractionEnabled={false}
        />
      ) : null}

      {everOk && s && (info ? !info.loading : webReady > 0) ? (
        <View style={[StyleSheet.absoluteFill, st.over]}>
          {wide ? (
            <>
              {fleetOpen ? <Sheet style={{ left: L, top, width: fleetW, maxHeight: H - top - bottom - 78 }}>{fleet}</Sheet> : null}
              {alertsShown ? (
                <Sheet style={{ right: R, top, width: alertsW, maxHeight: H - top - bottom }}
                  onLayout={(e) => setAlertsHeight(e.nativeEvent.layout.height)}>
                  {alerts}
                </Sheet>
              ) : null}
            </>
          ) : showSheet ? (
            <Sheet fixed style={{ left: ins.left + 8, right: ins.right + 8, top: sheetTop, bottom: sheetGap }}>
              {tab === 'alerts' ? alerts : fleet}
            </Sheet>
          ) : null}

          {menuOpen ? <Pressable accessibilityLabel="Close the map style menu" onPress={() => setMenuOpen(false)} style={StyleSheet.absoluteFill} /> : null}

          <AlertNotice
            a={alertsVisible ? null : notice}
            more={Math.max(0, queue.length - 1)}
            width={noticeW}
            right={stageR + CTL + GAP}
            top={top}
            origin={wide ? [noticeW + GAP + CTL / 2, CTL / 2] : [noticeW, 0]}
            onOpen={openNotice}
            onConfirm={(a) => {
              drop(a);
              actions.act(a.id, 'confirm');
            }}
            onDismiss={(a) => {
              drop(a);
              actions.act(a.id, 'dismiss');
            }}
          />

          {wide && !fleetOpen ? (
            <View style={{ position: 'absolute', left: stageL, top }}>
              <RoundButton label="Open fleet panel" onPress={() => setFleetPref(true)}>
                <Icon name="drone" size={20} />
              </RoundButton>
            </View>
          ) : null}
          <View style={{ position: 'absolute', right: stageR, top, alignItems: 'center', gap: GAP }}>
            {wide && !alertsShown ? (
              <Animated.View style={{ transform: [{ scale: bell }] }}>
                <RoundButton label={'Open alerts panel' + (review ? ', ' + review + ' to review' : '')} badge={review} onPress={() => setAlertsOpen(true)}>
                  <Icon name="bell" size={20} />
                </RoundButton>
              </Animated.View>
            ) : null}
            <MapControls
              info={info}
              menuOpen={menuOpen}
              onMenu={setMenuOpen}
              onBase={(b) => {
                setMenuOpen(false);
                js('station.base(' + JSON.stringify(b) + ')');
              }}
              on3d={(on) => js('station.d3(' + (on ? 'true' : 'false') + ')')}
              onFit={() => js('station.fit()')}
              onNorth={() => js('station.north()')}
            />
          </View>

          {wide ? null : (
            <View style={[st.tabsWrap, { bottom: tabBottom }]}>
              <TabBar tab={tab} onTab={setTab} review={review} width={W - ins.left - ins.right} />
            </View>
          )}
        </View>
      ) : null}

      {askAddress ? (
        <KeyboardAvoidingView behavior="padding" style={[StyleSheet.absoluteFill, st.ask, editing && st.askDim]}>
          <Glass radius={28} style={st.askCard}>
            <View style={st.askIco}>
              <Icon name={editing || (!tries && station) ? 'drone' : 'nolink'} size={22} color={editing || (!tries && station) ? C.text2 : C.warn} />
            </View>
            <Text style={st.askT} accessibilityRole="header">
              {editing ? 'Station Address' : !station ? 'Station Address Needed' : tries ? 'Station Not Found' : 'Looking for the Station'}
            </Text>
            <Text style={st.askP}>
              {editing
                ? 'The laptop that runs base_station.py, on the same Wi-Fi as this tablet.'
                : !station
                  ? 'Enter the address of the laptop that runs base_station.py. Both must be on the same Wi-Fi.'
                  : tries
                    ? 'Nothing answered at ' + host + '. Start base_station.py on the laptop and keep this tablet on the same Wi-Fi. Trying again every second.'
                    : 'Trying ' + host}
            </Text>
            {editing || !station || tries ? (
              <>
                <TextInput
                  value={draft}
                  onChangeText={(t) => {
                    setDraft(t);
                    setBad(false);
                  }}
                  onSubmitEditing={connect}
                  placeholder="192.168.1.23:8000"
                  placeholderTextColor={C.muted}
                  accessibilityLabel="Station address"
                  autoCapitalize="none"
                  autoCorrect={false}
                  keyboardType="url"
                  returnKeyType="go"
                  selectionColor={C.accent}
                  style={[st.input, bad && { borderColor: C.warn }]}
                />
                {bad ? <Text style={st.askBad}>That is not an address. Example: 192.168.1.23:8000</Text> : null}
                <View style={st.askActs}>
                  {editing ? (
                    <Pressable accessibilityRole="button" onPress={() => setEditing(false)} style={(p) => [st.btn, pressed(p)]}>
                      <Text style={st.btnT}>Cancel</Text>
                    </Pressable>
                  ) : null}
                  <Pressable accessibilityRole="button" onPress={connect} style={(p) => [st.btn, st.btnPri, pressed(p)]}>
                    <Text style={[st.btnT, { color: C.accentInk }]}>Connect</Text>
                  </Pressable>
                </View>
              </>
            ) : null}
          </Glass>
        </KeyboardAvoidingView>
      ) : null}
    </View>
  );
}

// Un panou de sticla. Pe ecran lat se strange dupa continut (pana la inaltimea ferestrei); jos, pe ecran ingust, e fix.
function Sheet({ style, fixed, children, onLayout }: { style: StyleProp<ViewStyle>; fixed?: boolean; children: ReactNode; onLayout?: ViewProps['onLayout'] }) {
  return (
    <Glass radius={28} style={[st.sheet, style]} onLayout={onLayout}>
      <View style={[st.sheetIn, fixed ? { flex: 1 } : { flexShrink: 1 }]}>{children}</View>
    </Glass>
  );
}

const st = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg },
  web: { position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, backgroundColor: C.bg },
  over: { pointerEvents: 'box-none' },
  sheet: { position: 'absolute' },
  sheetIn: { borderRadius: 28, overflow: 'hidden', paddingTop: 16, gap: 14 },
  tabsWrap: { position: 'absolute', left: 0, right: 0, alignItems: 'center', pointerEvents: 'box-none' },

  ask: { alignItems: 'center', justifyContent: 'center', padding: 20 },
  askDim: { backgroundColor: 'rgba(0,0,0,0.45)' },
  askCard: { width: '100%', maxWidth: 420, padding: 22, gap: 10 },
  askIco: { width: 44, height: 44, borderRadius: 22, backgroundColor: C.tile, alignItems: 'center', justifyContent: 'center', marginBottom: 4 },
  askT: { color: C.text, fontSize: 22, fontWeight: '700', letterSpacing: -0.2 },
  askP: { color: C.text2, fontSize: 15, lineHeight: 21 },
  askBad: { color: C.warn, fontSize: 13 },
  input: {
    marginTop: 8,
    minHeight: 48,
    paddingHorizontal: 16,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: C.rim,
    backgroundColor: C.card,
    color: C.text,
    fontSize: 17,
  },
  askActs: { flexDirection: 'row', gap: 8, marginTop: 6 },
  btn: { flex: 1, minHeight: 46, paddingHorizontal: 16, borderRadius: 999, backgroundColor: C.fill, alignItems: 'center', justifyContent: 'center' },
  btnPri: { backgroundColor: C.accent },
  btnT: { color: '#fff', fontSize: 15, fontWeight: '600' },
});
