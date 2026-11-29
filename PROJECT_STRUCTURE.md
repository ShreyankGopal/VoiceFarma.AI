# VoiceFarma.AI — Project Structure Guide

A map of the codebase: what each folder and important file does, how the pieces talk to each other, and the subtle platform split in the frontend (`*.web.ts` vs `*.ts`).
For product, security and API detail see `PROJECT_HANDOFF.md`. For setup and demo steps see `README.md`.

---

## 1. Big picture

```
 Expo app (frontend/)  ──HTTPS JSON / multipart──▶  FastAPI (backend/, port 8001, routes under /api)
   │  native: SQLite + AES cache,                        │  SQLAlchemy (role vf_app, Row-Level Security)
   │  notifications, mic, camera                         ▼
   │                                                PostgreSQL (db "voicefarma")
   └─ never holds AI keys                           Sarvam REST (Vision, Saaras, Bulbul) + Gemini
```

- **Mobile app:** Expo Router + TypeScript. Every route is a file under `frontend/app/`. Non-route code lives in `frontend/src/`.
- **Backend:** FastAPI app in `backend/app/`. `backend/server.py` is only the entry point that supervisor and uvicorn load.
- **Database:** PostgreSQL. The schema and RLS policies come from Alembic (`backend/alembic/versions/0001_initial.py`). MongoDB from the template is **not used**.

---

## 2. Directory tree (meaningful files only)

Generated and cache folders are left out (see §7).

