import * as Haptics from "expo-haptics";
import React from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View, ViewStyle } from "react-native";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

type Variant = "primary" | "secondary" | "outline" | "ghost" | "danger";

type Props = {
  label: string;
  onPress: () => void;
  variant?: Variant;
  icon?: string;
  loading?: boolean;
  disabled?: boolean;
  testID: string;
  style?: ViewStyle;
  compact?: boolean;
};

export function Button({ label, onPress, variant = "primary", icon, loading, disabled, testID, style, compact }: Props) {
  const styles = useStyles();
  const { colors } = useTheme();
  const bg = { primary: colors.brandPrimary, secondary: colors.brandSecondary, outline: colors.surfaceSecondary,
    ghost: "transparent", danger: colors.error }[variant];
  const fg = { primary: colors.onBrandPrimary, secondary: colors.onBrandSecondary, outline: colors.onSurface,
    ghost: colors.brandPrimary, danger: colors.onError }[variant];
  const off = disabled || loading;
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={label}
      disabled={off}
      hitSlop={8}
      onPress={() => {
        Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
        onPress();
      }}
      style={({ pressed }) => [
        styles.base,
        compact && styles.compact,
        { backgroundColor: bg, opacity: off ? 0.45 : pressed ? 0.85 : 1, transform: [{ scale: pressed ? 0.98 : 1 }] },
        variant === "outline" && styles.outline,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={fg} />
      ) : (
        <View style={styles.row}>
          {icon ? <Ionicons name={icon as any} size={22} color={fg} /> : null}
          <Text style={[styles.label, { color: fg }]} numberOfLines={2}>{label}</Text>
        </View>
      )}
    </Pressable>
  );
}

const useStyles = makeStyles((c) => ({
  base: { minHeight: 56, borderRadius: radius.md, paddingHorizontal: spacing.lg, alignItems: "center", justifyContent: "center" },
  compact: { minHeight: 48, paddingHorizontal: spacing.md },
  outline: { borderWidth: 1.5, borderColor: c.borderStrong },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.xs },
  label: { fontSize: font.lg, fontWeight: "700", textAlign: "center" },
}));

export const sharedStyles = StyleSheet.create({ flex: { flex: 1 } });
