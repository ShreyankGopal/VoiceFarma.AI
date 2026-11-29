import { useRouter } from "expo-router";
import { Text, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth";
import { ProfileForm } from "@/src/components/ProfileForm";
import { strings } from "@/src/i18n";
import { font, makeStyles, spacing } from "@/src/theme";

export default function ProfileSetup() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const styles = useStyles();
  const t = strings(useAuth().language);
  return (
    <View style={styles.root}>
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled"
        contentContainerStyle={[styles.content, { paddingTop: insets.top + spacing.lg, paddingBottom: insets.bottom + spacing.lg }]}>
        <Text style={styles.title}>{t.aboutYou}</Text>
        <Text style={styles.sub}>{t.helpsRemind}</Text>
        <ProfileForm submitLabel={t.saveContinue} onSaved={() => router.replace("/(tabs)")} />
      </KeyboardAwareScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { paddingHorizontal: spacing.lg },
  title: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface },
  sub: { fontSize: font.base, color: c.muted, marginTop: spacing.xs, marginBottom: spacing.lg },
}));
