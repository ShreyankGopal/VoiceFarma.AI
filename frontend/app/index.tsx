import { Redirect } from "expo-router";
import { ActivityIndicator, View } from "react-native";

import { useAuth } from "@/src/auth";
import { makeStyles, useTheme } from "@/src/theme";

export default function Index() {
  const { ready, token, profile, language } = useAuth();
  const styles = useStyles();
  const { colors } = useTheme();
  if (!ready) {
    return (
      <View style={styles.center} testID="app-loading">
        <ActivityIndicator size="large" color={colors.brandPrimary} />
      </View>
    );
  }
  if (!language) return <Redirect href="/onboarding/language" />;
  if (!token) return <Redirect href="/onboarding/login" />;
  if (!profile?.name || !profile?.age) return <Redirect href="/onboarding/profile" />;
  return <Redirect href="/(tabs)" />;
}

const useStyles = makeStyles((c) => ({
  center: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: c.surface },
}));
