import type { ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View, type StyleProp, type TextStyle, type ViewStyle } from 'react-native';
import { Icon, type IconName } from './Icon';
import { C } from './theme';

// Piese mici folosite de ambele panouri. Toate sunt pline (nu sticla): sticla e doar panoul din spatele lor.

export const pressed = ({ pressed: p }: { pressed: boolean }) => (p ? { opacity: 0.62 } : null);

export function Tag({ children }: { children: string }) {
  return (
    <View style={s.tag}>
      <Text style={s.tagT}>{children}</Text>
    </View>
  );
}

const HAIR = String.fromCharCode(0x200a); // spatiu foarte ingust intre numar si unitate

// Unitatea de masura lipita de numar: "50%", "4.0 M".
export function Unit({ children, style }: { children: string; style?: StyleProp<TextStyle> }) {
  return <Text style={[s.unit, style]}>{HAIR + children}</Text>;
}

export function Title({ children }: { children: string }) {
  return (
    <Text style={s.title} accessibilityRole="header">
      {children}
    </Text>
  );
}

export function CircleButton({ icon, label, onPress }: { icon: IconName; label: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} hitSlop={4} style={(st) => [s.circle, pressed(st)]}>
      <Icon name={icon} size={18} />
    </Pressable>
  );
}

export function Group({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View style={[s.group, style]}>{children}</View>;
}

export function Empty({ icon, title, text, soft }: { icon?: IconName; title: string; text: string; soft?: boolean }) {
  return (
    <View style={[s.empty, soft && s.emptySoft]}>
      {icon ? (
        <View style={s.idle}>
          <Icon name={icon} size={22} color={C.text2} />
        </View>
      ) : null}
      <Text style={[s.emptyT, soft && { fontSize: 16 }]}>{title}</Text>
      <Text style={[s.emptyP, !soft && { textAlign: 'center', maxWidth: 270 }]}>{text}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  tag: { paddingVertical: 2, paddingHorizontal: 7, borderRadius: 999, backgroundColor: C.fill },
  tagT: { color: C.pillText, fontSize: 11, fontWeight: '700', letterSpacing: 0.4 },
  unit: { fontSize: 11, fontWeight: '700', letterSpacing: 0.4 },
  title: { flexShrink: 1, marginLeft: 4, color: C.text, fontSize: 22, fontWeight: '700', letterSpacing: -0.2 },
  circle: { width: 44, height: 44, borderRadius: 22, backgroundColor: C.fill, alignItems: 'center', justifyContent: 'center' },
  group: { backgroundColor: C.card, borderRadius: 20, overflow: 'hidden' },
  empty: { backgroundColor: C.card, borderRadius: 20, paddingVertical: 28, paddingHorizontal: 20, alignItems: 'center', gap: 8 },
  emptySoft: { alignItems: 'flex-start', paddingVertical: 18, gap: 4 },
  idle: { width: 44, height: 44, borderRadius: 22, backgroundColor: C.tile, alignItems: 'center', justifyContent: 'center' },
  emptyT: { color: C.text, fontSize: 17, fontWeight: '600' },
  emptyP: { color: C.text2, fontSize: 14, lineHeight: 19 },
});
