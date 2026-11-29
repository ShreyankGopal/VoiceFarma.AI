// Mic recording with loudness-based voice activity detection (auto-stop after silence).
// Uses the phone's built-in voice processing; full WebRTC NS/VAD needs a native build (Level 2).
import {
  AudioModule, RecordingPresets, setAudioModeAsync, useAudioRecorder, useAudioRecorderState,
} from "expo-audio";
import { useCallback, useEffect, useRef, useState } from "react";
import { Linking, Platform } from "react-native";

const SPEECH_DB = -42; // louder than this counts as speech
const SILENCE_MS = 1600; // stop after this much quiet once speech started
const MAX_MS = 28_000; // Saaras REST limit is 30 s
const NO_SPEECH_MS = 7000;

export type MicPermission = "granted" | "denied" | "blocked" | "undetermined";

export function useVoiceRecorder(onDone: (uri: string, mime: string) => void) {
  const recorder = useAudioRecorder({ ...RecordingPresets.HIGH_QUALITY, isMeteringEnabled: true });
  const state = useAudioRecorderState(recorder, 150);
  const [permission, setPermission] = useState<MicPermission>("undetermined");
  const started = useRef(0);
  const heardSpeech = useRef(false);
  const lastLoud = useRef(0);
  const stopping = useRef(false);

  useEffect(() => {
    AudioModule.getRecordingPermissionsAsync().then((p) =>
      setPermission(p.granted ? "granted" : p.status === "undetermined" ? "undetermined" : p.canAskAgain ? "denied" : "blocked"));
  }, []);

  const stop = useCallback(async () => {
    if (stopping.current || !recorder.isRecording) return;
    stopping.current = true;
    await recorder.stop();
    await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
    const uri = recorder.uri;
    stopping.current = false;
    if (uri) onDone(uri, Platform.OS === "web" ? "audio/webm" : "audio/m4a");
  }, [recorder, onDone]);

  const requestPermission = useCallback(async (): Promise<MicPermission> => {
    const p = await AudioModule.requestRecordingPermissionsAsync();
    const next: MicPermission = p.granted ? "granted" : p.canAskAgain ? "denied" : "blocked";
    setPermission(next);
    return next;
  }, []);

  const start = useCallback(async () => {
    await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
    await recorder.prepareToRecordAsync();
    recorder.record();
    started.current = Date.now();
    lastLoud.current = Date.now();
    heardSpeech.current = false;
  }, [recorder]);

  // VAD loop driven by recorder metering updates
  useEffect(() => {
    if (!state.isRecording) return;
    const now = Date.now();
    const level = state.metering;
    if (typeof level === "number" && level > SPEECH_DB) {
      heardSpeech.current = true;
      lastLoud.current = now;
    }
    const elapsed = now - started.current;
    const meteringAvailable = typeof level === "number";
    if (elapsed > MAX_MS) stop();
    else if (meteringAvailable && heardSpeech.current && now - lastLoud.current > SILENCE_MS) stop();
    else if (meteringAvailable && !heardSpeech.current && elapsed > NO_SPEECH_MS) stop();
  }, [state.isRecording, state.metering, state.durationMillis, stop]);

  return {
    isRecording: state.isRecording,
    level: state.metering,
    durationMs: state.durationMillis,
    permission,
    requestPermission,
    openSettings: () => Linking.openSettings(),
    start,
    stop,
  };
}
