import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, Text, TextInput, View } from "react-native";
import Animated, { FadeInDown } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import { api, Medicine } from "@/src/api";
import { useAuth } from "@/src/auth";
import { ModeBanner, OfflineBanner } from "@/src/components/Banners";
import { Button } from "@/src/components/Button";
import { useToast } from "@/src/components/Toast";
import { usesNativeTabs } from "@/src/config";
import { SNAPSHOT_KEY, useSnapshot } from "@/src/hooks/useSnapshot";
import { strings } from "@/src/i18n";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

function MedicineCard({ med, index, lang }: { med: Medicine; index: number; lang: string | null }) {
  const styles = useStyles();
  const { colors } = useTheme();
  const t = strings(lang);
  const qc = useQueryClient();
  const toast = useToast();
  const [stock, setStock] = useState(String(med.stock_quantity));
  useEffect(() => setStock(String(med.stock_quantity)), [med.stock_quantity]);
  const save = useMutation({
    mutationFn: (q: number) => api<Medicine>(`/medicines/${med.id}/stock`, { method: "PATCH", body: { stock_quantity: q } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: SNAPSHOT_KEY }); toast(t.stockUpdated, "success"); },
    onError: () => { setStock(String(med.stock_quantity)); toast(t.needsInternet, "error"); },
  });
  const n = parseInt(stock, 10) || 0;
  const commit = (v: number) => { const q = Math.max(0, v); setStock(String(q)); if (q !== med.stock_quantity) save.mutate(q); };
  const low = n <= 5;

  return (
    <Animated.View entering={FadeInDown.delay(index * 60)} style={styles.card} testID={`medicine-card-${index}`}>
      <View style={styles.row}>
        <View style={styles.icon}><Ionicons name="medical" size={24} color={colors.brandPrimary} /></View>
        <View style={styles.flex}>
          <Text style={styles.name} testID={`medicine-name-${index}`}>{med.name}</Text>
          <Text style={styles.meta}>{med.dosage}{med.frequency ? ` · ${med.frequency}` : ""}</Text>
        </View>
      </View>
      <View style={styles.tags}>
        {med.slots.map((s) => (
          <View key={s} style={styles.tag}><Text style={styles.tagText}>{t[s]}</Text></View>
        ))}
        {med.food_instruction ? <View style={[styles.tag, styles.tagFood]}><Text style={styles.tagText}>{med.food_instruction}</Text></View> : null}
        {med.duration_text ? <View style={[styles.tag, styles.tagFood]}><Text style={styles.tagText}>{med.duration_text}</Text></View> : null}
      </View>
      <View style={[styles.stockRow, low && styles.stockLow]}>
        <Text style={styles.stockLabel}>{low ? t.lowStock : t.stock}</Text>
        <Pressable testID={`medicine-stock-minus-${index}`} style={styles.step} onPress={() => commit(n - 1)} hitSlop={6}
          accessibilityLabel="Decrease stock"><Ionicons name="remove" size={28} color={colors.onSurface} /></Pressable>
        <TextInput testID={`medicine-stock-input-${index}`} style={styles.stockInput} value={stock} keyboardType="number-pad"
          onChangeText={(v) => setStock(v.replace(/\D/g, ""))} onEndEditing={() => commit(n)} maxLength={4} />
        <Pressable testID={`medicine-stock-plus-${index}`} style={styles.step} onPress={() => commit(n + 1)} hitSlop={6}
          accessibilityLabel="Increase stock"><Ionicons name="add" size={28} color={colors.onSurface} /></Pressable>
      </View>
    </Animated.View>
  );
}

