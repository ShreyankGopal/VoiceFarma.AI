import { useRouter } from "expo-router";
import { useState } from "react";
import { Text, TextInput, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import { api, ApiError, Profile } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button } from "@/src/components/Button";
import { strings } from "@/src/i18n";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

export default function LoginScreen() {
  const { language, signIn } = useAuth();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const styles = useStyles();
  const { colors } = useTheme();
  const t = strings(language);
  const [phone, setPhone] = useState("");
  const [step, setStep] = useState<"phone" | "otp">("phone");
  const [demoOtp, setDemoOtp] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const requestOtp = async () => {
    setBusy(true); setError(null);
    try {
      const r = await api<{ demo_otp: string | null }>("/auth/request-otp", { method: "POST", body: { phone } });
      setDemoOtp(r.demo_otp); setCode(""); setStep("otp");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Cannot reach server. Check internet.");
    } finally { setBusy(false); }
  };

  const verify = async () => {
    setBusy(true); setError(null);
    try {
      const r = await api<{ access_token: string; patient: Profile; profile_complete: boolean }>("/auth/verify-otp", {
        method: "POST", body: { phone, code, language },
      });
      await signIn(r.access_token, r.patient);
      router.replace(r.profile_complete ? "/(tabs)" : "/onboarding/profile");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Cannot reach server. Check internet.");
    } finally { setBusy(false); }
  };

  return (
    <View style={styles.root}>
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled"
        contentContainerStyle={[styles.content, { paddingTop: insets.top + spacing.lg, paddingBottom: insets.bottom + spacing.lg }]}>
        <Text style={styles.brand}>VoiceFarma.AI</Text>
        <Text style={styles.title}>{step === "phone" ? t.yourMobile : t.enterCode}</Text>
        <View style={styles.demo} testID="demo-otp-mode-label">
          <Ionicons name="information-circle" size={22} color={colors.onInfo} />
          <Text style={styles.demoText}>{t.demoOtpNote}</Text>
        </View>

        {step === "phone" ? (
          <>
            <View style={styles.phoneRow}>
              <Text style={styles.prefix}>+91</Text>
              <TextInput testID="login-phone-input" style={[styles.input, styles.phoneInput]} value={phone} onChangeText={setPhone}
                keyboardType="phone-pad" placeholder="98765 43210" placeholderTextColor={colors.muted} maxLength={14}
                autoFocus returnKeyType="done" onSubmitEditing={requestOtp} />
            </View>
            <Text style={styles.hint}>Demo: 9900000001 · 9900000002</Text>
            {error ? <Text style={styles.error} testID="login-error">{error}</Text> : null}
            <Button testID="login-send-otp-button" label={t.getCode} loading={busy} disabled={phone.replace(/\D/g, "").length < 10}
              onPress={requestOtp} />
          </>
        ) : (
          <>
            {demoOtp ? (
              <View style={styles.otpBox}>
                <Text style={styles.otpLabel}>{t.yourDemoCode}</Text>
                <Text style={styles.otpValue} testID="demo-otp-value" selectable>{demoOtp}</Text>
              </View>
            ) : null}
            <TextInput testID="login-otp-input" style={[styles.input, styles.otpInput]} value={code}
              onChangeText={(v) => setCode(v.replace(/\D/g, ""))} keyboardType="number-pad" maxLength={6}
              placeholder="••••••" placeholderTextColor={colors.muted} autoFocus onSubmitEditing={verify} />
            {error ? <Text style={styles.error} testID="login-error">{error}</Text> : null}
            <Button testID="login-verify-otp-button" label={t.verifyContinue} loading={busy} disabled={code.length !== 6} onPress={verify} />
            <Button testID="login-change-number-button" label={t.changeNumber} variant="ghost" onPress={() => setStep("phone")} />
          </>
        )}
        <Button testID="login-change-language-button" label={t.changeLanguage} variant="ghost" icon="language"
          onPress={() => router.push("/onboarding/language")} />
      </KeyboardAwareScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { paddingHorizontal: spacing.lg, gap: spacing.md },
  brand: { fontSize: font.base, fontWeight: "800", color: c.brandPrimary, letterSpacing: 1 },
  title: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface },
  demo: { flexDirection: "row", gap: spacing.xs, alignItems: "center", backgroundColor: c.info, padding: spacing.sm, borderRadius: radius.md },
  demoText: { flex: 1, color: c.onInfo, fontWeight: "700", fontSize: font.sm },
  phoneRow: { flexDirection: "row", gap: spacing.sm, alignItems: "center" },
  prefix: { fontSize: font.xl, fontWeight: "700", color: c.onSurface },
  phoneInput: { flex: 1, minWidth: 0 },
  input: { minHeight: 60, borderRadius: radius.md, borderWidth: 1.5, borderColor: c.borderStrong, backgroundColor: c.surfaceSecondary,
    paddingHorizontal: spacing.md, fontSize: font.xl, color: c.onSurface },
  otpInput: { textAlign: "center", letterSpacing: 8, fontSize: font.xxl },
  hint: { fontSize: font.sm, color: c.muted },
  error: { color: c.error, fontSize: font.base, fontWeight: "700" },
  otpBox: { backgroundColor: c.brandTertiary, borderRadius: radius.lg, padding: spacing.md, alignItems: "center" },
  otpLabel: { color: c.onBrandTertiary, fontSize: font.base },
  otpValue: { color: c.onBrandTertiary, fontSize: 40, fontWeight: "800", letterSpacing: 6 },
}));
