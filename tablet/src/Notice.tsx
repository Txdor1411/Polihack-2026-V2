import { useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Easing, Pressable, StyleSheet, Text, View } from 'react-native';
import { pressed, Tag } from './bits';
import { Glass } from './Glass';
import { Icon } from './Icon';
import { alertKey, alertName, hasPos, hms, type Alert } from './station';
import { C } from './theme';

// Nota de alerta noua: cat timp panoul de alerte e strans, o alerta noua creste din clopotel ca un card mic de sticla,
// cu aceleasi doua decizii ca in panou. Atinsa, deschide panoul la alerta ei. Dupa NOTICE_MS se strange la loc in
// clopotel; alerta ramane de revazut in panou (numarul galben de pe clopotel).

export const NOTICE_MS = 12000;
const OUT = Easing.bezier(0.16, 1, 0.3, 1); // aceeasi curba ca pastila din bara de file si ca pagina (--ease)
const IN = Easing.bezier(0.5, 0, 0.9, 0.3);

function useReduceMotion() {
  const reduce = useRef(false);
  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled().then((v) => (reduce.current = v));
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', (v) => (reduce.current = v));
    return () => sub.remove();
  }, []);
  return reduce;
}

// Clopotelul tresare o data cand apare o alerta noua.
export function useBellPulse(key: string | null) {
  const scale = useRef(new Animated.Value(1)).current;
  const reduce = useReduceMotion();
  useEffect(() => {
    if (!key || reduce.current) return;
    Animated.sequence([
      Animated.timing(scale, { toValue: 1.16, duration: 150, easing: Easing.out(Easing.quad), useNativeDriver: true }),
      Animated.timing(scale, { toValue: 1, duration: 420, easing: OUT, useNativeDriver: true }),
    ]).start();
  }, [key, scale, reduce]);
  return scale;
}

type Props = {
  a: Alert | null; // alerta de aratat acum; null = nota se strange la loc
  more: number; // cate alte alerte noi mai asteapta
  width: number;
  right: number;
  top: number;
  origin: [number, number]; // punctul din care creste, fata de coltul stanga-sus al notei (centrul clopotelului)
  onOpen: (a: Alert) => void;
  onConfirm: (a: Alert) => void;
  onDismiss: (a: Alert) => void;
};

