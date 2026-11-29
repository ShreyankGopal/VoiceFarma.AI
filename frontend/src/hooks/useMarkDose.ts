import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, Dose, Snapshot } from "@/src/api";
import { useToast } from "@/src/components/Toast";
import { useAuth } from "@/src/auth";
import { SNAPSHOT_KEY } from "@/src/hooks/useSnapshot";
import { strings } from "@/src/i18n";

/** Confirms a dose (transactional on the server) and updates the cached snapshot. */
export function useMarkDose() {
  const qc = useQueryClient();
  const toast = useToast();
  const t = strings(useAuth().language);
  return useMutation({
    mutationFn: (v: { dose: Dose; status: "taken" | "skipped" }) =>
      api<{ status: string; stock_quantity: number }>("/intake", {
        method: "POST", body: { schedule_id: v.dose.schedule_id, date: v.dose.date, status: v.status },
      }),
    onSuccess: (res, v) => {
      qc.setQueryData<Snapshot>(SNAPSHOT_KEY, (old) => old && {
        ...old,
        today: { ...old.today, doses: old.today.doses.map((d) => d.schedule_id === v.dose.schedule_id
          ? { ...d, status: res.status as Dose["status"] }
          : d.medicine_id === v.dose.medicine_id ? { ...d, stock_quantity: res.stock_quantity } : d)
          .map((d) => d.medicine_id === v.dose.medicine_id ? { ...d, stock_quantity: res.stock_quantity } : d) },
        medicines: old.medicines.map((m) => m.id === v.dose.medicine_id ? { ...m, stock_quantity: res.stock_quantity } : m),
      });
      qc.invalidateQueries({ queryKey: SNAPSHOT_KEY });
      toast(v.status === "taken" ? t.doseRecorded : t.doseSkipped, v.status === "taken" ? "success" : "info");
    },
    onError: () => toast(t.needsInternet, "error"),
  });
}
