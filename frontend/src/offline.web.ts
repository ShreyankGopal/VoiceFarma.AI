// Web preview fallback (the product targets Android; Expo SQLite on web needs special headers).
import { storage } from "@/src/utils/storage";

export async function saveOffline(key: string, value: unknown): Promise<void> {
  await storage.setItem(`offline_${key}`, JSON.stringify({ value, updatedAt: new Date().toISOString() }));
}

export async function loadOffline<T>(key: string): Promise<{ value: T; updatedAt: string } | null> {
  const raw = await storage.getItem(`offline_${key}`, "");
  return raw ? JSON.parse(raw) : null;
}

export async function clearOffline(): Promise<void> {
  await storage.removeItem("offline_snapshot");
}
