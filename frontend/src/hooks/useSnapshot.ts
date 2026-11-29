import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api, Health, Snapshot } from "@/src/api";
import { useAuth } from "@/src/auth";
import { syncReminders } from "@/src/notifications";
import { loadOffline, saveOffline } from "@/src/offline";

export const SNAPSHOT_KEY = ["snapshot"];

/** Live snapshot from the backend, cached encrypted on the phone; falls back to the cache offline. */
export function useSnapshot() {
  const { token, language } = useAuth();
  const [offline, setOffline] = useState<{ value: Snapshot; updatedAt: string } | null>(null);
  const query = useQuery({
    queryKey: SNAPSHOT_KEY,
    enabled: !!token,
    retry: 1,
    queryFn: async () => {
      const snap = await api<Snapshot>("/sync/snapshot");
      saveOffline("snapshot", snap);
      syncReminders(snap.medicines, language);
      return snap;
    },
  });

  useEffect(() => {
    if (query.isError && !offline) loadOffline<Snapshot>("snapshot").then(setOffline);
    if (query.isSuccess && offline) setOffline(null);
  }, [query.isError, query.isSuccess, offline]);

  return {
    data: query.data ?? offline?.value,
    isOffline: !query.data && !!offline,
    offlineSince: offline?.updatedAt,
    isLoading: query.isLoading,
    isError: query.isError && !offline,
    error: query.error,
    refetch: query.refetch,
    isRefetching: query.isRefetching,
  };
}

export function useHealth() {
  return useQuery({ queryKey: ["health"], queryFn: () => api<Health>("/health"), staleTime: 60_000 });
}
