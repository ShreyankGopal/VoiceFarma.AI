import React, { createContext, useCallback, useContext, useState } from "react";
import { VoiceAnswer } from "@/src/api";

export type ConversationState = {
  conversationId: string | null;
  answer: VoiceAnswer | null;
  lastQuestion: string;
  setConversationId: (id: string | null) => void;
  setAnswer: (ans: VoiceAnswer | null) => void;
  setLastQuestion: (q: string) => void;
  clearConversation: () => void;
};

const ConversationCtx = createContext<ConversationState | null>(null);

export function ConversationProvider({ children }: { children: React.ReactNode }) {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [answer, setAnswer] = useState<VoiceAnswer | null>(null);
  const [lastQuestion, setLastQuestion] = useState("");

  const clearConversation = useCallback(() => {
    setConversationId(null);
    setAnswer(null);
    setLastQuestion("");
  }, []);

  return (
    <ConversationCtx.Provider
      value={{
        conversationId,
        answer,
        lastQuestion,
        setConversationId,
        setAnswer,
        setLastQuestion,
        clearConversation,
      }}
    >
      {children}
    </ConversationCtx.Provider>
  );
}

export function useConversation(): ConversationState {
  const ctx = useContext(ConversationCtx);
  if (!ctx) {
    throw new Error("useConversation must be used within a ConversationProvider");
  }
  return ctx;
}