```
/app
├── PROJECT_HANDOFF.md        Full technical handoff (features, security, API, env, testing history, roadmap)
├── PROJECT_STRUCTURE.md      This file
├── README.md                 Human setup: keys, Docker, Expo on a physical Android phone, demo script
├── TEMPLATE.md               Platform template notes (not project-specific)
├── design_guidelines.json    Design system produced at the start; its colours are copied into frontend/src/theme.ts
├── docker-compose.yml        Self-hosting: db (Postgres 16 + healthcheck + volume), backend, prescription file volume, commented worker
├── .gitignore                Ignores .pgdata/, backend/storage/, caches
├── db/init/01-roles.sh       Docker-only first boot: creates the RLS-restricted runtime role vf_app
├── scripts/preview_postgres.sh  Preview-only recovery: install PG15, start it under supervisor, migrate, seed, restart backend
├── memory/
│   ├── PRD.md                Product requirements + what was built + backlog
│   └── test_credentials.md   Demo phones and how the demo OTP works (read by testing agents)
├── tests/                    Shared fixtures: sample_prescription.jpg, sample_question_kn.wav, extra agent tests
├── test_reports/             JSON reports from testing-agent runs (iteration_1..3)
│
├── backend/
│   ├── server.py             `from app.main import app`  (uvicorn server:app)
│   ├── .env / .env.example   Config + DB credentials (AI keys are injected separately, see §5)
│   ├── Dockerfile            Image: migrate → seed → uvicorn
│   ├── requirements.txt      Full pip freeze of the preview venv
│   ├── requirements.docker.txt  Slim dependency list for the Docker image
│   ├── alembic.ini, alembic/env.py, alembic/script.py.mako
│   ├── alembic/versions/0001_initial.py   Tables, RLS policies, SECURITY DEFINER phone lookup, grants
│   ├── pytest.ini            Template config (forces xdist) → run tests with `-n 0`
│   ├── tests/test_api.py     Core integration tests (health, auth, RLS isolation, intake, verification gate)
│   ├── tests/test_voicefarma_full.py, test_voicefarma_edge.py   Live-AI tests written by the testing agent
│   └── app/
│       ├── main.py           Creates the FastAPI app, /health + /api/health, includes routers, CORS
│       ├── config.py         Settings from env, LANGUAGES, SLOT_TIMES, mock-mode flags, startup validation
│       ├── db.py             Engine, sessions, and the hook that sets `app.patient_id` for RLS each transaction
│       ├── models.py         SQLAlchemy ORM classes (mirror the migration)
│       ├── security.py       Phone normalisation, OTP hashing, JWT, deps `patient_db` / `current_patient`
│       ├── seed.py           Two synthetic demo patients with verified prescriptions (idempotent)
│       ├── routers/
│       │   ├── auth.py           request-otp / verify-otp (demo OTP, lockout, rate limit)
│       │   ├── profile.py        GET/PUT profile (+ profile_out serializer)
│       │   ├── prescriptions.py  scan (background extraction), poll, verify (server-enforced checks), image, delete draft
│       │   ├── medicines.py      medicines, stock patch, schedule, intake, offline snapshot
│       │   └── voice.py          transcribe (Saaras), ask (Gemini + Bulbul), speak (Bulbul)
│       ├── services/
│       │   ├── sarvam.py         HTTP calls to Sarvam Vision / Saaras / Bulbul
│       │   ├── gemini.py         LlmChat wrapper: timeout, retry, fallback model, JSON parsing
│       │   ├── extraction.py     Sarvam output → reviewable draft with uncertainty flags; timing interpretation + non-AI fallback parser
│       │   ├── medication.py     Schedules, doses for a day, transactional intake, de-identified AI context
│       │   └── mock.py           Clearly labelled mock outputs when keys are missing
│       └── agent/tools.py    Level 2 extension point (future FastMCP tools over the same services)
│
└── frontend/
    ├── app.json              Expo config: name, permissions, iOS usage texts, plugins. Bundle ids must not change
    ├── package.json          Dependencies; install ONLY via `yarn expo install <pkg>`
    ├── metro.config.js       PROTECTED, never edit
    ├── .env / .env.example   EXPO_PUBLIC_API_URL (app uses this); template EXPO_* keys are protected
    ├── app/                  ── ROUTES (file = screen) ──
    │   ├── _layout.tsx           Root providers + Stack; scan = full-screen modal, reminder = modal; notification-tap routing
    │   ├── index.tsx             Gatekeeper redirect: language → login → profile → tabs
    │   ├── +html.tsx             Web-only HTML shell (template)
    │   ├── onboarding/language.tsx   Language picker (first screen)
    │   ├── onboarding/login.tsx      Phone → demo OTP (code shown on screen)
    │   ├── onboarding/profile.tsx    First-time profile (uses src/components/ProfileForm)
    │   ├── (tabs)/_layout.tsx        Tab bar: NativeTabs on iOS 26+, JS Tabs elsewhere
    │   ├── (tabs)/index.tsx          Today: doses by slot, Taken/Skip, progress, add prescription
    │   ├── (tabs)/medicines.tsx      Medicine cards with stock +/−, verified prescription summaries
    │   ├── (tabs)/assistant.tsx      Voice assistant (mic orb, transcript review, answer, confirm, replay, typed fallback)
    │   ├── (tabs)/profile.tsx        Profile summary/edit, language switch, reminders card, privacy, logout
    │   ├── scan.tsx                  Photo → upload → poll → highlighted review → verify → save
    │   └── reminder.tsx              Opened from a notification: speaks the reminder, Taken/Skip
    └── src/                  ── NON-ROUTE CODE ──
        ├── theme.ts              Colour tokens + spacing/radius/font; the ONLY source of colours
        ├── config.ts             API_URL, usesNativeTabs
        ├── api.ts                fetch wrapper with Bearer token, upload(), ApiError, shared TS types
        ├── auth.tsx              AuthProvider/useAuth: token, profile, language, signIn/signOut
        ├── i18n.ts               All UI strings in en/hi/kn/ta/te, reasonText(), SLOTS, SLOT_TIMES
        ├── query-client.ts       Shared React Query client
        ├── audio.ts              Play Bulbul base64 audio (platform branch inside, see §4.3)
        ├── offline.ts            NATIVE offline cache (SQLite + AES)     ┐
        ├── offline.web.ts        WEB offline cache (plain storage)      ┘ platform pair, see §4
        ├── notifications.ts      NATIVE local reminders                 ┐
        ├── notifications.web.ts  WEB no-op stubs                        ┘ platform pair
        ├── crypto-js.d.ts        Type shims for crypto-js submodules (no @types package installed)
        ├── hooks/useSnapshot.ts  Loads the snapshot, caches it offline, re-syncs reminders; useHealth
        ├── hooks/useMarkDose.ts  Taken/Skip mutation + optimistic cache update + toasts
        ├── hooks/useVoiceRecorder.ts  expo-audio recorder with loudness-based auto-stop
        ├── components/           Button, Banners (mock/offline), Toast, DoseCard, ProfileForm, error-boundary
        └── utils/                TEMPLATE utilities, reuse them:
            ├── storage/index.ts       NATIVE key-value + secure storage   ┐
            ├── storage/index.web.ts   WEB key-value + "secure" storage    ┘ platform pair
            ├── storage/storage-base.ts  Shared abstract class both implement
            └── upload.ts              uploadForm(): the only correct way to upload files
```

