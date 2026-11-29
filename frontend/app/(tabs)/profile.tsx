import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import { api, Profile } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button } from "@/src/components/Button";
import { useToast } from "@/src/components/Toast";
import { usesNativeTabs } from "@/src/config";
import { useSnapshot } from "@/src/hooks/useSnapshot";
import { LANGUAGES, strings } from "@/src/i18n";
import { getReminderPermission, requestReminderPermission, syncReminders } from "@/src/notifications";
import { ProfileForm } from "@/src/components/ProfileForm";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

function RemindersCard() {
  const styles = useStyles();
  const { colors } = useTheme();
  const { language } = useAuth();
  const snap = useSnapshot();
  const toast = useToast();
  const t = strings(language);
  const [perm, setPerm] = useState<string>("undetermined");
  useEffect(() => { getReminderPermission().then(setPerm); }, []);

  if (perm === "unsupported") {
    return (
      <View style={styles.card} testID="reminders-card">
        <Text style={styles.cardTitle}>{t.reminders}</Text>
        <Text style={styles.meta}>{t.remindersWeb}</Text>
      </View>
    );
  }
  return (
    <View style={styles.card} testID="reminders-card">
      <View style={styles.row}>
        <Ionicons name="alarm" size={26} color={perm === "granted" ? colors.success : colors.brandPrimary} />
        <Text style={[styles.cardTitle, styles.flex]}>{t.reminders}</Text>
        <Text style={styles.badge} testID="reminders-status">{perm === "granted" ? "ON" : "OFF"}</Text>
      </View>
      <Text style={styles.meta}>
        {perm === "granted" ? t.remindersOn : t.remindersOff}
      </Text>
      {perm !== "granted" && perm !== "blocked" ? (
        <Button testID="reminders-enable-button" label={t.turnOnReminders} icon="notifications" onPress={async () => {
          const p = await requestReminderPermission();
          setPerm(p);
          if (p === "granted" && snap.data) { await syncReminders(snap.data.medicines, language); toast(t.saved, "success"); }
        }} />
      ) : null}
      {perm === "blocked" ? (
        <Button testID="reminders-open-settings-button" label={t.openSettings} variant="outline" onPress={() => Linking.openSettings()} />
      ) : null}
    </View>
  );
}

export default function ProfileTab() {
  const { profile, language, setLanguage, setProfile, signOut } = useAuth();
  const t = strings(language);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const bottomChrome = usesNativeTabs ? insets.bottom : 0;
  const styles = useStyles();
  const qc = useQueryClient();
  const toast = useToast();
  const [editing, setEditing] = useState(false);

  const changeLanguage = async (code: string) => {
    await setLanguage(code);
    try {
      const p = await api<Profile>("/profile", { method: "PUT", body: { language: code } });
      await setProfile(p);
      qc.invalidateQueries();
      toast(strings(code).languageUpdated, "success");
    } catch { toast(strings(code).needsInternet, "info"); }
  };

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Text style={styles.title}>{t.profile}</Text>
      </View>
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled"
        contentContainerStyle={[styles.content, { paddingBottom: bottomChrome + spacing.lg }]}>
        {editing ? (
          <View style={styles.card}>
            <ProfileForm submitLabel={t.save} onSaved={() => setEditing(false)} />
            <Button testID="profile-cancel-edit-button" label={t.cancel} variant="ghost" onPress={() => setEditing(false)} />
          </View>
        ) : (
          <View style={styles.card} testID="profile-summary-card">
            <Text style={styles.name} testID="profile-name-text">{profile?.name}</Text>
            <Text style={styles.meta}>{t.age} {profile?.age} · {profile?.phone}</Text>
            {profile?.medical_history ? <Text style={styles.meta}>{profile.medical_history}</Text> : null}
            <Button testID="profile-edit-button" label={t.editProfile} variant="outline" icon="create" onPress={() => setEditing(true)} />
          </View>
        )}

        <View style={styles.card}>
          <Text style={styles.cardTitle}>{t.language}</Text>
          <View style={styles.langs}>
            {LANGUAGES.map((l) => (
              <Pressable key={l.code} testID={`profile-language-${l.code}`} onPress={() => changeLanguage(l.code)}
                style={[styles.lang, language === l.code && styles.langOn]}>
                <Text style={[styles.langText, language === l.code && styles.langTextOn]}>{l.native}</Text>
              </Pressable>
            ))}
          </View>
        </View>

        <RemindersCard />

        <View style={styles.card}>
          <Text style={styles.cardTitle}>{t.privacy}</Text>
          <Text style={styles.meta}>{t.privacyText}</Text>
        </View>
        <Button testID="profile-add-prescription-button" label={t.addPrescription} icon="camera" variant="outline" onPress={() => router.push("/scan")} />
        <Button testID="profile-logout-button" label={t.logout} variant="danger" icon="log-out" onPress={async () => { await signOut(); router.replace("/onboarding/login"); }} />
      </KeyboardAwareScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { paddingHorizontal: spacing.lg, paddingBottom: spacing.sm, borderBottomWidth: 1, borderBottomColor: c.border, backgroundColor: c.surface },
  title: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface },
  content: { padding: spacing.md, gap: spacing.md },
  card: { backgroundColor: c.surfaceSecondary, borderRadius: radius.lg, padding: spacing.md, gap: spacing.sm, borderWidth: 1, borderColor: c.border },
  name: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface },
  meta: { fontSize: font.base, color: c.muted, lineHeight: 22 },
  cardTitle: { fontSize: font.xl, fontWeight: "800", color: c.onSurface },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  flex: { flex: 1 },
  badge: { fontSize: font.sm, fontWeight: "800", color: c.onBrandTertiary, backgroundColor: c.brandTertiary, paddingHorizontal: spacing.sm,
    paddingVertical: 4, borderRadius: radius.pill, overflow: "hidden" },
  langs: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  lang: { minHeight: 48, paddingHorizontal: spacing.md, borderRadius: radius.pill, borderWidth: 1.5, borderColor: c.borderStrong,
    justifyContent: "center", backgroundColor: c.surface },
  langOn: { backgroundColor: c.brandPrimary, borderColor: c.brandPrimary },
  langText: { fontSize: font.lg, fontWeight: "700", color: c.onSurface },
  langTextOn: { color: c.onBrandPrimary },
}));
