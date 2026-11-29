import React from "react";
import { Text, View } from "react-native";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import { useHealth } from "@/src/hooks/useSnapshot";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

/** Visible label whenever any AI integration is running in mock mode. */
export function ModeBanner({ only }: { only?: "sarvam" | "gemini" }) {
  const { data } = useHealth();
  const styles = useStyles();
  const { colors } = useTheme();
  if (!data) return null;
  const mocks = (["sarvam", "gemini"] as const).filter((k) => data.integrations[k] === "mock" && (!only || only === k));
  if (!mocks.length) return null;
  const names = mocks.map((m) => (m === "sarvam" ? "Sarvam (reading, speech, voice)" : "Gemini (answers)"));
  return (
    <View style={styles.box} testID="mock-mode-banner">
      <Ionicons name="flask" size={20} color={colors.onWarning} />
      <Text style={styles.text}>
        MOCK MODE: {names.join(" + ")} not connected. Results are samples, not real AI.
      </Text>
    </View>
  );
}

export function OfflineBanner({ label, since }: { label: string; since?: string }) {
  const styles = useStyles();
  const { colors } = useTheme();
  return (
    <View style={[styles.box, styles.offline]} testID="offline-banner">
      <Ionicons name="cloud-offline" size={20} color={colors.onSurfaceInverse} />
      <Text style={[styles.text, styles.offlineText]}>
        {label}{since ? ` · ${new Date(since).toLocaleString()}` : ""}
      </Text>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  box: { flexDirection: "row", gap: spacing.xs, alignItems: "center", backgroundColor: c.warning, borderRadius: radius.md,
    paddingVertical: spacing.xs, paddingHorizontal: spacing.sm },
  text: { flex: 1, color: c.onWarning, fontSize: font.sm, fontWeight: "700" },
  offline: { backgroundColor: c.surfaceInverse },
  offlineText: { color: c.onSurfaceInverse },
}));
