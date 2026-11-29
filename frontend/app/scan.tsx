import { useQueryClient } from "@tanstack/react-query";
import * as ImagePicker from "expo-image-picker";
import { Image } from "expo-image";
import { useRouter } from "expo-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, Linking, Pressable, Text, TextInput, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Ionicons } from "@react-native-vector-icons/ionicons";
import * as Haptics from "expo-haptics";

import { api, ApiError, Prescription, Slot, upload } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button } from "@/src/components/Button";
import { useToast } from "@/src/components/Toast";
import { SNAPSHOT_KEY } from "@/src/hooks/useSnapshot";
import { reasonText, SLOTS, Strings, strings } from "@/src/i18n";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

type MedForm = {
  key: string; draft_index: number | null; name: string; dosage: string; frequency: string; duration_text: string;
  duration_days: number | null; food_instruction: string; slots: Slot[]; units_per_dose: number; stock_quantity: string;
};
type Flag = { uncertain: boolean; reason: string | null };


function Field({ t, label, value, onChange, flag, confirmed, onVerify, testID, keyboard }: {
  t: Strings; label: string; value: string; onChange: (v: string) => void; flag?: Flag; confirmed: boolean; onVerify: () => void;
  testID: string; keyboard?: "default" | "number-pad";
}) {
  const styles = useStyles();
  const { colors } = useTheme();
  const warn = !!flag?.uncertain && !confirmed;
  return (
    <View style={[styles.field, warn && styles.fieldWarn, flag?.uncertain && confirmed && styles.fieldOk]} testID={`${testID}-container`}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <TextInput testID={testID} style={styles.input} value={value} onChangeText={onChange} keyboardType={keyboard ?? "default"}
        placeholder={t.notFoundPlaceholder} placeholderTextColor={colors.muted} />
      {flag?.uncertain ? (
        confirmed ? (
          <View style={styles.okRow}><Ionicons name="checkmark-circle" size={20} color={colors.success} /><Text style={styles.okText}>{t.checkedByYou}</Text></View>
        ) : (
          <View style={styles.warnRow}>
            <Ionicons name="warning" size={20} color={colors.onWarning} />
            <Text style={styles.warnText}>{reasonText(t, flag.reason)}</Text>
            <Button testID={`${testID}-verify-button`} label={t.verify} compact variant="outline" onPress={() => {
              Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Heavy).catch(() => {}); onVerify();
            }} />
          </View>
        )
      ) : null}
    </View>
  );
}

