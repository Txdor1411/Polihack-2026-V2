import { GlassView, isLiquidGlassAvailable } from 'expo-glass-effect';
import type { ReactNode } from 'react';
import { StyleSheet, View, type StyleProp, type ViewProps, type ViewStyle } from 'react-native';
import { C } from './theme';

// Liquid Glass-ul sistemului (iPadOS / iOS 26 sau mai nou). Pe orice altceva, aceleasi forme, opace.
export const HAS_GLASS = (() => {
  try {
    return isLiquidGlassAvailable();
  } catch {
    return false;
  }
})();

type Props = {
  // panel = suprafata cu text (mai densa, ca textul sa ramana lizibil peste harta); control = buton rotund peste harta
  kind?: 'panel' | 'control';
  radius: number;
  style?: StyleProp<ViewStyle>;
  children?: ReactNode;
} & Omit<ViewProps, 'style' | 'children'>;

// Sticla se pune doar pe straturile care plutesc peste harta. Ce sta in ele (carduri, butoane) ramane plin.
export function Glass({ kind = 'panel', radius, style, children, ...rest }: Props) {
  if (!HAS_GLASS) {
    return (
      <View {...rest} style={[kind === 'panel' ? styles.solidPanel : styles.solidCtl, { borderRadius: radius }, style]}>
        {children}
      </View>
    );
  }
  return (
    <GlassView
      {...rest}
      glassEffectStyle="regular"
      colorScheme="dark"
      tintColor={kind === 'panel' ? 'rgba(22,23,27,0.5)' : 'rgba(40,41,47,0.28)'}
      isInteractive={kind === 'control'}
      style={[{ borderRadius: radius }, style]}>
      {children}
    </GlassView>
  );
}

const styles = StyleSheet.create({
  solidPanel: { backgroundColor: C.solidPanel, borderWidth: StyleSheet.hairlineWidth, borderColor: C.rim },
  solidCtl: { backgroundColor: C.solidCtl, borderWidth: StyleSheet.hairlineWidth, borderColor: C.rim },
});
