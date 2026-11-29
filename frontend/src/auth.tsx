import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { Profile, TOKEN_KEY, setUnauthorizedHandler } from "@/src/api";
import { clearOffline } from "@/src/offline";
import { queryClient } from "@/src/query-client";
import { storage } from "@/src/utils/storage";

const PROFILE_KEY = "patient_profile";
const LANG_KEY = "app_language";

type AuthState = {
  ready: boolean;
  token: string | null;
  profile: Profile | null;
  language: string | null;
  setLanguage: (lang: string) => Promise<void>;
  signIn: (token: string, profile: Profile) => Promise<void>;
  setProfile: (profile: Profile) => Promise<void>;
  signOut: () => Promise<void>;
};

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfileState] = useState<Profile | null>(null);
  const [language, setLang] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      const [t, p, l] = await Promise.all([
        storage.secureGet(TOKEN_KEY, ""),
        storage.getItem(PROFILE_KEY, ""),
        storage.getItem(LANG_KEY, ""),
      ]);
      setToken(t || null);
      setProfileState(p ? (JSON.parse(p) as Profile) : null);
      setLang(l || null);
      setReady(true);
    })();
  }, []);

  const setLanguage = useCallback(async (lang: string) => {
    await storage.setItem(LANG_KEY, lang);
    setLang(lang);
  }, []);

  const setProfile = useCallback(async (p: Profile) => {
    await storage.setItem(PROFILE_KEY, JSON.stringify(p));
    setProfileState(p);
    if (p.language) {
      await storage.setItem(LANG_KEY, p.language);
      setLang(p.language);
    }
  }, []);

  const signIn = useCallback(async (t: string, p: Profile) => {
    await storage.secureSet(TOKEN_KEY, t);
    setToken(t);
    await setProfile(p);
  }, [setProfile]);

  const signOut = useCallback(async () => {
    await storage.secureRemove(TOKEN_KEY);
    await storage.removeItem(PROFILE_KEY);
    await clearOffline();
    queryClient.clear();
    setToken(null);
    setProfileState(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => { signOut(); });
  }, [signOut]);

  const value = useMemo(
    () => ({ ready, token, profile, language, setLanguage, signIn, setProfile, signOut }),
    [ready, token, profile, language, setLanguage, signIn, setProfile, signOut],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
