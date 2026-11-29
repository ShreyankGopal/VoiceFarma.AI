import { API_URL } from "@/src/config";
import { storage } from "@/src/utils/storage";
import { uploadForm, LocalFile } from "@/src/utils/upload";

export const TOKEN_KEY = "auth_token";

export class ApiError extends Error {
  status: number;
  detail: any;
  constructor(status: number, detail: any) {
    super(ApiError.describe(status, detail));
    this.status = status;
    this.detail = detail;
  }
  static describe(status: number, detail: any): string {
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail[0]?.msg) {
      const field = detail[0].loc?.[detail[0].loc.length - 1];
      return `${field ? `${field}: ` : ""}${String(detail[0].msg).replace(/^Value error, /, "")}`;
    }
    return detail?.message || `Request failed (${status})`;
  }
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

async function authHeaders(): Promise<Record<string, string>> {
  const token = await storage.secureGet(TOKEN_KEY, "");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function handle<T>(res: Response): Promise<T> {
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && onUnauthorized) onUnauthorized();
    throw new ApiError(res.status, body?.detail ?? body);
  }
  return body as T;
}

export async function api<T = any>(path: string, options: { method?: string; body?: any } = {}): Promise<T> {
  const res = await fetch(`${API_URL}/api${path}`, {
    method: options.method ?? "GET",
    headers: { "Content-Type": "application/json", ...(await authHeaders()) },
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  return handle<T>(res);
}

export async function upload<T = any>(path: string, file: LocalFile): Promise<T> {
  const res = await uploadForm(`${API_URL}/api${path}`, { files: { file }, headers: await authHeaders() });
  return handle<T>(res as unknown as Response);
}

// ---- Types ---------------------------------------------------------------
export type Slot = "morning" | "afternoon" | "evening" | "night";
export type Profile = { id: string; phone: string; name: string | null; age: number | null; language: string; medical_history: string | null };
export type Medicine = {
  id: string; prescription_id: string; name: string; dosage: string; frequency: string | null; duration_text: string | null;
  duration_days: number | null; food_instruction: string | null; slots: Slot[]; units_per_dose: number; stock_quantity: number;
  start_date: string | null; end_date: string | null; active: boolean;
};
export type Dose = {
  schedule_id: string; medicine_id: string; medicine_name: string; dosage: string; food_instruction: string | null;
  slot: Slot; time: string; status: "pending" | "taken" | "skipped"; stock_quantity: number; units_per_dose: number; date: string;
};
export type DraftField = { value: string | null; confidence: number | null; uncertain: boolean; reason: string | null };
export type DraftMedicine = {
  name: DraftField; dosage: DraftField; frequency: DraftField; duration: DraftField; food_instruction: DraftField;
  slots: { value: Slot[]; uncertain: boolean; reason: string | null }; duration_days: number | null;
};
export type Draft = {
  state: "processing" | "ready" | "failed"; error?: string;
  source: "sarvam" | "mock"; doctor_name: DraftField; hospital_name: DraftField; prescription_date: DraftField;
  medicines: DraftMedicine[]; warning?: string;
};
export type Prescription = {
  id: string; status: "draft" | "verified"; source: string; doctor_name: string | null; hospital_name: string | null;
  prescription_date: string | null; has_image: boolean; created_at: string; draft: Draft | null; medicines: Medicine[] | null;
};
export type Snapshot = {
  generated_at: string; profile: Profile; prescriptions: Prescription[]; medicines: Medicine[];
  today: { date: string; doses: Dose[] }; history: { date: string; medicine_name: string; status: string }[];
};
export type Health = { status: string; database: string; integrations: { sarvam: "live" | "mock"; gemini: "live" | "mock" }; demo_otp_mode: boolean };
export type VoiceAnswer = {
  answer: string;
  language: string;
  conversation_id: string;
  awaiting_response: boolean;
  needs_confirmation: boolean;
  pending_action_id: string | null;
  mock: boolean;
  audio_base64: string | null;
  audio_mime: string | null;
  audio_error: string | null;
};

export type NotificationEvent = {
  id: string;
  reminder_id: string;
  scheduled_dose_id: string;
  title: string;
  message: string;
  status: "pending" | "acknowledged";
  created_at: string;
};
