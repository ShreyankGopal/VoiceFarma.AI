// Plays Bulbul base64 audio. Native writes a temp file; web uses a data URI.
import { AudioPlayer, createAudioPlayer, setAudioModeAsync } from "expo-audio";
import { File, Paths } from "expo-file-system";
import { Platform } from "react-native";

let current: AudioPlayer | null = null;

export function stopPlayback() {
  try {
    current?.pause();
    current?.remove();
  } catch {}
  current = null;
}

function base64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

export async function playBase64(b64: string, mime = "audio/wav", onEnd?: () => void): Promise<void> {
  stopPlayback();
  let uri: string;
  if (Platform.OS === "web") {
    uri = `data:${mime};base64,${b64}`;
  } else {
    await setAudioModeAsync({ playsInSilentMode: true, allowsRecording: false });
    const file = new File(Paths.cache, `tts-${Date.now()}.wav`);
    file.create({ overwrite: true });
    file.write(base64ToBytes(b64));
    uri = file.uri;
  }
  const player = createAudioPlayer({ uri });
  current = player;
  player.addListener("playbackStatusUpdate", (s) => {
    if (s.didJustFinish) {
      onEnd?.();
      if (current === player) stopPlayback();
    }
  });
  player.play();
}
