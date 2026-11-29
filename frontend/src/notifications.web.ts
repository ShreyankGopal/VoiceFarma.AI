// Web preview: local notifications are a phone feature; these are safe no-ops.
import type { Medicine } from "@/src/api";

export type ReminderPermission = "granted" | "denied" | "blocked" | "undetermined" | "unsupported";

export async function getReminderPermission(): Promise<ReminderPermission> {
  return "unsupported";
}
export async function requestReminderPermission(): Promise<ReminderPermission> {
  return "unsupported";
}
export async function syncReminders(_m: Medicine[], _l: string | null): Promise<void> {}
export function addReminderTapListener(_fn: (url: string) => void): () => void {
  return () => {};
}
