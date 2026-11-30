import { Image } from "expo-image";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import { useAuth } from "@/src/auth";
import { Button } from "@/src/components/Button";
import { LANGUAGES, strings } from "@/src/i18n";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

const HERO = "https://images.unsplash.com/photo-1607619056574-7b8d3ee536b2?fm=jpg&q=60&w=3000&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D";

export default function LanguageScreen() {
  const { language, setLanguage, token } = useAuth();
  const [selected, setSelected] = useState(language ?? "");
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const styles = useStyles();
  const { colors } = useTheme();

  return (
    <View style={styles.root}>
      <ScrollView contentContainerStyle={[styles.content, { paddingTop: insets.top + spacing.md }]}>
        <Image source={{ uri: HERO }} style={styles.hero} contentFit="cover" transition={300} />
        <Text style={styles.brand} testID="app-title">VoiceFarma.AI</Text>
        <Text style={styles.title}>{strings(selected).chooseLanguage}</Text>
        <Text style={styles.sub}>ನಿಮ್ಮ ಭಾಷೆ · अपनी भाषा · உங்கள் மொழி · మీ భాష</Text>
        <View style={styles.list}>
          {LANGUAGES.map((l) => {
            const on = selected === l.code;
            return (
              <Pressable key={l.code} testID={`language-option-${l.code}`} onPress={() => setSelected(l.code)}
                style={({ pressed }) => [styles.row, on && styles.rowOn, pressed && styles.pressed]}
                accessibilityRole="radio" accessibilityState={{ selected: on }}>
                <View style={styles.flex}>
                  <Text style={styles.native}>{l.native}</Text>
                  {l.native !== l.english ? <Text style={styles.english}>{l.english}</Text> : null}
                </View>
                <Ionicons name={on ? "radio-button-on" : "radio-button-off"} size={28}
                  color={on ? colors.brandPrimary : colors.borderStrong} />
              </Pressable>
            );
          })}
        </View>
      </ScrollView>
      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.md }]}>
        <Button testID="language-continue-button" label={strings(selected).continue} disabled={!selected}
          onPress={async () => {
            await setLanguage(selected);
            if (token) router.back();
            else router.replace("/onboarding/login");
          }} />
      </View>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { paddingHorizontal: spacing.lg, paddingBottom: spacing.lg },
  hero: { width: "100%", height: 180, borderRadius: radius.lg, marginBottom: spacing.lg },
  brand: { fontSize: font.base, fontWeight: "800", color: c.brandPrimary, letterSpacing: 1 },
  title: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface, marginTop: spacing.xs },
  sub: { fontSize: font.base, color: c.muted, marginTop: spacing.xs, marginBottom: spacing.lg },
  list: { gap: spacing.sm },
  row: { minHeight: 64, flexDirection: "row", alignItems: "center", paddingHorizontal: spacing.md, borderRadius: radius.md,
    backgroundColor: c.surfaceSecondary, borderWidth: 1.5, borderColor: c.border },
  rowOn: { borderColor: c.brandPrimary, backgroundColor: c.brandTertiary },
  pressed: { opacity: 0.85 },
  flex: { flex: 1 },
  native: { fontSize: font.xl, fontWeight: "700", color: c.onSurface },
  english: { fontSize: font.sm, color: c.muted },
  footer: { paddingHorizontal: spacing.lg, paddingTop: spacing.sm, backgroundColor: c.surface, borderTopWidth: 1, borderTopColor: c.border },
}));