---

## 3. Key files explained in more depth

### Backend

| File | What to know |
|---|---|
| `app/db.py` | An `after_begin` listener runs `set_config('app.patient_id', <id>, true)` at the start of **every** transaction, using `session.info["patient_id"]`. That setting is what the Postgres RLS policies read. A session without a patient id sees zero patient rows. |
| `app/security.py` | `patient_db` gives a request a session scoped to the JWT subject. `current_patient` loads that patient (401 if missing). Every protected route depends on these. |
| `app/routers/auth.py` | Before a patient context exists, login finds the patient through the SECURITY DEFINER function `vf_patient_id_by_phone`. OTP attempts are committed even when the code is wrong (brute-force limit). |
| `app/routers/prescriptions.py` | `POST /scan` saves the file, creates a draft with `extraction.state="processing"` and returns at once. `_run_extraction` runs as a FastAPI BackgroundTask and writes `state="ready"` or `"failed"`. `verify` enforces that every uncertain field is confirmed and every draft medicine is kept or explicitly removed. |
| `app/services/extraction.py` | `THRESHOLD = 0.85` confidence. `build_draft` never invents values. `apply_fallback_timing` handles `1-0-1`, BD, TDS, HS etc. and never resolves `OD`. `uncertain_paths` is the source of truth used by `verify`. |
| `app/services/medication.py` | `record_intake` locks the medicine row (`FOR UPDATE`) and is idempotent per (schedule, date). `ai_context` is the **only** data sent to Gemini (no name, phone, age or ids). |
| `app/services/gemini.py` | Attempt plan: primary, primary, fallback. Each attempt is capped at 30 s and retried only on transient errors. |
| `app/config.py` | Uses `load_dotenv(override=True)` so `.env` edits win over values the platform injected at container start. AI keys are read from the environment at call time. |
| `alembic/versions/0001_initial.py` | Raw SQL. Keep `models.py` in sync by hand if you add a migration. |

### Frontend

| File | What to know |
|---|---|
| `app/index.tsx` | Decides the starting screen from `useAuth()`. If a screen loops back to login, check token storage first. |
| `src/api.ts` | `api()` for JSON, `upload()` for multipart (wraps `uploadForm`). A 401 response triggers a global sign-out. `ApiError.describe` turns FastAPI 422 lists into readable text. |
| `src/hooks/useSnapshot.ts` | `/sync/snapshot` is the single source for Today, Medicines and Reminder screens. On success it is saved offline and reminders are re-scheduled. On failure the cached copy is shown with an Offline banner. |
| `app/scan.tsx` | Polls every 3 s, up to 70 times. A `draftId` ref plus an unmount cleanup delete unsaved drafts. Saving sends `confirmed_fields` and `removed_draft_indexes`, then `router.back()`. |
| `app/(tabs)/assistant.tsx` | A phase state machine (`idle → listening → transcribing → review → thinking → speaking → answered/error`). `question_english` is only sent when the transcript was not edited. |
| `src/i18n.ts` | Every visible UI string. `Strings` type = keys of `en`; the other languages must have the same keys (TypeScript enforces this). |
| `src/theme.ts` | Never put hex colours in `.tsx` files; use `useTheme().colors` or `makeStyles`. |

---

## 4. `*.web.ts` vs `*.ts` — the platform split (read carefully)

### 4.1 How it works

Metro (the Expo bundler) resolves imports **by platform extension**. For `import { x } from "@/src/offline"`:

| Platform | File Metro picks |
|---|---|
| Web preview (browser) | `offline.web.ts` if it exists, else `offline.ts` |
| Android / iOS (Expo Go, builds) | `offline.ts` (Metro would also prefer `offline.android.ts` / `offline.ios.ts`, but none exist here) |

Rules that follow from this:
- **Always import without the extension** (`@/src/offline`, never `@/src/offline.web`). Otherwise you bypass the split.
- **Both files must export the same names with compatible signatures.** TypeScript type-checks callers against the plain `.ts` file only. A function missing from `.web.ts` compiles fine but crashes in the browser.
- **Do not add `Platform.OS` checks inside a paired file.** The file itself already is the platform branch.
- The main reason for the split is **imports**. `offline.ts` imports `expo-sqlite` and `notifications.ts` imports `expo-notifications`. Those modules either don't work in the browser or need special server headers (SQLite web needs COOP/COEP). Keeping them out of the web bundle stops the web preview from crashing.

