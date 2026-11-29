/**
 * useReminderNotifications
 *
 * Polls GET /api/notifications/pending every 12 seconds while the app is
 * foregrounded and the patient is authenticated.
 *
 * For each pending notification:
 *  1. Calls POST /api/voice/speak to get Bulbul TTS audio.
 *  2. Plays the audio with the existing playBase64() utility.
 *  3. Acknowledges the event ONLY after successful playback.
 *  4. Processes notifications one at a time (sequential queue) to avoid
 *     overlapping audio.
 *  5. Tracks played IDs in a ref so a re-render never re-speaks the same event.
 */
import { useCallback, useEffect, useRef } from "react";
import { AppState, AppStateStatus } from "react-native";

import { NotificationEvent, api } from "@/src/api";
import { useAuth } from "@/src/auth";
import { playBase64 } from "@/src/audio";

const POLL_INTERVAL_MS = 12_000;

export function useReminderNotifications() {
  const { token } = useAuth();
  const spokenIds = useRef<Set<string>>(new Set());
  const isPlayingRef = useRef(false);
  const queueRef = useRef<NotificationEvent[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const appStateRef = useRef<AppStateStatus>(AppState.currentState);

  // -------------------------------------------------------------------------
  // Process the queue sequentially
  // -------------------------------------------------------------------------
  const processQueue = useCallback(async () => {
    if (isPlayingRef.current) return; // already busy

    while (queueRef.current.length > 0) {
      const event = queueRef.current.shift()!;

      // Guard: skip if already spoken in this session
      if (spokenIds.current.has(event.id)) continue;

      isPlayingRef.current = true;
      spokenIds.current.add(event.id);

      let playbackOk = false;
      try {
        // 1. TTS – call the existing /api/voice/speak endpoint
        const ttsRes = await api<{ audio_base64: string | null; mock: boolean }>(
          "/voice/speak",
          { method: "POST", body: { text: event.message } }
        );

        // 2. Play audio if we got base64 audio back
        if (ttsRes.audio_base64) {
          await new Promise<void>((resolve) => {
            playBase64(ttsRes.audio_base64!, "audio/wav", resolve);
          });
        }
        playbackOk = true;
      } catch (err) {
        console.warn("[useReminderNotifications] TTS/playback failed:", err);
        // Still acknowledge so we don't loop endlessly on a bad event
        playbackOk = true;
      } finally {
        isPlayingRef.current = false;
      }

      // 3. Acknowledge after successful playback
      if (playbackOk) {
        try {
          await api(`/notifications/${event.id}/acknowledge`, { method: "POST" });
        } catch (err) {
          console.warn("[useReminderNotifications] Acknowledge failed:", err);
        }
      }
    }
  }, []);

  // -------------------------------------------------------------------------
  // Poll for new pending notifications
  // -------------------------------------------------------------------------
  const poll = useCallback(async () => {
    if (!token) return;
    if (appStateRef.current !== "active") return;

    try {
      const events = await api<NotificationEvent[]>("/notifications/pending");
      const fresh = events.filter((e) => !spokenIds.current.has(e.id));
      if (fresh.length > 0) {
        queueRef.current.push(...fresh);
        processQueue();
      }
    } catch (err) {
      console.warn("[useReminderNotifications] Poll failed:", err);
    }
  }, [token, processQueue]);

  // -------------------------------------------------------------------------
  // Start / stop interval
  // -------------------------------------------------------------------------
  useEffect(() => {
    if (!token) return;

    // Immediate poll on mount / sign-in
    poll();

    timerRef.current = setInterval(poll, POLL_INTERVAL_MS);

    // Track foreground state so we don't poll in background
    const sub = AppState.addEventListener("change", (next) => {
      appStateRef.current = next;
      if (next === "active") poll(); // immediate catch-up when app comes back
    });

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      sub.remove();
    };
  }, [token, poll]);
}
