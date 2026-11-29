import * as Haptics from "expo-haptics";
import React from "react";
import { Text, View } from "react-native";
import Animated, { FadeInDown } from "react-native-reanimated";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import type { Dose } from "@/src/api";
import { Button } from "@/src/components/Button";
import { strings } from "@/src/i18n";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

type Props = { dose: Dose; lang: string | null; index: number; busy: boolean; onMark: (status: "taken" | "skipped") => void };

export function DoseCard({ dose, lang, index, busy, onMark }: Props) {
  const styles = useStyles();
  const { colors } = useTheme();
  const t = strings(lang);
  const done = dose.status !== "pending";
  const tid = `${dose.slot}-${index}`;
  return (
    <Animated.View entering={FadeInDown.delay(index * 60)} style={[styles.card, done && styles.cardDone]} testID={`dose-card-${tid}`}>
      <View style={styles.top}>
        <View style={styles.flex}>
          <Text style={styles.name} testID={`dose-name-${tid}`}>{dose.medicine_name}</Text>
          <Text style={styles.meta}>{dose.dosage} · {dose.time}{dose.food_instruction ? ` · ${dose.food_instruction}` : ""}</Text>
        </View>
        <View style={[styles.stock, dose.stock_quantity <= 5 && styles.stockLow]}>
          <Text style={[styles.stockText, dose.stock_quantity <= 5 && styles.stockLowText]} testID={`dose-stock-${tid}`}>
            {dose.stock_quantity} {t.tabletsLeft}
          </Text>
        </View>
      </View>
      {done ? (
        <View style={[styles.status, dose.status === "taken" ? styles.statusTaken : styles.statusSkipped]} testID={`dose-status-${tid}`}>
          <Ionicons name={dose.status === "taken" ? "checkmark-circle" : "remove-circle"} size={24}
            color={dose.status === "taken" ? colors.success : colors.muted} />
          <Text style={styles.statusText}>{dose.status === "taken" ? t.taken : t.skipped}</Text>
          <Text style={styles.undo} onPress={() => onMark(dose.status === "taken" ? "skipped" : "taken")}
            testID={`dose-change-${tid}`} suppressHighlighting>
            {dose.status === "taken" ? t.skip : t.taken}?
          </Text>
        </View>
      ) : (
        <View style={styles.actions}>
          <Button testID={`dose-skip-${tid}`} label={t.skip} variant="outline" onPress={() => onMark("skipped")}
            disabled={busy} style={styles.flex} />
          <Button testID={`dose-taken-${tid}`} label={t.taken} variant="secondary" icon="checkmark" loading={busy}
            onPress={() => {
              Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(() => {});
              onMark("taken");
            }} style={styles.flex2} />
        </View>
      )}
    </Animated.View>
  );
}

const useStyles = makeStyles((c) => ({
  card: { backgroundColor: c.surfaceSecondary, borderRadius: radius.lg, padding: spacing.md, gap: spacing.md,
    borderWidth: 1, borderColor: c.border, shadowColor: c.shadow, shadowOpacity: 0.05, shadowRadius: 8,
    shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  cardDone: { backgroundColor: c.surfaceTertiary },
  top: { flexDirection: "row", gap: spacing.sm, alignItems: "flex-start" },
  flex: { flex: 1 },
  flex2: { flex: 2 },
  name: { fontSize: font.xl, fontWeight: "800", color: c.onSurface },
  meta: { fontSize: font.base, color: c.muted, marginTop: 4 },
  stock: { backgroundColor: c.brandTertiary, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 6 },
  stockLow: { backgroundColor: c.errorSoft },
  stockText: { color: c.onBrandTertiary, fontWeight: "700", fontSize: font.sm },
  stockLowText: { color: c.error },
  actions: { flexDirection: "row", gap: spacing.md },
  status: { flexDirection: "row", alignItems: "center", gap: spacing.xs, padding: spacing.sm, borderRadius: radius.md },
  statusTaken: { backgroundColor: c.successSoft },
  statusSkipped: { backgroundColor: c.surfaceSecondary },
  statusText: { flex: 1, fontSize: font.lg, fontWeight: "700", color: c.onSurface },
  undo: { fontSize: font.base, color: c.brandPrimary, fontWeight: "700", paddingHorizontal: spacing.sm, minHeight: 44, lineHeight: 44 },
}));
