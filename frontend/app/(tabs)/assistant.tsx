import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, Text, TextInput, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import Animated, { cancelAnimation, useAnimatedStyle, useSharedValue, withRepeat, withSequence, withTiming } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Ionicons } from "@react-native-vector-icons/ionicons";
import * as Haptics from "expo-haptics";

import { api, ApiError, upload, VoiceAnswer } from "@/src/api";
import { playBase64, stopPlayback } from "@/src/audio";
import { useAuth } from "@/src/auth";
import { ModeBanner } from "@/src/components/Banners";
import { Button } from "@/src/components/Button";
import { usesNativeTabs } from "@/src/config";
import { useConversation } from "@/src/context/ConversationContext";
import { useVoiceRecorder } from "@/src/hooks/useVoiceRecorder";
import { strings } from "@/src/i18n";
import { font, makeStyles, radius, spacing, useTheme } from "@/src/theme";

type Phase = "idle" | "listening" | "transcribing" | "review" | "thinking" | "speaking" | "answered" | "error";

export default function AssistantScreen() {
  const { language } = useAuth();
  const t = strings(language);
  const insets = useSafeAreaInsets();
  const bottomChrome = usesNativeTabs ? insets.bottom : 0;
  const styles = useStyles();
  const { colors } = useTheme();

  // Conversation state persisted across tab navigation
  const {
    conversationId,
    answer,
    lastQuestion,
    setConversationId,
    setAnswer,
    setLastQuestion,
    clearConversation,
  } = useConversation();

  const [phase, setPhase] = useState<Phase>(answer ? "answered" : "idle");
  const [question, setQuestion] = useState("");
  const [english, setEnglish] = useState<string | null>(null);
  const [heardOriginal, setHeardOriginal] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [recordingTarget, setRecordingTarget] = useState<"main" | "followup">("main");

  const onRecorded = useCallback(async (uri: string, mime: string) => {
    setPhase("transcribing");
    try {
      const r = await upload<{ mock: boolean; original_transcript: string; english_transcript: string; message?: string }>(
        "/voice/transcribe", { uri, name: mime === "audio/webm" ? "question.webm" : "question.m4a", mimeType: mime });
      if (r.mock) { setNotice(r.message ?? null); setQuestion(""); setEnglish(null); setPhase("review"); return; }
      if (!r.original_transcript.trim()) { setNotice("I could not hear any words. Tap the mic and try again."); setPhase("error"); return; }
      setHeardOriginal(r.original_transcript);
      setQuestion(r.original_transcript);
      setEnglish(r.english_transcript || null);
      setNotice(null);
      setPhase("review");
    } catch (e) {
      setNotice(e instanceof ApiError && e.status < 500 ? e.message : e instanceof ApiError ? t.assistantDown : t.needsInternet);
      setPhase("error");
    }
  }, [t]);

  const rec = useVoiceRecorder(onRecorded);

  useEffect(() => { if (rec.isRecording) setPhase("listening"); }, [rec.isRecording]);
  useEffect(() => () => stopPlayback(), []);

  const startListening = async (isFollowup = false) => {
    Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium).catch(() => {});
    stopPlayback();
    if (!isFollowup) {
      clearConversation();
      setRecordingTarget("main");
    } else {
      setRecordingTarget("followup");
    }
    setNotice(null);
    let perm = rec.permission;
    if (perm !== "granted") perm = await rec.requestPermission();
    if (perm !== "granted") {
      setNotice(perm === "blocked" ? "Microphone is turned off for VoiceFarma. Open Settings to allow it, or type your question below."
        : "VoiceFarma needs the microphone to hear your question. You can also type it below.");
      setPhase("error");
      return;
    }
    try { await rec.start(); } catch { setNotice("Could not start the microphone."); setPhase("error"); }
  };

  const ask = async (text: string, eng: string | null, explicitConvId?: string | null) => {
    if (!text.trim()) return;
    setPhase("thinking");
    setLastQuestion(text);
    const targetConvId = explicitConvId !== undefined ? explicitConvId : (recordingTarget === "followup" ? conversationId : null);
    try {
      // Corrected text no longer matches the English translation, so only send it if unchanged.
      const r = await api<VoiceAnswer>("/voice/ask", {
        method: "POST",
        body: {
          question: text.trim(),
          question_english: text === heardOriginal ? eng : null,
          language,
          conversation_id: targetConvId,
        },
      });
      setAnswer(r);
      if (r.awaiting_response) {
        setConversationId(r.conversation_id);
      } else {
        setConversationId(null);
      }
      if (r.audio_base64) {
        setPhase("speaking");
        await playBase64(r.audio_base64, r.audio_mime ?? "audio/wav", () => setPhase("answered"));
      } else {
        setPhase("answered");
      }
    } catch (e) {
      setNotice(e instanceof ApiError && e.status < 500 && e.status !== 404 ? e.message : e instanceof ApiError ? t.assistantDown : t.needsInternet);
      setPhase("error");
    }
  };

  const confirm = () => ask(
    `Yes, that is correct. (Earlier question: "${lastQuestion.slice(0, 400)}". Your read-back: "${(answer?.answer ?? "").slice(0, 900)}")`,
    null,
    conversationId,
  );

  // Main mic pulsing scale
  const pulse = useSharedValue(1);
  useEffect(() => {
    if (phase === "listening" || phase === "speaking") pulse.value = withRepeat(withTiming(1.12, { duration: 700 }), -1, true);
    else { cancelAnimation(pulse); pulse.value = withTiming(1); }
  }, [phase, pulse]);
  const orbStyle = useAnimatedStyle(() => ({ transform: [{ scale: pulse.value }] }));

  // Follow-up mic tilting / shaking animation designed to catch an elderly user's attention
  const tilt = useSharedValue(0);
  const followupPulse = useSharedValue(1);
  const awaitingFollowup = Boolean(answer?.awaiting_response && (phase === "answered" || phase === "speaking"));

  useEffect(() => {
    if (awaitingFollowup && phase !== "listening") {
      // Gentle rhythmic wobble shake: -14deg -> +14deg -> -10deg -> +10deg -> rest
      tilt.value = withRepeat(
        withSequence(
          withTiming(-14, { duration: 180 }),
          withTiming(14, { duration: 180 }),
          withTiming(-10, { duration: 160 }),
          withTiming(10, { duration: 160 }),
          withTiming(0, { duration: 250 }),
          withTiming(0, { duration: 1200 }),
        ),
        -1,
        false,
      );
      followupPulse.value = withRepeat(
        withSequence(withTiming(1.06, { duration: 600 }), withTiming(1, { duration: 600 })),
        -1,
        true,
      );
    } else {
      cancelAnimation(tilt);
      cancelAnimation(followupPulse);
      tilt.value = withTiming(0);
      followupPulse.value = withTiming(1);
    }
  }, [awaitingFollowup, phase, tilt, followupPulse]);

  const followupIconStyle = useAnimatedStyle(() => ({ transform: [{ rotate: `${tilt.value}deg` }] }));
  const followupButtonStyle = useAnimatedStyle(() => ({ transform: [{ scale: followupPulse.value }] }));

  const stateText = { idle: t.tapToSpeak, listening: t.listening, transcribing: t.transcribing, review: t.youSaid,
    thinking: t.thinking, speaking: t.speaking, answered: t.tapToSpeak, error: t.tapToSpeak }[phase];
  const busy = phase === "transcribing" || phase === "thinking";

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Text style={styles.title}>{t.assistant}</Text>
      </View>
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled"
        contentContainerStyle={[styles.content, { paddingBottom: bottomChrome + spacing.lg }]}>
        <ModeBanner />
        <Text style={styles.state} testID="assistant-state-text">{stateText}</Text>
        <View style={styles.orbWrap}>
          <Animated.View style={[styles.halo, orbStyle, phase === "listening" && recordingTarget === "main" && styles.haloOn]} />
          <Pressable testID="assistant-mic-button" accessibilityLabel={phase === "listening" ? t.stop : t.assistant}
            disabled={busy} onPress={phase === "listening" ? rec.stop : phase === "speaking" ? () => { stopPlayback(); setPhase("answered"); } : () => startListening(false)}
            style={({ pressed }) => [styles.orb, phase === "listening" && recordingTarget === "main" && styles.orbListening, pressed && styles.pressed]}>
            {busy ? <ActivityIndicator size="large" color={colors.onBrandPrimary} />
              : <Ionicons name={phase === "listening" && recordingTarget === "main" || phase === "speaking" ? "stop" : "mic"} size={56} color={colors.onBrandPrimary} />}
          </Pressable>
        </View>
        {phase === "listening" ? <Text style={styles.hint}>{t.stop}: tap again · stops by itself when you pause</Text> : null}

        {notice ? (
          <View style={styles.notice} testID="assistant-notice">
            <Text style={styles.noticeText}>{notice}</Text>
            {rec.permission === "blocked" ? (
              <Button testID="assistant-open-settings-button" label={t.openSettings} variant="outline" compact onPress={rec.openSettings} />
            ) : null}
          </View>
        ) : null}

        {phase === "review" ? (
          <View style={styles.card} testID="assistant-transcript-review">
            <Text style={styles.cardLabel}>{t.youSaid} — you can correct it</Text>
            <TextInput testID="assistant-transcript-input" style={styles.input} value={question} onChangeText={setQuestion} multiline
              placeholder={t.typeQuestion} placeholderTextColor={colors.muted} />
            {english && question === heardOriginal && english !== question ? (
              <Text style={styles.english} testID="assistant-english-transcript">English: {english}</Text>
            ) : null}
            <View style={styles.row}>
              <Button testID="assistant-retry-button" label={t.tryAgain} variant="outline" style={styles.flex} onPress={() => startListening(recordingTarget === "followup")} />
              <Button testID="assistant-ask-button" label={t.askThis} style={styles.flex} disabled={!question.trim()}
                onPress={() => ask(question, english, recordingTarget === "followup" ? conversationId : null)} />
            </View>
          </View>
        ) : null}

        {answer && (phase === "answered" || phase === "speaking" || (phase === "listening" && recordingTarget === "followup")) ? (
          <View style={[styles.card, answer.needs_confirmation && styles.cardWarn]} testID="assistant-answer-card">
            <Text style={styles.answer} testID="assistant-answer-text">{answer.answer}</Text>
            {answer.audio_error ? <Text style={styles.english}>Voice unavailable: {answer.audio_error}</Text> : null}

            {/* Elderly-friendly secondary follow-up microphone card */}
            {answer.awaiting_response ? (
              <View style={styles.followupCard} testID="assistant-followup-card">
                <Text style={styles.followupPrompt}>
                  {answer.needs_confirmation ? t.tapToConfirm : t.tapToAnswer}
                </Text>
                <View style={styles.followupRow}>
                  <Animated.View style={followupButtonStyle}>
                    <Pressable
                      testID="assistant-followup-mic-button"
                      accessibilityLabel={phase === "listening" && recordingTarget === "followup" ? t.stop : t.tapToAnswer}
                      disabled={busy}
                      onPress={phase === "listening" && recordingTarget === "followup" ? rec.stop : () => startListening(true)}
                      style={({ pressed }) => [
                        styles.followupMic,
                        phase === "listening" && recordingTarget === "followup" && styles.followupMicListening,
                        pressed && styles.pressed,
                      ]}
                    >
                      <Animated.View style={followupIconStyle}>
                        <Ionicons
                          name={phase === "listening" && recordingTarget === "followup" ? "stop" : "mic"}
                          size={36}
                          color={colors.onBrandPrimary}
                        />
                      </Animated.View>
                    </Pressable>
                  </Animated.View>
                  <View style={styles.followupTextWrap}>
                    <Text style={styles.followupHeading}>
                      {phase === "listening" && recordingTarget === "followup" ? t.listeningToAnswer : (answer.needs_confirmation ? t.tapToConfirm : t.tapToAnswer)}
                    </Text>
                    <Text style={styles.followupSub}>
                      {phase === "listening" && recordingTarget === "followup" ? t.stop : "👉 Tap to speak your answer"}
                    </Text>
                  </View>
                </View>
              </View>
            ) : null}

            {/* Explicit confirmation Yes/No buttons for write actions */}
            {answer.needs_confirmation ? (
              <>
                <Text style={styles.cardLabel}>{t.isThatRight}</Text>
                <View style={styles.row}>
                  <Button testID="assistant-confirm-no-button" label={t.noCorrect} variant="outline" style={styles.flex}
                    onPress={() => { setQuestion(lastQuestion); setHeardOriginal(null); setPhase("review"); }} />
                  <Button testID="assistant-confirm-yes-button" label={t.yesRight} variant="secondary" style={styles.flex} onPress={confirm} />
                </View>
              </>
            ) : null}

            {answer.audio_base64 ? (
              <Button testID="assistant-replay-button" label={t.replay} icon="volume-high" variant="ghost"
                onPress={() => { setPhase("speaking"); playBase64(answer.audio_base64!, answer.audio_mime ?? "audio/wav", () => setPhase("answered")); }} />
            ) : null}
          </View>
        ) : null}

        {phase !== "review" ? (
          <View style={styles.card}>
            <Text style={styles.cardLabel}>{t.typeQuestion}</Text>
            <TextInput testID="assistant-typed-question-input" style={styles.input} value={phase === "idle" || phase === "answered" || phase === "error" ? question : ""}
              onChangeText={(v) => { setQuestion(v); setHeardOriginal(null); }} placeholder={t.exampleQuestion}
              placeholderTextColor={colors.muted} multiline />
            <Button testID="assistant-typed-ask-button" label={t.askThis} disabled={!question.trim() || busy}
              onPress={() => ask(question, null, answer?.awaiting_response ? conversationId : null)} />
          </View>
        ) : null}
        <Text style={styles.disclaimer}>{t.answersOnly}</Text>
      </KeyboardAwareScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  header: { paddingHorizontal: spacing.lg, paddingBottom: spacing.sm, borderBottomWidth: 1, borderBottomColor: c.border, backgroundColor: c.surface },
  title: { fontSize: font.xxl, fontWeight: "800", color: c.onSurface },
  content: { padding: spacing.md, gap: spacing.md },
  state: { fontSize: font.xl, fontWeight: "800", color: c.onSurface, textAlign: "center", marginTop: spacing.sm },
  orbWrap: { alignItems: "center", justifyContent: "center", height: 200 },
  halo: { position: "absolute", width: 180, height: 180, borderRadius: 90, backgroundColor: c.brandTertiary },
  haloOn: { backgroundColor: c.errorSoft },
  orb: { width: 140, height: 140, borderRadius: 70, backgroundColor: c.brandPrimary, alignItems: "center", justifyContent: "center",
    shadowColor: c.shadow, shadowOpacity: 0.25, shadowRadius: 16, shadowOffset: { width: 0, height: 6 }, elevation: 6 },
  orbListening: { backgroundColor: c.error },
  pressed: { opacity: 0.85 },
  hint: { textAlign: "center", color: c.muted, fontSize: font.base },
  notice: { backgroundColor: c.warningSoft, borderRadius: radius.md, padding: spacing.md, gap: spacing.sm, borderWidth: 1, borderColor: c.warning },
  noticeText: { fontSize: font.base, color: c.onSurface, fontWeight: "600" },
  card: { backgroundColor: c.surfaceSecondary, borderRadius: radius.lg, padding: spacing.md, gap: spacing.sm, borderWidth: 1, borderColor: c.border },
  cardWarn: { borderColor: c.warning, borderWidth: 2, backgroundColor: c.warningSoft },
  cardLabel: { fontSize: font.base, fontWeight: "700", color: c.muted },
  input: { minHeight: 64, borderRadius: radius.md, borderWidth: 1.5, borderColor: c.borderStrong, backgroundColor: c.surface,
    padding: spacing.sm, fontSize: font.lg, color: c.onSurface, textAlignVertical: "top" },
  english: { fontSize: font.sm, color: c.muted },
  row: { flexDirection: "row", gap: spacing.sm },
  flex: { flex: 1 },
  answer: { fontSize: font.xl, lineHeight: 32, color: c.onSurface, fontWeight: "600" },
  disclaimer: { fontSize: font.sm, color: c.muted, textAlign: "center" },

  // Elderly-friendly follow-up mic card styling
  followupCard: {
    backgroundColor: c.surface,
    borderRadius: radius.md,
    padding: spacing.md,
    marginTop: spacing.xs,
    borderWidth: 2,
    borderColor: c.brandPrimary,
    gap: spacing.sm,
  },
  followupPrompt: {
    fontSize: font.base,
    fontWeight: "700",
    color: c.brandPrimary,
  },
  followupRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
  },
  followupMic: {
    width: 68,
    height: 68,
    borderRadius: 34,
    backgroundColor: c.brandPrimary,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: c.shadow,
    shadowOpacity: 0.3,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 4 },
    elevation: 5,
  },
  followupMicListening: {
    backgroundColor: c.error,
  },
  followupTextWrap: {
    flex: 1,
    gap: 2,
  },
  followupHeading: {
    fontSize: font.lg,
    fontWeight: "800",
    color: c.onSurface,
  },
  followupSub: {
    fontSize: font.sm,
    color: c.muted,
    fontWeight: "600",
  },
}));
