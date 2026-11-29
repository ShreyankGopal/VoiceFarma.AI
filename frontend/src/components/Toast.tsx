import React, { createContext, useCallback, useContext, useRef, useState } from "react";
import { Text } from "react-native";
import Animated, { FadeInUp, FadeOutUp } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { font, makeStyles, radius, spacing } from "@/src/theme";

type Kind = "success" | "error" | "info";
const Ctx = createContext<(msg: string, kind?: Kind) => void>(() => {});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toast, setToast] = useState<{ msg: string; kind: Kind } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const insets = useSafeAreaInsets();
  const styles = useStyles();
  const show = useCallback((msg: string, kind: Kind = "info") => {
    if (timer.current) clearTimeout(timer.current);
    setToast({ msg, kind });
    timer.current = setTimeout(() => setToast(null), 2500);
  }, []);
  return (
    <Ctx.Provider value={show}>
      {children}
      {toast ? (
        <Animated.View entering={FadeInUp} exiting={FadeOutUp} style={[styles.toast, styles[toast.kind], { top: insets.top + spacing.xs }]}
          testID="toast-message" pointerEvents="none">
          <Text style={styles.text}>{toast.msg}</Text>
        </Animated.View>
      ) : null}
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);

const useStyles = makeStyles((c) => ({
  toast: { position: "absolute", left: spacing.md, right: spacing.md, padding: spacing.md, borderRadius: radius.md,
    shadowColor: c.shadow, shadowOpacity: 0.15, shadowRadius: 12, shadowOffset: { width: 0, height: 4 }, elevation: 6 },
  success: { backgroundColor: c.success },
  error: { backgroundColor: c.error },
  info: { backgroundColor: c.surfaceInverse },
  text: { color: c.onSurfaceInverse, fontSize: font.base, fontWeight: "700" },
}));
