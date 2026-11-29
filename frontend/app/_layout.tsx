import { QueryClientProvider } from "@tanstack/react-query";
import { Stack, useRouter } from "expo-router";
import { useEffect } from "react";
import { LogBox, StyleSheet } from "react-native";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { KeyboardProvider } from "react-native-keyboard-controller";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { AuthProvider } from "@/src/auth";
import { ErrorBoundary } from "@/src/components/error-boundary";
import { ToastProvider } from "@/src/components/Toast";
import { addReminderTapListener } from "@/src/notifications";
import { useReminderNotifications } from "@/src/hooks/useReminderNotifications";
import { queryClient } from "@/src/query-client";

LogBox.ignoreAllLogs(true);

function ReminderRouter() {
  const router = useRouter();
  useEffect(() => addReminderTapListener((url) => router.push(url as any)), [router]);
  return null;
}

/** Mounts the voice-notification hook once inside the authenticated session. */
function VoiceNotificationRunner() {
  useReminderNotifications();
  return null;
}

export default function RootLayout() {
  return (
    <GestureHandlerRootView style={styles.root}>
      <SafeAreaProvider>
        <ErrorBoundary>
          <QueryClientProvider client={queryClient}>
            <KeyboardProvider>
              <AuthProvider>
                <ToastProvider>
                  <ReminderRouter />
                  <VoiceNotificationRunner />
                  <Stack screenOptions={{ headerShown: false }}>
                    <Stack.Screen name="scan" options={{ presentation: "fullScreenModal" }} />
                    <Stack.Screen name="reminder" options={{ presentation: "modal" }} />
                  </Stack>
                </ToastProvider>
              </AuthProvider>
            </KeyboardProvider>
          </QueryClientProvider>
        </ErrorBoundary>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}

const styles = StyleSheet.create({ root: { flex: 1 } });
