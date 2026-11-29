import { useRouter } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import { useAuth } from "@/src/auth";
import { ModeBanner, OfflineBanner } from "@/src/components/Banners";
import { Button } from "@/src/components/Button";
import { DoseCard } from "@/src/components/DoseCard";
import { usesNativeTabs } from "@/src/config";
import { useMarkDose } from "@/src/hooks/useMarkDose";
import { useSnapshot } from "@/src/hooks/useSnapshot";
import { SLOTS, strings } from "@/src/i18n";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

export default function TodayScreen() {
  const { language, profile } = useAuth();
  const t = strings(language);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const bottomChrome = usesNativeTabs ? insets.bottom : 0;
  const styles = useStyles();
  const { colors } = useTheme();
  const snap = useSnapshot();
  const mark = useMarkDose();
  const [busyId, setBusyId] = useState<string | null>(null);
  const doses = snap.data?.today.doses ?? [];
  const done = doses.filter((d) => d.status === "taken").length;

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <View style={styles.flex}>
          <Text style={styles.hello} testID="today-greeting">{t.hello}, {profile?.name?.split(" ")[0] ?? ""}</Text>
          <Text style={styles.date}>{new Date().toLocaleDateString(`${language ?? "en"}-IN`, { weekday: "long", day: "numeric", month: "long" })}</Text>
        </View>
        <Pressable testID="today-mic-button" onPress={() => router.push("/(tabs)/assistant")} style={styles.mic}
          accessibilityLabel={t.assistant} hitSlop={8}>
          <Ionicons name="mic" size={30} color={colors.onBrandPrimary} />
        </Pressable>
      </View>
      <ScrollView
        contentContainerStyle={[styles.content, { paddingBottom: bottomChrome + spacing.lg }]}
        refreshControl={<RefreshControl refreshing={snap.isRefetching} onRefresh={() => { snap.refetch(); }} tintColor={colors.brandPrimary} />}
      >
        <ModeBanner />
        {snap.isOffline ? <OfflineBanner label={t.offline} since={snap.offlineSince} /> : null}
        {doses.length ? (
          <View style={styles.progress} testID="today-progress">
            <Text style={styles.progressNum}>{done}/{doses.length}</Text>
            <Text style={styles.progressText}>{t.dosesDone}</Text>
          </View>
        ) : null}

        {snap.isLoading ? (
          <View style={styles.center}><ActivityIndicator size="large" color={colors.brandPrimary} /></View>
        ) : snap.isError ? (
          <View style={styles.empty} testID="today-error">
            <Text style={styles.emptyText}>Failed to load schedule.</Text>
            <Button testID="today-retry-button" label="Retry" variant="outline" onPress={() => snap.refetch()} />
          </View>
        ) : !doses.length ? (
          <View style={styles.empty} testID="today-empty">
            <Ionicons name="medkit-outline" size={56} color={colors.brandPrimary} />
            <Text style={styles.emptyText}>{t.noMedicines}</Text>
          </View>
        ) : (
          SLOTS.map((slot) => {
            const list = doses.filter((d) => d.slot === slot);
            if (!list.length) return null;
            return (
              <View key={slot} style={styles.group} testID={`today-group-${slot}`}>
                <Text style={styles.groupTitle}>{t[slot]} · {list[0].time}</Text>
                {list.map((d, i) => (
                  <DoseCard key={d.schedule_id} dose={d} lang={language} index={i} busy={busyId === d.schedule_id && mark.isPending}
                    onMark={(status) => { setBusyId(d.schedule_id); mark.mutate({ dose: d, status }); }} />
                ))}
              </View>
            );
          })
        )}
        <Button testID="today-add-prescription-button" label={t.addPrescription} icon="camera" variant="outline"
          onPress={() => router.push("/scan")} />
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: {
    flexDirection: "row", alignItems: "center", paddingHorizontal: spacing.lg, paddingBottom: spacing.sm,
    backgroundColor: c.surface, borderBottomWidth: 1, borderBottomColor: c.border
  },
  flex: { flex: 1 },
  hello: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface },
  date: { fontSize: font.base, color: c.muted, marginTop: 2 },
  mic: {
    width: 64, height: 64, borderRadius: 32, backgroundColor: c.brandPrimary, alignItems: "center", justifyContent: "center",
    shadowColor: c.shadow, shadowOpacity: 0.2, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 4
  },
  content: { paddingHorizontal: spacing.md, paddingTop: spacing.md, gap: spacing.md },
  progress: { flexDirection: "row", alignItems: "baseline", gap: spacing.xs, backgroundColor: c.successSoft, padding: spacing.md, borderRadius: radius.lg },
  progressNum: { fontSize: font.xxl, fontWeight: "800", color: c.success },
  progressText: { fontSize: font.lg, color: c.onSurface, fontWeight: "600" },
  group: { gap: spacing.sm },
  groupTitle: { fontSize: font.xl, fontWeight: "800", color: c.onSurface, marginTop: spacing.xs },
  center: { padding: spacing.xxl, alignItems: "center" },
  empty: { alignItems: "center", gap: spacing.md, padding: spacing.xl },
  emptyText: { fontSize: font.lg, color: c.muted, textAlign: "center" },
}));