### 4.2 The three pairs in this project

**a) `src/utils/storage/index.ts` vs `index.web.ts` (template, shared base `storage-base.ts`)**

| | Native (`index.ts`) | Web (`index.web.ts`) |
|---|---|---|
| `getItem/setItem/removeItem` | AsyncStorage | AsyncStorage (its web shim) |
| `secureGet/secureSet/secureRemove` | **expo-secure-store** (Android Keystore / iOS Keychain) | **plain AsyncStorage**, not secure at all |
| Key names | Must match `[A-Za-z0-9._-]`. A key like `auth:token` makes SecureStore throw; the helper swallows the error, so nothing is saved and login silently loops | Any key works, so the web preview **hides** the bug |

Things to know:
- The helpers never throw. A read miss returns the `fallback` argument (required) and a failed write returns `false`.
- Values are JSON-serialised by the helper itself. In `src/auth.tsx` the profile is additionally `JSON.stringify`'d before `setItem` and `JSON.parse`'d after `getItem`. That double serialisation works because a string round-trips, but don't copy the pattern: pass the string or primitive directly.
- Keys used: `auth_token` (secure), `offline_cache_key` (secure), `patient_profile`, `app_language`, `offline_snapshot` (web only).

**b) `src/offline.ts` vs `src/offline.web.ts`**

| | Native | Web |
|---|---|---|
| Store | Expo SQLite DB `voicefarma.db`, table `offline_cache(key, payload, updated_at)` | `storage.setItem("offline_<key>", …)` |
| Encryption | **AES-256-CBC** (crypto-js), random 16-byte IV per write (expo-crypto); 256-bit key generated once and kept in `secureSet("offline_cache_key")`; payload stored as `iv:ciphertext` | **None** (the web preview is not the target platform) |
| Errors | Caught and logged (`console.warn`); load returns `null` | Not caught (storage helpers already never throw) |
| `clearOffline()` | `DELETE FROM offline_cache` (all keys) | Removes only `offline_snapshot`. Fine today because "snapshot" is the only cached key, but **update it if you cache more keys** |

Shared API: `saveOffline(key, value)`, `loadOffline<T>(key) → {value, updatedAt} | null`, `clearOffline()`.

**c) `src/notifications.ts` vs `src/notifications.web.ts`**

| | Native | Web |
|---|---|---|
| Behaviour | Sets the foreground handler at import. Creates the Android channel `medicine-reminders`. Checks and requests permission (`granted/denied/blocked/undetermined` from `canAskAgain`). Schedules one DAILY notification per slot. Routes taps through `data.url` | Every function is a no-op |
| `getReminderPermission()` | Real status | Always returns `"unsupported"` |
| `ReminderPermission` type | No `"unsupported"` member | Adds `"unsupported"` |

The type mismatch is subtle. Callers are type-checked against the native file, which has no `"unsupported"`. `app/(tabs)/profile.tsx` therefore stores the permission in a plain `string` state and checks `perm === "unsupported"` to show "reminders work in the phone app". If you tighten that state's type to `ReminderPermission`, the web branch becomes a type error even though it runs fine. Keep it a string, or add `"unsupported"` to the native type.

### 4.3 Single files that branch at runtime with `Platform.OS`

These are **not** split into two files because both platforms can import their dependencies; only the behaviour differs:

| File | Web | Native |
|---|---|---|
| `src/utils/upload.ts` (template) | Reads the picked file with the browser `fetch` → Blob → FormData, sent with browser `fetch` | Reads `file://` with **`expo/fetch`** and sends with `expo/fetch`. Never build `{uri, name, type}` parts or set `Content-Type`: the web accepts that, but a phone throws "Unsupported FormDataPart implementation" |
| `src/audio.ts` | Plays a `data:audio/wav;base64,…` URI | Sets audio mode (plays in silent mode), writes bytes to a temp `.wav` in `Paths.cache` with expo-file-system, plays the file URI |
| `src/hooks/useVoiceRecorder.ts` | Uploads as `audio/webm`. Metering may be undefined, so there is no auto-stop on silence and the user taps to stop (28 s cap still applies) | Uploads `audio/m4a`. Metering drives auto-stop |
| `app/(tabs)/_layout.tsx` | JS `Tabs` with explicit `height: 64` | iOS 26+: `NativeTabs` (system glass bar). Android / older iOS: JS `Tabs` with no fixed height |
| `src/config.ts` | `usesNativeTabs = false` | `true` only on iOS ≥ 26. Tab screens use it for bottom padding |

