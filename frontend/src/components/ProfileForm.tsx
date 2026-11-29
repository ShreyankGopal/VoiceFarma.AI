import { useState } from "react";
import { Text, TextInput, View } from "react-native";

import { api, ApiError, Profile } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button } from "@/src/components/Button";
import { useToast } from "@/src/components/Toast";
import { strings } from "@/src/i18n";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

/** Used for first-time setup and for editing from the Profile tab (?edit=1). */
export function ProfileForm({ onSaved, submitLabel }: { onSaved: (p: Profile) => void; submitLabel: string }) {
  const { profile, language, setProfile } = useAuth();
  const styles = useStyles();
  const { colors } = useTheme();
  const toast = useToast();
  const t = strings(language);
  const [name, setName] = useState(profile?.name ?? "");
  const [age, setAge] = useState(profile?.age ? String(profile.age) : "");
  const [history, setHistory] = useState(profile?.medical_history ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ageNum = parseInt(age, 10);
  const valid = name.trim().length > 0 && ageNum > 0 && ageNum < 130;

  const save = async () => {
    setBusy(true); setError(null);
    try {
      const p = await api<Profile>("/profile", {
        method: "PUT", body: { name: name.trim(), age: ageNum, medical_history: history.trim() || null, language },
      });
      await setProfile(p);
      toast(t.saved, "success");
      onSaved(p);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.needsInternet);
    } finally { setBusy(false); }
  };

  return (
    <View style={styles.form}>
      <Text style={styles.label}>{t.fullName}</Text>
      <TextInput testID="profile-name-input" style={styles.input} value={name} onChangeText={setName} placeholder="e.g. Lakshmi Devi"
        placeholderTextColor={colors.muted} />
      <Text style={styles.label}>{t.age}</Text>
      <TextInput testID="profile-age-input" style={styles.input} value={age} onChangeText={(v) => setAge(v.replace(/\D/g, ""))}
        keyboardType="number-pad" maxLength={3} placeholder="e.g. 68" placeholderTextColor={colors.muted} />
      <Text style={styles.label}>{t.history}</Text>
      <TextInput testID="profile-history-input" style={[styles.input, styles.multi]} value={history} onChangeText={setHistory}
        multiline placeholder={t.historyHint} placeholderTextColor={colors.muted} textAlignVertical="top" />
      {age.length > 0 && !(ageNum > 0 && ageNum < 130) ? <Text style={styles.error} testID="profile-age-error">{t.ageInvalid}</Text> : null}
      <Text style={styles.privacy}>{t.privacyNote}</Text>
      {error ? <Text style={styles.error} testID="profile-error">{error}</Text> : null}
      <Button testID="profile-save-button" label={submitLabel} loading={busy} disabled={!valid} onPress={save} />
    </View>
  );
}


const useStyles = makeStyles((c) => ({
  form: { gap: spacing.xs },
  label: { fontSize: font.lg, fontWeight: "700", color: c.onSurface, marginTop: spacing.sm },
  input: {
    minHeight: 56, borderRadius: radius.md, borderWidth: 1.5, borderColor: c.borderStrong, backgroundColor: c.surfaceSecondary,
    paddingHorizontal: spacing.md, fontSize: font.lg, color: c.onSurface
  },
  multi: { minHeight: 110, paddingTop: spacing.sm },
  privacy: { fontSize: font.sm, color: c.muted, marginVertical: spacing.sm },
  error: { color: c.error, fontSize: font.base, fontWeight: "700", marginBottom: spacing.xs },
}));