export function AlertNotice({ a, more, width, right, top, origin, onOpen, onConfirm, onDismiss }: Props) {
  const p = useRef(new Animated.Value(0)).current; // 0 = strans in clopotel, 1 = deschis
  const swap = useRef(new Animated.Value(1)).current; // continutul, cand o alerta ii ia locul alteia
  const reduce = useReduceMotion();
  const [mounted, setMounted] = useState(false);
  const last = useRef<Alert | null>(null); // alerta de pe ecran, si cat se strange nota
  if (a) last.current = a;
  const key = a ? alertKey(a) : null;
  const prev = useRef<string | null>(null);

  const open = !!key;
  useEffect(() => {
    if (open) {
      setMounted(true);
      // un arc amortizat critic: porneste lin din clopotel si se aseaza fara sa treaca de marimea ei
      // (DESIGN.md: nimic nu sare). Pagina are aceeasi curba, scrisa ca linear() in CSS.
      if (reduce.current) p.setValue(1);
      else Animated.spring(p, { toValue: 1, stiffness: 260, damping: 33, mass: 1, useNativeDriver: true }).start();
    } else {
      Animated.timing(p, { toValue: 0, duration: reduce.current ? 0 : 240, easing: IN, useNativeDriver: true }).start(({ finished }) => {
        if (finished) setMounted(false);
      });
    }
  }, [open, p, reduce]);

  useEffect(() => {
    if (key && prev.current && prev.current !== key && !reduce.current) {
      swap.setValue(0);
      Animated.timing(swap, { toValue: 1, duration: 280, easing: OUT, useNativeDriver: true }).start();
    }
    if (key) AccessibilityInfo.announceForAccessibility('New alert: ' + alertName(last.current!) + ' ' + last.current!.id + ', to review.');
    prev.current = key;
  }, [key, swap, reduce]);

  const al = last.current;
  if (!mounted || !al) return null;

  const facts = [
    al.conf + '% ' + (al.camera_test ? 'person confidence' : 'confidence'),
    al.camera_test ? '' : al.dist.toFixed(1) + (hasPos(al) ? ' m from the drone' : ' m away'),
    hasPos(al) ? '' : 'no position',
  ]
    .filter(Boolean)
    .join(' · ');

  return (
    <Animated.View
      style={[
        st.wrap,
        { right, top, width, transformOrigin: [origin[0], origin[1], 0] },
        { transform: [{ scale: p.interpolate({ inputRange: [0, 1], outputRange: [0.02, 1] }) }] },
        { pointerEvents: open ? 'auto' : 'none' },
      ]}>
      <Glass radius={26} style={st.card}>
        {/* textul apare dupa ce forma s-a deschis pe jumatate si dispare primul cand se strange */}
        <Animated.View style={[st.body, { opacity: Animated.multiply(swap, p.interpolate({ inputRange: [0, 0.45, 1], outputRange: [0, 0, 1], extrapolate: 'clamp' })) }]}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={'New alert: ' + alertName(al) + ' ' + al.id + ', to review'}
            accessibilityHint="Opens it in the alerts panel"
            onPress={() => onOpen(al)}
            style={(s) => [st.head, pressed(s)]}>
            <View style={st.ico}>
              <Icon name={al.kind === 'X_SIGN' ? 'x' : 'bang'} size={20} color={C.reviewInk} />
            </View>
            <View style={st.tt}>
              <View style={st.nm}>
                <Text style={st.nmT} numberOfLines={1}>
                  {alertName(al)} <Text style={st.nmN}>#{al.id}</Text>
                </Text>
                {al.sim ? <Tag>SIM</Tag> : null}
                {al.camera_test ? <Tag>Camera test</Tag> : null}
              </View>
              <Text style={st.meta} numberOfLines={1}>
                {al.camera_test ? 'Camera' : 'Drone'} {al.drone} {'·'} runner #{al.track} {'·'} {hms(al.time)}
              </Text>
            </View>
            <Icon name="chev" size={18} color="#9a9aa2" />
          </Pressable>
          <Text style={st.facts} numberOfLines={1}>
            {facts}
          </Text>
          <View style={st.acts}>
            <Pressable accessibilityRole="button" onPress={() => onConfirm(al)} style={(s) => [st.btn, st.btnPri, pressed(s)]}>
              <Text style={[st.btnT, { color: C.accentInk }]}>Confirm</Text>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => onDismiss(al)} style={(s) => [st.btn, pressed(s)]}>
              <Text style={st.btnT}>False Alarm</Text>
            </Pressable>
          </View>
          {more ? (
            <Text style={st.more}>
              {more} more new {more === 1 ? 'alert' : 'alerts'}
            </Text>
          ) : null}
        </Animated.View>
      </Glass>
    </Animated.View>
  );
}

const st = StyleSheet.create({
  wrap: { position: 'absolute' },
  card: { padding: 12 },
  body: { gap: 10 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 44 },
  ico: { width: 38, height: 38, borderRadius: 11, backgroundColor: C.review, alignItems: 'center', justifyContent: 'center' },
  tt: { flex: 1, gap: 2 },
  nm: { flexDirection: 'row', alignItems: 'center', columnGap: 8 },
  nmT: { flexShrink: 1, color: C.text, fontSize: 17, fontWeight: '600' },
  nmN: { color: C.text2, fontWeight: '400' },
  meta: { color: C.text2, fontSize: 13, fontVariant: ['tabular-nums'] },
  facts: { color: C.text3, fontSize: 13, fontVariant: ['tabular-nums'], paddingHorizontal: 2 },
  acts: { flexDirection: 'row', gap: 8 },
  btn: { flex: 1, minHeight: 46, paddingHorizontal: 16, borderRadius: 999, backgroundColor: C.fill, alignItems: 'center', justifyContent: 'center' },
  btnPri: { backgroundColor: C.accent },
  btnT: { color: '#fff', fontSize: 15, fontWeight: '600' },
  more: { color: C.text2, fontSize: 13, textAlign: 'center' },
});