### 4.4 Practical consequences for testing

- **The web preview is not proof that native works.**
  - Reminders are no-ops on web.
  - Offline storage there is unencrypted local storage, not SQLite.
  - "Secure" storage on web is plain storage.
  - Microphone metering differs.
  - Uploads take a different code path.
- Validate these on a phone with Expo Go:
  - mic auto-stop
  - Bulbul playback
  - camera capture
  - notifications and the reminder screen
  - the offline banner in airplane mode
  - token persistence after restarting the app
- When adding a new native-only module, create a `foo.ts` + `foo.web.ts` pair (same exports; web = safe stub) instead of importing it directly in a screen.

---

## 5. Configuration and secrets at a glance

- **Backend config:** `backend/.env`. Template with explanations: `backend/.env.example`.
- **AI keys:** `SARVAM_API_KEY` and `GEMINI_API_KEY` are **not** in `.env`. The platform's secret store injects them into the backend process environment. Check them with the `secrets_list` tool; change them with `secrets_request`. Never write them into files or the app.
- **Frontend:** only `EXPO_PUBLIC_API_URL`. Anything `EXPO_PUBLIC_*` is visible inside the app bundle, so it must never contain secrets.
- **Protected, don't edit:**
  - `frontend/metro.config.js`
  - `frontend/eas.json`
  - `EXPO_PACKAGER_PROXY_URL`, `EXPO_PACKAGER_HOSTNAME`, `EXPO_PUBLIC_BACKEND_URL`, `MONGO_URL`
  - `ios.bundleIdentifier` / `android.package` in `app.json`

---

## 6. Request flow examples

**Dose confirmation:**
`DoseCard` → `useMarkDose` → `POST /api/intake` → `record_intake` (locks the row, upserts, adjusts stock) → response → optimistic update of the `["snapshot"]` cache → refetch.

**Prescription scan:**
`scan.tsx` → `upload("/prescriptions/scan")` → draft `processing` → BackgroundTask (Sarvam Vision → `build_draft` → Gemini `interpret_timing` or the fallback parser) → `ready` → app polls → review UI → `POST /verify` → medicines, schedules and reminders rows → snapshot invalidated → reminders re-scheduled on the phone.

**Voice question:**
`useVoiceRecorder` → `POST /voice/transcribe` (two Saaras calls in parallel: codemix + translate) → user edits the transcript → `POST /voice/ask` (`ai_context` + Gemini in the patient's language → Bulbul) → `playBase64`.

---

## 7. Generated, cache and runtime folders (ignore or don't commit)

| Path | What it is |
|---|---|
| `frontend/node_modules/`, `frontend/.metro-cache/`, `frontend/.expo/` | Dependencies and bundler cache |
| `backend/.pytest_cache/`, `__pycache__/` | Python caches |
| `/app/.pgdata/` | Preview PostgreSQL data directory (persists across container resets; gitignored) |
| `backend/storage/` | Uploaded prescription photos in the preview (private; gitignored) |
| `test_reports/`, `tests/*.py` at the root | Testing-agent artefacts |
| `.git/`, `.emergent/` | Platform metadata; never delete |

---

## 8. Common tasks: where to change things

| Task | Files |
|---|---|
| Add a UI string or language | `src/i18n.ts` (add the key to `en`; TypeScript then flags every missing translation) |
| Change reminder times | `backend/app/config.py` `SLOT_TIMES` **and** `frontend/src/i18n.ts` `SLOT_TIMES` (keep both equal) |
| Add a table or column | New Alembic revision (with an RLS policy if it holds patient data) + `models.py` |
| New patient-scoped endpoint | A router using `Depends(patient_db)` / `current_patient`; register it in `app/main.py` |
| New native-only feature | `src/foo.ts` + `src/foo.web.ts` pair, permissions in `app.json` |
| Change Gemini model | `GEMINI_MODEL` / `GEMINI_FALLBACK_MODEL` in `backend/.env` (+ `.env.example`), then restart the backend |
| Preview database gone after a container reset | `bash /app/scripts/preview_postgres.sh`, then `supervisorctl restart backend expo` |
| Run backend tests | `cd /app/backend && API_URL=http://localhost:8001 /root/.venv/bin/pytest -q -n 0 tests/test_api.py` |
