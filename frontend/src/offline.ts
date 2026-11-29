// Native offline cache: Expo SQLite table whose payloads are AES-encrypted.
// The 256-bit key is generated on the device and kept in secure storage (Keystore/Keychain).
import AES from "crypto-js/aes";
import Hex from "crypto-js/enc-hex";
import Utf8 from "crypto-js/enc-utf8";
import * as Crypto from "expo-crypto";
import * as SQLite from "expo-sqlite";

import { storage } from "@/src/utils/storage";

const KEY_NAME = "offline_cache_key";
let dbPromise: Promise<SQLite.SQLiteDatabase> | null = null;

function toHex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

async function getDb() {
  if (!dbPromise) {
    dbPromise = (async () => {
      const db = await SQLite.openDatabaseAsync("voicefarma.db");
      await db.execAsync(
        "CREATE TABLE IF NOT EXISTS offline_cache (key TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL, updated_at TEXT NOT NULL);",
      );
      return db;
    })();
  }
  return dbPromise;
}

async function getKey(): Promise<string> {
  let key = (await storage.secureGet(KEY_NAME, "")) as string | null;
  if (!key) {
    key = toHex(Crypto.getRandomBytes(32));
    await storage.secureSet(KEY_NAME, key);
  }
  return key;
}

export async function saveOffline(key: string, value: unknown): Promise<void> {
  try {
    const [db, k] = await Promise.all([getDb(), getKey()]);
    const iv = toHex(Crypto.getRandomBytes(16));
    const ct = AES.encrypt(JSON.stringify(value), Hex.parse(k), { iv: Hex.parse(iv) }).toString();
    await db.runAsync(
      "INSERT OR REPLACE INTO offline_cache (key, payload, updated_at) VALUES (?, ?, ?)",
      key, `${iv}:${ct}`, new Date().toISOString(),
    );
  } catch (e) {
    console.warn("[offline] save failed", e);
  }
}

export async function loadOffline<T>(key: string): Promise<{ value: T; updatedAt: string } | null> {
  try {
    const [db, k] = await Promise.all([getDb(), getKey()]);
    const row = await db.getFirstAsync<{ payload: string; updated_at: string }>(
      "SELECT payload, updated_at FROM offline_cache WHERE key = ?", key,
    );
    if (!row) return null;
    const [iv, ct] = row.payload.split(":");
    const plain = AES.decrypt(ct, Hex.parse(k), { iv: Hex.parse(iv) }).toString(Utf8);
    return { value: JSON.parse(plain) as T, updatedAt: row.updated_at };
  } catch (e) {
    console.warn("[offline] load failed", e);
    return null;
  }
}

export async function clearOffline(): Promise<void> {
  try {
    const db = await getDb();
    await db.runAsync("DELETE FROM offline_cache");
  } catch (e) {
    console.warn("[offline] clear failed", e);
  }
}
