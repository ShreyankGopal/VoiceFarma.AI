import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { playBase64, stopPlayback } from "@/src/audio";
import { useAuth } from "@/src/auth";
import { Button } from "@/src/components/Button";
import { DoseCard } from "@/src/components/DoseCard";
import { useMarkDose } from "@/src/hooks/useMarkDose";
import { useSnapshot } from "@/src/hooks/useSnapshot";
import { strings } from "@/src/i18n";
import { font, makeStyles, spacing } from "@/src/theme";

/** Opened from a reminder notification: speaks the reminder and asks for dose confirmation. */
export default function ReminderScreen() {
  const { slot = "morning" } = useLocalSearchParams<{ slot: string }>();
  const { language } = useAuth();
  const t = strings(language);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const styles = useStyles();
  const snap = useSnapshot();
  const mark = useMarkDose();
  const spoken = useRef(false);
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const doses = (snap.data?.today.doses ?? []).filter((d) => d.slot === slot);
  const message = `${t.reminderTitle}, ${t[slot as "morning"] ?? slot}. ${t.reminderBody}: ${doses.map((d) => `${d.medicine_name}, ${d.dosage}`).join(". ")}`;

  const speak = async () => {
    try {
      const r = await api<{ audio_base64: string | null; audio_mime: string | null; mock: boolean }>("/voice/speak",
        { method: "POST", body: { text: message, language } });
      if (r.audio_base64) await playBase64(r.audio_base64, r.audio_mime ?? "audio/wav");
      else setVoiceNote("MOCK MODE: Sarvam voice not configured, showing text only.");
    } catch { setVoiceNote("Voice needs internet. Please read the reminder below."); }
  };

  useEffect(() => {
    if (!spoken.current && doses.length) { spoken.current = true; speak(); }
    return () => stopPlayback();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doses.length]);

  return (
    <View style={styles.root}>
      <ScrollView contentContainerStyle={[styles.content, { paddingTop: insets.top + spacing.lg, paddingBottom: insets.bottom + spacing.lg }]}>
        <Text style={styles.title} testID="reminder-title">{t.reminderTitle} · {t[slot as "morning"] ?? slot}</Text>
        {voiceNote ? <Text style={styles.note} testID="reminder-voice-note">{voiceNote}</Text> : null}
        {doses.length ? doses.map((d, i) => (
          <DoseCard key={d.schedule_id} dose={d} lang={language} index={i} busy={mark.isPending}
            onMark={(status) => mark.mutate({ dose: d, status })} />
        )) : <Text style={styles.note}>{t.noMedicines}</Text>}
        <Button testID="reminder-replay-button" label={t.replay} icon="volume-high" variant="outline" onPress={speak} disabled={!doses.length} />
        <Button testID="reminder-close-button" label="Done" onPress={() => (router.canGoBack() ? router.back() : router.replace("/(tabs)"))} />
      </ScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { paddingHorizontal: spacing.md, gap: spacing.md },
  title: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface },
  note: { fontSize: font.base, color: c.muted },
}));