export default function MedicinesScreen() {
  const { language } = useAuth();
  const t = strings(language);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const bottomChrome = usesNativeTabs ? insets.bottom : 0;
  const styles = useStyles();
  const { colors } = useTheme();
  const snap = useSnapshot();
  const meds = snap.data?.medicines ?? [];
  const pres = snap.data?.prescriptions ?? [];

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Text style={styles.title}>{t.medicines}</Text>
        <Button testID="medicines-add-prescription-button" label={t.addPrescription} icon="camera" compact onPress={() => router.push("/scan")} />
      </View>
      <ScrollView contentContainerStyle={[styles.content, { paddingBottom: bottomChrome + spacing.lg }]}
        refreshControl={<RefreshControl refreshing={snap.isRefetching} onRefresh={() => { snap.refetch(); }} tintColor={colors.brandPrimary} />}>
        <ModeBanner />
        {snap.isOffline ? <OfflineBanner label={t.offline} since={snap.offlineSince} /> : null}
        {snap.isLoading ? <ActivityIndicator size="large" color={colors.brandPrimary} /> : null}
        {snap.isError ? (
          <View style={styles.empty}><Text style={styles.emptyText}>Failed to load medicines.</Text>
            <Button testID="medicines-retry-button" label="Retry" variant="outline" onPress={() => snap.refetch()} /></View>
        ) : null}
        {!snap.isLoading && !snap.isError && !meds.length ? (
          <View style={styles.empty} testID="medicines-empty">
            <Ionicons name="document-text-outline" size={56} color={colors.brandPrimary} />
            <Text style={styles.emptyText}>{t.noMedsYet}</Text>
          </View>
        ) : null}
        {meds.map((m, i) => <MedicineCard key={m.id} med={m} index={i} lang={language} />)}
        {pres.length ? <Text style={styles.section}>{t.verifiedPrescriptions}</Text> : null}
        {pres.map((p, i) => (
          <View key={p.id} style={styles.pres} testID={`prescription-summary-${i}`}>
            <Ionicons name="shield-checkmark" size={22} color={colors.success} />
            <View style={styles.flex}>
              <Text style={styles.presTitle}>{p.doctor_name || t.doctorNotListed}</Text>
              <Text style={styles.meta}>{[p.hospital_name, p.prescription_date].filter(Boolean).join(" · ") || "—"} · {p.medicines?.length ?? 0} {t.medicines}</Text>
            </View>
          </View>
        ))}
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: spacing.lg,
    paddingBottom: spacing.sm, borderBottomWidth: 1, borderBottomColor: c.border, backgroundColor: c.surface },
  title: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface },
  content: { padding: spacing.md, gap: spacing.md },
  card: { backgroundColor: c.surfaceSecondary, borderRadius: radius.lg, padding: spacing.md, gap: spacing.sm, borderWidth: 1, borderColor: c.border,
    shadowColor: c.shadow, shadowOpacity: 0.05, shadowRadius: 8, shadowOffset: { width: 0, height: 2 }, elevation: 1 },
  row: { flexDirection: "row", gap: spacing.sm, alignItems: "center" },
  icon: { width: 48, height: 48, borderRadius: 24, backgroundColor: c.brandTertiary, alignItems: "center", justifyContent: "center" },
  flex: { flex: 1 },
  name: { fontSize: font.xl, fontWeight: "800", color: c.onSurface },
  meta: { fontSize: font.base, color: c.muted, marginTop: 2 },
  tags: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  tag: { backgroundColor: c.brandTertiary, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 6 },
  tagFood: { backgroundColor: c.surfaceTertiary },
  tagText: { fontSize: font.sm, fontWeight: "700", color: c.onBrandTertiary },
  stockRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: c.surfaceTertiary, borderRadius: radius.md, padding: spacing.xs },
  stockLow: { backgroundColor: c.errorSoft },
  stockLabel: { flex: 1, fontSize: font.lg, fontWeight: "700", color: c.onSurface, paddingLeft: spacing.xs },
  step: { width: 56, height: 56, borderRadius: radius.md, backgroundColor: c.surfaceSecondary, alignItems: "center", justifyContent: "center",
    borderWidth: 1, borderColor: c.borderStrong },
  stockInput: { width: 72, height: 56, textAlign: "center", fontSize: font.xl, fontWeight: "800", color: c.onSurface,
    backgroundColor: c.surfaceSecondary, borderRadius: radius.md, borderWidth: 1, borderColor: c.borderStrong },
  empty: { alignItems: "center", gap: spacing.md, padding: spacing.xl },
  emptyText: { fontSize: font.lg, color: c.muted, textAlign: "center" },
  section: { fontSize: font.xl, fontWeight: "800", color: c.onSurface, marginTop: spacing.sm },
  pres: { flexDirection: "row", gap: spacing.sm, alignItems: "center", backgroundColor: c.surfaceSecondary, borderRadius: radius.md,
    padding: spacing.md, borderWidth: 1, borderColor: c.border },
  presTitle: { fontSize: font.lg, fontWeight: "700", color: c.onSurface },
}));
