import { Tabs } from "expo-router";
import { NativeTabs } from "expo-router/unstable-native-tabs";
import { Platform } from "react-native";
import { Ionicons } from "@react-native-vector-icons/ionicons";

import { useAuth } from "@/src/auth";
import { usesNativeTabs } from "@/src/config";
import { ConversationProvider } from "@/src/context/ConversationContext";
import { strings } from "@/src/i18n";
import { useTheme } from "@/src/theme";

export default function TabsLayout() {
  const { language } = useAuth();
  const t = strings(language);
  const { colors } = useTheme();

  // eslint-disable-next-line react/display-name
  const icon = (name: string) => ({ color, focused }: { color: any; focused: boolean }) => (
    <Ionicons name={(focused ? name : `${name}-outline`) as any} size={26} color={color} />
  );

  const content = usesNativeTabs ? (
    <NativeTabs>
      <NativeTabs.Trigger name="index"><NativeTabs.Trigger.Icon sf="sun.max.fill" /><NativeTabs.Trigger.Label>{t.today}</NativeTabs.Trigger.Label></NativeTabs.Trigger>
      <NativeTabs.Trigger name="medicines"><NativeTabs.Trigger.Icon sf="pills.fill" /><NativeTabs.Trigger.Label>{t.medicines}</NativeTabs.Trigger.Label></NativeTabs.Trigger>
      <NativeTabs.Trigger name="assistant"><NativeTabs.Trigger.Icon sf="mic.fill" /><NativeTabs.Trigger.Label>{t.assistant}</NativeTabs.Trigger.Label></NativeTabs.Trigger>
      <NativeTabs.Trigger name="profile"><NativeTabs.Trigger.Icon sf="person.fill" /><NativeTabs.Trigger.Label>{t.profile}</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    </NativeTabs>
  ) : (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.brandPrimary,
        tabBarInactiveTintColor: colors.muted,
        tabBarStyle: { backgroundColor: colors.surfaceSecondary, borderTopColor: colors.border, ...(Platform.OS === "web" ? { height: 64 } : {}) },
        tabBarItemStyle: { alignSelf: "center" },
        tabBarLabelStyle: { fontSize: 13, fontWeight: "700" },
      }}
    >
      <Tabs.Screen name="index" options={{ title: t.today, tabBarIcon: icon("sunny"), tabBarButtonTestID: "tab-today" }} />
      <Tabs.Screen name="medicines" options={{ title: t.medicines, tabBarIcon: icon("medkit"), tabBarButtonTestID: "tab-medicines" }} />
      <Tabs.Screen name="assistant" options={{ title: t.assistant, tabBarIcon: icon("mic"), tabBarButtonTestID: "tab-assistant" }} />
      <Tabs.Screen name="profile" options={{ title: t.profile, tabBarIcon: icon("person"), tabBarButtonTestID: "tab-profile" }} />
    </Tabs>
  );

  return <ConversationProvider>{content}</ConversationProvider>;
}