export default function ScanScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const styles = useStyles();
  const { colors } = useTheme();
  const { language } = useAuth();
  const t = strings(language);
  const toast = useToast();
  const qc = useQueryClient();
  const [phase, setPhase] = useState<"pick" | "reading" | "review" | "saving">("pick");
  const [photo, setPhoto] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cameraBlocked, setCameraBlocked] = useState(false);
  const [pres, setPres] = useState<Prescription | null>(null);
  const [header, setHeader] = useState({ doctor_name: "", hospital_name: "", prescription_date: "" });
  const [meds, setMeds] = useState<MedForm[]>([]);
  const [confirmed, setConfirmed] = useState<Set<string>>(new Set());
  const draftId = useRef<string | null>(null);
  const mounted = useRef(true);
  const draft = pres?.draft;

  const flagOf = (path: string): Flag | undefined => {
    if (!draft) return undefined;
    const parts = path.split(".");
    if (parts[0] !== "medicines") return (draft as any)[parts[0]];
    return (draft.medicines[Number(parts[1])] as any)?.[parts[2]];
  };
  const confirm = (path: string) => setConfirmed((s) => new Set(s).add(path));

  const pending = useMemo(() => {
    if (!draft) return [];
    const out: string[] = [];
    (["doctor_name", "hospital_name", "prescription_date"] as const).forEach((k) => { if (draft[k]?.uncertain && !confirmed.has(k)) out.push(k); });
    meds.forEach((m) => {
      if (m.draft_index === null) return;
      const d = draft.medicines[m.draft_index] as any;
      ["name", "dosage", "frequency", "duration", "food_instruction", "slots"].forEach((f) => {
        const p = `medicines.${m.draft_index}.${f}`;
        if (d?.[f]?.uncertain && !confirmed.has(p)) out.push(p);
      });
    });
    return out;
  }, [draft, meds, confirmed]);
  const incomplete = meds.some((m) => !m.name.trim() || !m.dosage.trim() || !m.slots.length);
  const canSave = meds.length > 0 && !pending.length && !incomplete;

  const process = async (asset: ImagePicker.ImagePickerAsset) => {
    setPhoto(asset.uri); setPhase("reading"); setError(null);
    try {
      let p = await upload<Prescription>("/prescriptions/scan", { uri: asset.uri, name: asset.fileName ?? "prescription.jpg", mimeType: asset.mimeType ?? "image/jpeg" });
      draftId.current = p.id;
      // Reading runs in the background on the server; poll until it is ready (max ~3 min).
      for (let i = 0; i < 70 && p.draft?.state === "processing"; i++) {
        await new Promise((r) => setTimeout(r, 3000));
        if (!mounted.current) return;
        p = await api<Prescription>(`/prescriptions/${p.id}`);
      }
      const d = p.draft!;
      if (d.state !== "ready") {
        api(`/prescriptions/${p.id}`, { method: "DELETE" }).catch(() => {});
        draftId.current = null;
        setError(t.readFailed); setPhase("pick"); return;
      }
      setPres(p);
      setHeader({ doctor_name: d.doctor_name.value ?? "", hospital_name: d.hospital_name.value ?? "", prescription_date: d.prescription_date.value ?? "" });
      setMeds(d.medicines.map((m, i) => ({
        key: `d${i}`, draft_index: i, name: m.name.value ?? "", dosage: m.dosage.value ?? "", frequency: m.frequency.value ?? "",
        duration_text: m.duration.value ?? "", duration_days: m.duration_days, food_instruction: m.food_instruction.value ?? "",
        slots: m.slots.value, units_per_dose: 1, stock_quantity: "",
      })));
      setConfirmed(new Set());
      setPhase("review");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.readFailed);
      setPhase("pick");
    }
  };

  // Discard an unsaved draft whenever the screen goes away (close button, back gesture, hardware back).
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (draftId.current) api(`/prescriptions/${draftId.current}`, { method: "DELETE" }).catch(() => {});
    };
  }, []);

  const takePhoto = async () => {
    let perm = await ImagePicker.getCameraPermissionsAsync();
    if (!perm.granted && perm.canAskAgain) perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) { setCameraBlocked(!perm.canAskAgain); setError(t.cameraNeeded); return; }
    const r = await ImagePicker.launchCameraAsync({ mediaTypes: ["images"], quality: 0.8 });
    if (!r.canceled && r.assets[0]) process(r.assets[0]);
  };
  const pickPhoto = async () => {
    const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.8 });
    if (!r.canceled && r.assets[0]) process(r.assets[0]);
  };

  const discardAndClose = () => router.back();

  const updateMed = (key: string, patch: Partial<MedForm>) => setMeds((ms) => ms.map((m) => (m.key === key ? { ...m, ...patch } : m)));

  const save = async () => {
    if (!pres) return;
    setPhase("saving");
    try {
      await api(`/prescriptions/${pres.id}/verify`, {
        method: "POST",
        body: {
          doctor_name: header.doctor_name.trim() || null, hospital_name: header.hospital_name.trim() || null,
          prescription_date: header.prescription_date.trim() || null, confirmed_fields: Array.from(confirmed),
          removed_draft_indexes: (draft?.medicines ?? []).map((_, i) => i).filter((i) => !meds.some((m) => m.draft_index === i)),
          medicines: meds.map((m) => ({
            draft_index: m.draft_index, name: m.name.trim(), dosage: m.dosage.trim(), frequency: m.frequency.trim() || null,
            duration_text: m.duration_text.trim() || null, duration_days: m.duration_days, food_instruction: m.food_instruction.trim() || null,
            slots: m.slots, units_per_dose: m.units_per_dose, stock_quantity: parseInt(m.stock_quantity, 10) || 0,
          })),
        },
      });
      draftId.current = null;
      await qc.invalidateQueries({ queryKey: SNAPSHOT_KEY });
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(() => {});
      toast(t.prescriptionSaved, "success");
      router.back();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.needsInternet);
      setPhase("review");
    }
  };

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="scan-close-button" onPress={discardAndClose} hitSlop={12} style={styles.close} accessibilityLabel="Close">
          <Ionicons name="close" size={30} color={colors.onSurface} />
        </Pressable>
        <Text style={styles.title}>{phase === "review" || phase === "saving" ? t.checkMedicines : t.addPrescription}</Text>
      </View>

      {phase === "pick" || phase === "reading" ? (
        <View style={[styles.pickBody, { paddingBottom: insets.bottom + spacing.lg }]}>
          {photo ? <Image source={{ uri: photo }} style={styles.preview} contentFit="contain" /> : (
            <View style={styles.placeholder}><Ionicons name="document-text-outline" size={72} color={colors.brandPrimary} />
              <Text style={styles.placeholderText}>{t.photoTip}</Text></View>
          )}
          {phase === "reading" ? (
            <View style={styles.reading} testID="scan-reading-state">
              <ActivityIndicator size="large" color={colors.brandPrimary} />
              {[t.readingTip1, t.readingTip2, t.readingTip3].map((tip) => <Text key={tip} style={styles.tip}>{tip}</Text>)}
            </View>
          ) : (
            <>
              {error ? <Text style={styles.error} testID="scan-error">{error}</Text> : null}
              {cameraBlocked ? <Button testID="scan-open-settings-button" label={t.openSettings} variant="outline" onPress={() => Linking.openSettings()} /> : null}
              <Button testID="scan-take-photo-button" label={t.takePhoto} icon="camera" onPress={takePhoto} />
              <Button testID="scan-pick-photo-button" label={t.chooseGallery} icon="images" variant="outline" onPress={pickPhoto} />
            </>
          )}
        </View>
      ) : (
        <>
          <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={styles.review}>
            {draft?.source === "mock" ? (
              <View style={styles.mock} testID="scan-mock-banner"><Ionicons name="flask" size={20} color={colors.onWarning} />
                <Text style={styles.mockText}>MOCK MODE: Sarvam key not set. These are SAMPLE medicines, not read from your photo.</Text></View>
            ) : null}
            {draft?.warning ? <Text style={styles.error}>{draft.warning}</Text> : null}
            <Text style={styles.intro}>{t.yellowIntro}</Text>

            <View style={styles.card}>
              <Text style={styles.cardTitle}>{t.doctorHospital}</Text>
              {(["doctor_name", "hospital_name", "prescription_date"] as const).map((k) => (
                <Field key={k} testID={`scan-${k.replace("_", "-")}-input`} t={t} label={{ doctor_name: t.doctor, hospital_name: t.hospital, prescription_date: t.date }[k]}
                  value={header[k]} onChange={(v) => setHeader((h) => ({ ...h, [k]: v }))} flag={flagOf(k)} confirmed={confirmed.has(k)} onVerify={() => confirm(k)} />
              ))}
            </View>

            {meds.map((m, i) => {
              const p = (f: string) => `medicines.${m.draft_index}.${f}`;
              const fl = (f: string) => (m.draft_index === null ? undefined : flagOf(p(f)));
              const cf = (f: string) => confirmed.has(p(f));
              const slotFlag = fl("slots");
              const slotWarn = !!slotFlag?.uncertain && !cf("slots");
              return (
                <View key={m.key} style={styles.card} testID={`scan-medicine-card-${i}`}>
                  <View style={styles.row}>
                    <Text style={[styles.cardTitle, styles.flex]}>{t.medicine} {i + 1}</Text>
                    <Pressable testID={`scan-medicine-remove-${i}`} hitSlop={10} onPress={() => setMeds((ms) => ms.filter((x) => x.key !== m.key))}>
                      <Text style={styles.remove}>{t.remove}</Text>
                    </Pressable>
                  </View>
                  <Field testID={`scan-med-${i}-name-input`} t={t} label={t.medName} value={m.name} onChange={(v) => updateMed(m.key, { name: v })} flag={fl("name")} confirmed={cf("name")} onVerify={() => confirm(p("name"))} />
                  <Field testID={`scan-med-${i}-dosage-input`} t={t} label={t.dose} value={m.dosage} onChange={(v) => updateMed(m.key, { dosage: v })} flag={fl("dosage")} confirmed={cf("dosage")} onVerify={() => confirm(p("dosage"))} />
                  <Field testID={`scan-med-${i}-frequency-input`} t={t} label={t.howOften} value={m.frequency} onChange={(v) => updateMed(m.key, { frequency: v })} flag={fl("frequency")} confirmed={cf("frequency")} onVerify={() => confirm(p("frequency"))} />
                  <Field testID={`scan-med-${i}-duration-input`} t={t} label={t.howLong} value={m.duration_text} onChange={(v) => updateMed(m.key, { duration_text: v })} flag={fl("duration")} confirmed={cf("duration")} onVerify={() => confirm(p("duration"))} />
                  <Field testID={`scan-med-${i}-food-input`} t={t} label={t.food} value={m.food_instruction} onChange={(v) => updateMed(m.key, { food_instruction: v })} flag={fl("food_instruction")} confirmed={cf("food_instruction")} onVerify={() => confirm(p("food_instruction"))} />

                  <View style={[styles.field, slotWarn && styles.fieldWarn]} testID={`scan-med-${i}-slots-container`}>
                    <Text style={styles.fieldLabel}>{t.whenTake}</Text>
                    <View style={styles.slots}>
                      {SLOTS.map((s) => {
                        const on = m.slots.includes(s);
                        return (
                          <Pressable key={s} testID={`scan-med-${i}-slot-${s}`} onPress={() => updateMed(m.key, { slots: on ? m.slots.filter((x) => x !== s) : [...m.slots, s] })}
                            style={[styles.slot, on && styles.slotOn]} accessibilityState={{ selected: on }}>
                            <Text style={[styles.slotText, on && styles.slotTextOn]}>{t[s]}</Text>
                          </Pressable>
                        );
                      })}
                    </View>
                    {slotWarn ? (
                      <View style={styles.warnRow}><Ionicons name="warning" size={20} color={colors.onWarning} />
                        <Text style={styles.warnText}>{reasonText(t, slotFlag?.reason)}</Text>
                        <Button testID={`scan-med-${i}-slots-verify-button`} label={t.verify} compact variant="outline" disabled={!m.slots.length} onPress={() => confirm(p("slots"))} />
                      </View>
                    ) : null}
                  </View>

                  <View style={styles.row}>
                    <View style={styles.flex}>
                      <Text style={styles.fieldLabel}>{t.tabletsPerDose}</Text>
                      <View style={styles.row}>
                        <Pressable testID={`scan-med-${i}-units-minus`} style={styles.step} onPress={() => updateMed(m.key, { units_per_dose: Math.max(1, m.units_per_dose - 1) })}><Ionicons name="remove" size={24} color={colors.onSurface} /></Pressable>
                        <Text style={styles.stepValue} testID={`scan-med-${i}-units-value`}>{m.units_per_dose}</Text>
                        <Pressable testID={`scan-med-${i}-units-plus`} style={styles.step} onPress={() => updateMed(m.key, { units_per_dose: m.units_per_dose + 1 })}><Ionicons name="add" size={24} color={colors.onSurface} /></Pressable>
                      </View>
                    </View>
                    <View style={styles.flex}>
                      <Text style={styles.fieldLabel}>{t.tabletsYouHave}</Text>
                      <TextInput testID={`scan-med-${i}-stock-input`} style={styles.input} value={m.stock_quantity} keyboardType="number-pad"
                        onChangeText={(v) => updateMed(m.key, { stock_quantity: v.replace(/\D/g, "") })} placeholder="0" placeholderTextColor={colors.muted} />
                    </View>
                  </View>
                </View>
              );
            })}
            <Button testID="scan-add-medicine-button" label={t.addByHand} icon="add" variant="outline" onPress={() => setMeds((ms) => [...ms, {
              key: `n${Date.now()}`, draft_index: null, name: "", dosage: "", frequency: "", duration_text: "", duration_days: null,
              food_instruction: "", slots: [], units_per_dose: 1, stock_quantity: "",
            }])} />
            {error ? <Text style={styles.error} testID="scan-error">{error}</Text> : null}
          </KeyboardAwareScrollView>
          <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.sm }]}>
            <Text style={styles.pending} testID="scan-pending-count">
              {pending.length ? `${pending.length} ${t.stillNeedChecking}` : incomplete ? t.needNameDoseTime : `${t.allChecked} ✓`}
            </Text>
            <Button testID="scan-save-button" label={t.confirmSave} icon="shield-checkmark" variant="secondary" loading={phase === "saving"} disabled={!canSave} onPress={save} />
          </View>
        </>
      )}
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.md, paddingBottom: spacing.sm,
    borderBottomWidth: 1, borderBottomColor: c.border, backgroundColor: c.surface },
  close: { width: 48, height: 48, alignItems: "center", justifyContent: "center" },
  title: { flex: 1, fontSize: font.xl, fontWeight: "800", color: c.onSurface },
  pickBody: { flex: 1, padding: spacing.lg, gap: spacing.md, justifyContent: "flex-end" },
  preview: { flex: 1, borderRadius: radius.lg, backgroundColor: c.surfaceTertiary },
  placeholder: { flex: 1, alignItems: "center", justifyContent: "center", gap: spacing.md, backgroundColor: c.brandTertiary, borderRadius: radius.lg, padding: spacing.lg },
  placeholderText: { fontSize: font.lg, color: c.onBrandTertiary, textAlign: "center", lineHeight: 26 },
  reading: { alignItems: "center", gap: spacing.xs, padding: spacing.md },
  tip: { fontSize: font.base, color: c.muted, textAlign: "center" },
  error: { color: c.error, fontSize: font.base, fontWeight: "700" },
  review: { padding: spacing.md, gap: spacing.md, paddingBottom: spacing.xl },
  mock: { flexDirection: "row", gap: spacing.xs, alignItems: "center", backgroundColor: c.warning, padding: spacing.sm, borderRadius: radius.md },
  mockText: { flex: 1, color: c.onWarning, fontWeight: "800", fontSize: font.sm },
  intro: { fontSize: font.base, color: c.muted },
  card: { backgroundColor: c.surfaceSecondary, borderRadius: radius.lg, padding: spacing.md, gap: spacing.sm, borderWidth: 1, borderColor: c.border },
  cardTitle: { fontSize: font.xl, fontWeight: "800", color: c.onSurface },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  flex: { flex: 1 },
  remove: { color: c.error, fontWeight: "700", fontSize: font.base },
  field: { gap: 6, padding: spacing.xs, borderRadius: radius.md, borderWidth: 2, borderColor: "transparent" },
  fieldWarn: { backgroundColor: c.warningSoft, borderColor: c.warning },
  fieldOk: { backgroundColor: c.successSoft },
  fieldLabel: { fontSize: font.base, fontWeight: "700", color: c.onSurface },
  input: { minHeight: 52, borderRadius: radius.md, borderWidth: 1.5, borderColor: c.borderStrong, backgroundColor: c.surface,
    paddingHorizontal: spacing.sm, fontSize: font.lg, color: c.onSurface },
  warnRow: { flexDirection: "row", alignItems: "center", gap: spacing.xs },
  warnText: { flex: 1, fontSize: font.sm, fontWeight: "700", color: c.onWarning },
  okRow: { flexDirection: "row", alignItems: "center", gap: 6 },
  okText: { fontSize: font.sm, fontWeight: "700", color: c.success },
  slots: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  slot: { minHeight: 48, minWidth: "47%", flexGrow: 1, borderRadius: radius.md, borderWidth: 1.5, borderColor: c.borderStrong,
    alignItems: "center", justifyContent: "center", backgroundColor: c.surface },
  slotOn: { backgroundColor: c.brandSecondary, borderColor: c.brandSecondary },
  slotText: { fontSize: font.lg, fontWeight: "700", color: c.onSurface },
  slotTextOn: { color: c.onBrandSecondary },
  step: { width: 48, height: 48, borderRadius: radius.md, borderWidth: 1, borderColor: c.borderStrong, alignItems: "center", justifyContent: "center", backgroundColor: c.surface },
  stepValue: { fontSize: font.xl, fontWeight: "800", color: c.onSurface, minWidth: 28, textAlign: "center" },
  footer: { paddingHorizontal: spacing.md, paddingTop: spacing.sm, gap: spacing.xs, borderTopWidth: 1, borderTopColor: c.border, backgroundColor: c.surface },
  pending: { fontSize: font.base, fontWeight: "700", color: c.onSurface, textAlign: "center" },
}));
