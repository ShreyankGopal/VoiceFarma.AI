// Local daily reminders with expo-notifications (one per time slot).
import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

import type { Medicine } from "@/src/api";
import { SLOT_TIMES, SLOTS, strings } from "@/src/i18n";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false,
  }),
});

export type ReminderPermission = "granted" | "denied" | "blocked" | "undetermined";

export async function getReminderPermission(): Promise<ReminderPermission> {
  const p = await Notifications.getPermissionsAsync();
  if (p.granted) return "granted";
  if (p.status === "undetermined") return "undetermined";
  return p.canAskAgain ? "denied" : "blocked";
}

export async function requestReminderPermission(): Promise<ReminderPermission> {
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("medicine-reminders", {
      name: "Medicine reminders", importance: Notifications.AndroidImportance.HIGH, sound: "default",
    });
  }
  const p = await Notifications.requestPermissionsAsync();
  if (p.granted) return "granted";
  return p.canAskAgain ? "denied" : "blocked";
}

export async function syncReminders(medicines: Medicine[], language: string | null): Promise<void> {
  try {
    if ((await getReminderPermission()) !== "granted") return;
    const t = strings(language);
    await Notifications.cancelAllScheduledNotificationsAsync();
    for (const slot of SLOTS) {
      const meds = medicines.filter((m) => m.active && m.slots.includes(slot));
      if (!meds.length) continue;
      const [hour, minute] = SLOT_TIMES[slot].split(":").map(Number);
      await Notifications.scheduleNotificationAsync({
        content: {
          title: `${t.reminderTitle} · ${t[slot]}`,
          body: `${t.reminderBody}: ${meds.map((m) => `${m.name} (${m.dosage})`).join(", ")}`,
          data: { url: `/reminder?slot=${slot}` },
          sound: "default",
        },
        trigger: { type: Notifications.SchedulableTriggerInputTypes.DAILY, hour, minute, channelId: "medicine-reminders" },
      });
    }
  } catch (e) {
    console.warn("[reminders] sync failed", e);
  }
}

export function addReminderTapListener(onUrl: (url: string) => void): () => void {
  const last = Notifications.getLastNotificationResponse();
  const lastUrl = last?.notification.request.content.data?.url;
  if (typeof lastUrl === "string") onUrl(lastUrl);
  const sub = Notifications.addNotificationResponseReceivedListener((r) => {
    const url = r.notification.request.content.data?.url;
    if (typeof url === "string") onUrl(url);
  });
  return () => sub.remove();
}
