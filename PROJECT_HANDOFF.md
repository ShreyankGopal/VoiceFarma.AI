# VoiceFarma.AI — Project Handoff (for agents and developers)

Read this first. It explains what was built, how it fits together, where everything lives, the decisions made and why, what was tested, the known limits and what comes next.
Companion docs: `README.md` (human setup and demo guide), `memory/PRD.md` (product summary), `memory/test_credentials.md` (logins), `test_reports/iteration_*.json` (test runs).

---

## 1. What the product is

An Android-first, voice-first medication companion for Indian patients (elderly people, people with chronic illness, people on many medicines). It supports Kannada, Hindi, Tamil, Telugu and English, including code-mixed speech.

**Level 1 (built and working):**
- Phone login with a clearly labelled **Demo OTP** mode: the code is returned by the API and shown on screen, and no SMS is sent.
- Language selection, plus a profile with name, age and optional medical history.
- Prescription photo → **Sarvam Vision** schema extraction with per-field confidence → **Gemini** maps timing notation to time slots → review screen.
  - Uncertain fields are highlighted.
  - The patient must verify each one, and the server enforces this.
- Medicine cards with editable stock.
- A daily schedule (Morning / Afternoon / Evening / Night) with Taken / Skip.
  - Each confirmation is transactional and idempotent.
  - Taken lowers stock by units per dose.
- Voice assistant: mic → **Saaras** STT (codemix transcript plus English translation) → patient can correct the transcript → **Gemini** answers only from verified DB data, in the patient's language.
  - If something is unclear, it reads it back and asks for confirmation.
  - **Bulbul** turns the answer into speech.
- Local daily reminders (expo-notifications). Opening one leads to a reminder screen that speaks it and offers Taken / Skip.
- Encrypted offline cache of a snapshot (profile, prescriptions, medicines, today's doses, 14 days of history).
- PostgreSQL Row-Level Security plus backend patient-level authorisation.
- Self-hosting package: docker-compose, Dockerfile, migrations, `.env.example` files, seed data, README, tests.

**Levels 2–4:** extension points only. See §11.

---

## 2. Tech stack

| Layer | Choice |
|---|---|
| Mobile | Expo SDK (see `frontend/package.json`), expo-router, TypeScript, react-native-reanimated, @tanstack/react-query, react-native-keyboard-controller |
| Mobile native modules | expo-audio (record with metering, playback), expo-image-picker, expo-notifications, expo-sqlite, expo-crypto, expo-file-system, expo-haptics, expo-image, @react-native-vector-icons/ionicons, crypto-js (AES) |
| Backend | FastAPI, SQLAlchemy 2.x (sync, psycopg3), Alembic, PyJWT, httpx |
| AI | Sarvam REST (Vision doc-ai extract, Saaras STT, Bulbul TTS) via httpx; Gemini via `emergentintegrations` `LlmChat` using the **user's own** `GEMINI_API_KEY` |
| Database | PostgreSQL. Preview: PG 15 under supervisor. Docker: postgres:16-alpine |

MongoDB is **not used**. The template's mongodb supervisor service still runs but is ignored.

---

## 3. Repository layout

```
/app
├── PROJECT_HANDOFF.md            ← this file
├── README.md                     ← setup, keys, Docker, Expo on a physical Android phone, demo script
├── docker-compose.yml            ← db (healthcheck, pgdata volume) + backend + prescription_files volume + commented worker
├── db/init/01-roles.sh           ← Docker first boot: creates runtime role vf_app (NOSUPERUSER NOBYPASSRLS)
├── scripts/preview_postgres.sh   ← PREVIEW ONLY: installs PG15, initdb in /app/.pgdata, supervisor conf, roles, migrate, seed
├── memory/PRD.md, memory/test_credentials.md
├── tests/sample_prescription.jpg, tests/sample_question_kn.wav, tests/test_iter2_retest.py (testing-agent file)
├── backend/
│   ├── server.py                 ← `from app.main import app` (supervisor runs uvicorn server:app on 0.0.0.0:8001)
│   ├── .env / .env.example       ← all secrets and config (see §6)
│   ├── Dockerfile, requirements.docker.txt (slim deps for Docker), requirements.txt (full pip freeze of preview venv)
│   ├── alembic.ini, alembic/env.py (uses MIGRATIONS_DATABASE_URL), alembic/versions/0001_initial.py
│   ├── pytest.ini (template: xdist -n 2; run serially with `-n 0`)
│   ├── tests/test_api.py (ours), tests/test_voicefarma_full.py, tests/test_voicefarma_edge.py (testing agent)
│   └── app/
│       ├── config.py             ← Settings, LANGUAGES map, SLOT_TIMES; load_dotenv(override=True); mock-mode flags; validate()
│       ├── db.py                 ← engine, SessionLocal, after_begin hook that sets app.patient_id per transaction
│       ├── models.py             ← SQLAlchemy models (mirror the migration)
│       ├── security.py           ← phone normalise, OTP HMAC, JWT make/decode, deps patient_db / current_patient
│       ├── main.py               ← FastAPI app, /health, /api/health, routers, CORS
│       ├── seed.py               ← 2 synthetic patients (idempotent; run as owner role)
│       ├── routers/ auth.py, profile.py, prescriptions.py, medicines.py, voice.py
│       ├── services/ sarvam.py, gemini.py, extraction.py, medication.py, mock.py
│       └── agent/tools.py        ← Level 2 FastMCP extension point (plain functions over the same services)
└── frontend/
    ├── .env (EXPO_PUBLIC_API_URL added; template keys untouched), .env.example (EXPO_PUBLIC_API_URL only)
    ├── app.json                  ← name, permissions (RECORD_AUDIO, CAMERA, POST_NOTIFICATIONS, SCHEDULE_EXACT_ALARM), iOS infoPlist, plugins
    ├── app/
    │   ├── _layout.tsx           ← providers: GestureHandler, SafeArea, ErrorBoundary, QueryClient, KeyboardProvider, Auth, Toast; ReminderRouter; Stack (scan = fullScreenModal, reminder = modal)
    │   ├── index.tsx             ← redirect: language → login → profile → (tabs)
    │   ├── onboarding/ language.tsx, login.tsx, profile.tsx
    │   ├── (tabs)/ _layout.tsx (NativeTabs on iOS 26+, else JS Tabs), index.tsx (Today), medicines.tsx, assistant.tsx, profile.tsx
    │   ├── scan.tsx              ← pick/take photo → upload → poll → review/verify → save
    │   └── reminder.tsx          ← opened from a notification (?slot=morning…), speaks, Taken/Skip
    └── src/
        ├── theme.ts              ← design tokens (light only) from /app/design_guidelines.json; spacing/radius/font
        ├── config.ts             ← API_URL = EXPO_PUBLIC_API_URL; usesNativeTabs
        ├── api.ts                ← fetch wrapper (Bearer token from secure storage), upload() via utils/upload, ApiError (readable 422), shared types
        ├── auth.tsx              ← AuthProvider: token (secure storage), profile + language (storage), signIn/out; 401 → signOut
        ├── i18n.ts               ← all UI strings in en/hi/kn/ta/te, reasonText() maps backend uncertainty reasons, SLOTS, SLOT_TIMES
        ├── offline.ts / offline.web.ts ← SQLite + AES-256-CBC cache (key in SecureStore) / web: plain storage
        ├── notifications.ts / notifications.web.ts ← permission flow, daily per-slot scheduling, tap listener / web no-ops
        ├── audio.ts              ← playBase64 (native: writes a wav to the cache dir; web: data URI), stopPlayback
        ├── hooks/ useSnapshot.ts (snapshot query + offline fallback + reminder sync; useHealth), useMarkDose.ts, useVoiceRecorder.ts (VAD)
        ├── components/ Button, Banners (ModeBanner/OfflineBanner), Toast, DoseCard, ProfileForm, error-boundary (template)
        ├── utils/storage (template: use for ALL key-value storage), utils/upload.ts (template: uploadForm, the only upload path)
        └── crypto-js.d.ts
```

---

## 4. Database (PostgreSQL) and security model

**Migration `alembic/versions/0001_initial.py`** is raw SQL DDL. It creates these tables:

- `patients` (uuid id, phone unique, name, age 1–129, language, medical_history)
- `otp_challenges` (phone, code_hash, expires_at, attempts, consumed). No RLS.
- `prescriptions` (status `draft|verified`, source `sarvam|mock|seed`, doctor/hospital/date, image_path, `extraction` JSONB = the draft)
- `medicines` (name, dosage, frequency, duration_text, duration_days, food_instruction, `slots varchar[]`, units_per_dose, stock_quantity ≥0, start_date, active)
- `medication_schedules` (medicine, slot, time_of_day)
- `intake_records` (schedule_id + scheduled_date UNIQUE → idempotency; status taken|skipped)
- `reminders` (schedule, time_of_day, channel 'local')
- `voice_queries` (question original/English, answer, needs_confirmation, mock). Kept for Level 3 memory.

**RLS:**
- Every patient table has `ENABLE ROW LEVEL SECURITY` with the policy `patient_id = NULLIF(current_setting('app.patient_id', true), '')::uuid` (for `patients` it compares `id`).
- `app/db.py` registers a SQLAlchemy `after_begin` listener that runs `set_config('app.patient_id', <pid>, true)` at the start of **every transaction**, taking the value from `session.info["patient_id"]` (empty if unset).

**Roles:**
- `vf_owner` owns the tables. It runs migrations and the seed, and bypasses RLS because it is the owner (no FORCE).
- `vf_app` is the runtime API role: non-owner, NOSUPERUSER, NOBYPASSRLS, so RLS always applies to it. The migration grants it CRUD on all tables when the role exists.

**Login lookup:** `vf_patient_id_by_phone(text)` is a SECURITY DEFINER function returning only the id. It is used before any patient context exists.

**App-level authorisation:**
- Every protected route uses `patient_db` (a session scoped to the JWT `sub`) and `current_patient`.
- Rows belonging to other patients are invisible, so endpoints return 404.

**Transactions:**
- Intake locks the medicine row with `SELECT … FOR UPDATE`, then upserts the intake record and adjusts stock:
  - repeating the same status changes nothing (`idempotent: true`)
  - taken → skipped restores the stock
- Stock edits also lock the row.
- Verifying a prescription creates the medicines, schedules and reminders in a single commit.

**Files:**
- Prescription photos are stored under `STORAGE_DIR/prescriptions/<patient_id>/<prescription_id>.<ext>`.
- Content type is checked by magic bytes (JPG/PNG/WEBP/PDF), with a 10 MB limit.
- Photos are served only through the authenticated `GET /api/prescriptions/{id}/image` (with a path traversal check and `Cache-Control: private, no-store`).
- A draft's file is deleted when the draft is deleted.

**Auth details:**
- OTP: 6 digits, HMAC-SHA256 with `OTP_PEPPER`, 5-minute TTL, max 5 attempts (the attempt counter commits even when the code is wrong), one request per phone per 10 s (429).
- JWT: HS256 with `JWT_SECRET` and `JWT_EXPIRE_MINUTES`.

**AI privacy:**
- Gemini receives only `ai_context()`: medicine name, dosage, frequency, slots and times, food, duration, stock, today's statuses. It never receives name, phone, age or ids.
- Sarvam receives the photo or audio and the localised text only.

---

## 5. API reference (all routes prefixed `/api`)

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | `{status, database: connected/unreachable, integrations:{sarvam,gemini: live/mock}, demo_otp_mode}` (also bare `/health`) |
| POST | `/auth/request-otp` `{phone}` | Returns `demo_otp` in demo mode, `expires_in`; 429 if requested within 10 s |
| POST | `/auth/verify-otp` `{phone, code, language?}` | Returns `access_token`, `is_new`, `profile_complete`, `patient`. Creates the patient if new. A valid `language` overwrites a returning user's saved language |
| GET/PUT | `/profile` | Fields: name, age, language, medical_history |
| POST | `/prescriptions/scan` multipart `file` | Returns **immediately** with `draft.state="processing"`; extraction runs as a FastAPI BackgroundTask |
| GET | `/prescriptions`, `/prescriptions/{id}` | Poll the second until `draft.state` is `ready` or `failed` |
| POST | `/prescriptions/{id}/verify` | Body: `{doctor_name, hospital_name, prescription_date, medicines:[{draft_index?, name, dosage, frequency, duration_text, duration_days, food_instruction, slots[], units_per_dose, stock_quantity}], confirmed_fields:["doctor_name","medicines.2.slots",…], removed_draft_indexes:[…]}`. See rules below |
| DELETE | `/prescriptions/{id}` | Drafts only (verified → 409) |
| GET | `/prescriptions/{id}/image` | Private image |
| GET | `/medicines`; PATCH `/medicines/{id}/stock` `{stock_quantity}` | |
| GET | `/schedule?day=YYYY-MM-DD` | Doses for the day; respects start_date and duration_days |
| POST | `/intake` `{schedule_id, date, status}` | Returns `{status, stock_quantity, idempotent}` |
| GET | `/sync/snapshot` | Everything the phone caches offline |
| POST | `/voice/transcribe` multipart `file` | `{mock, original_transcript, english_transcript, detected_language}`. Max 8 MB |
| POST | `/voice/ask` `{question, question_english?, language?, speak?}` | `{answer, language, needs_confirmation, mock, audio_base64, audio_mime, tts_mock, audio_error}`. **503 `assistant_unavailable`** if Gemini fails |
| POST | `/voice/speak` `{text, language?}` | Bulbul TTS of text that is already localised (used by reminders) |

**Verify rules (server-side):**
- 409 while the draft is still processing.
- `draft_index` values must be unique and within range.
- Every draft medicine must be either sent back or listed in `removed_draft_indexes`; otherwise 422 `unaccounted`.
- Every uncertain field of each kept draft medicine, and every uncertain top-level field, must appear in `confirmed_fields`; otherwise 422 `unconfirmed`.
- Slots must be in `morning/afternoon/evening/night`.
- Medicines added by hand (`draft_index` null) are typed entirely by the user.

---

## 6. Environment variables (`backend/.env`; template in `backend/.env.example`)

| Variable | Purpose |
|---|---|
| `SARVAM_API_KEY`, `GEMINI_API_KEY` | **Injected by the Emergent secrets system into the process env** (not stored in `.env`). Missing → mock mode. Check with `secrets_list`; never write them into `.env` |
| `GEMINI_MODEL="gemini-3.8-flash"`, `GEMINI_FALLBACK_MODEL="gemini-3.1-flash-lite"` | Google retired `gemini-2.5-flash` for new keys. 3.8-flash often returns 503 "high demand" |
| `SARVAM_TTS_MODEL="bulbul:v3"`, `SARVAM_TTS_SPEAKER="ishita"` | |
| `JWT_SECRET`, `OTP_PEPPER`, `JWT_EXPIRE_MINUTES=43200`, `DEMO_OTP_MODE=true` | Generated with openssl |
| `DB_PASSWORD` (vf_owner), `APP_DB_PASSWORD` (vf_app) | |
| `DATABASE_URL` | `postgresql+psycopg://vf_app:…@localhost:5432/voicefarma` (Docker: host `db`) |
| `MIGRATIONS_DATABASE_URL` | Owner connection (Alembic and seed) |
| `STORAGE_DIR` | Preview `/app/backend/storage`; Docker `/data/storage` |
| `CORS_ORIGINS` | Optional, default `*` |
| `MONGO_URL`, `DB_NAME` | Template leftovers, unused. **Do not modify** (protected) |

**Gotcha:** `config.py` uses `load_dotenv(override=True)`. The platform injected `.env` values into the process env at container start, so without override, edits to `.env` were ignored. The AI keys are not in `.env`, so overriding does not affect them.

**Frontend (`frontend/.env`):**
- `EXPO_PUBLIC_API_URL` is the value used by the code.
- `EXPO_PUBLIC_BACKEND_URL`, `EXPO_PACKAGER_PROXY_URL` and `EXPO_PACKAGER_HOSTNAME` are template keys: protected, never edit.
- No AI keys belong in the mobile app.

---

## 7. AI integration details

**Sarvam (`services/sarvam.py`, header `api-subscription-key`):**

- **Vision:** `POST /doc-ai/v1/job/extract` (multipart: file, JSON `schema`, language en-IN, output_format json, mode basic, Idempotency-Key header).
  - Then it polls `/doc-ai/v1/job/{id}/status` every 2 s and fetches `/results`, which returns `{result, annotations}` with per-field confidence.
  - The schema `PRESCRIPTION_SCHEMA` covers doctor_name, hospital_name, prescription_date and `medicines[]` {name, dosage, frequency, duration, food_instruction}.
  - Overall timeout in the background task is 120 s.
- **Saaras:** `POST /speech-to-text`, model `saaras:v4` (falls back to `saaras:v3` on a model error).
  - **Two parallel calls**: `mode=codemix` for the original transcript and `mode=translate` for English, with language auto-detected.
  - The backend strips codec parameters from the content type (e.g. `audio/webm;codecs=opus` → `audio/webm`).
- **Bulbul:** `POST /text-to-speech` `{text≤2400, target_language_code, speaker, model, pace 0.9}` → `audios[0]` (base64 WAV).
  - Bulbul only speaks text that is already in the target language. It is never used as a translator.

**Extraction pipeline (`services/extraction.py`):**
- `build_draft` turns Sarvam output into `{value, confidence, uncertain, reason}` per field. A field is uncertain if:
  - its confidence is below **0.85**
  - its confidence is missing
  - it is required (name, dosage, frequency) and empty
- Slots start empty and uncertain.
- `interpret_timing` sends Gemini the de-identified frequency, duration and food text and gets back `slots[]`, `duration_days` and `ambiguous`.
  - Slots stay uncertain if the result is ambiguous or empty, or if the frequency itself was uncertain.
- `apply_fallback_timing` (no AI) parses `1-0-1`, `1-1-1`, `0-0-1`, `1-0-0-1`, BD/BID, TDS/TID, HS and QID. It runs when Gemini fails or is missing.
  - It never resolves `OD` (the time is genuinely ambiguous).
  - Pre-filled slots stay **highlighted** for the patient to confirm.
- `uncertain_paths(draft)` is what the server uses to enforce verification.

**Gemini (`services/gemini.py`):**
- Uses `LlmChat(api_key=GEMINI_API_KEY).with_model("gemini", model)` with `stream_message` and accumulates the text.
- Attempt plan: primary, primary, fallback. Each attempt has a 30 s `wait_for`. It retries only on transient errors (503, UNAVAILABLE, 429, RESOURCE_EXHAUSTED, timeout).
- `parse_json` strips code fences and pulls out the first JSON object or array.

**Assistant prompt (`routers/voice.py` SYSTEM):**
- Answer only from the verified data.
- No diagnosis and no dose changes; refer to the doctor for anything else.
- Do not guess: read back and set `needs_confirmation`.
- At most 3 short sentences, written in the patient's language and native script.
- The reply is JSON `{answer, needs_confirmation}`. If it can't be parsed, the raw text is used as the answer.
- "Yes, correct" on the client sends a follow-up question that includes the earlier question and the read-back (truncated). There is no server-side conversation memory yet.

**Mock mode:**
- When a key is missing, `/api/health` reports `mock` and the app shows a yellow MOCK banner (`ModeBanner`).
- Mock extraction returns clearly labelled sample medicines (source `mock`, with a banner on the review screen).
- Mock STT returns no transcript plus a message, and the user types instead.
- Mock answers are prefixed `[MOCK MODE]`. There is no TTS audio in mock mode.

---

## 8. Frontend behaviour notes

**Routing:** `index.tsx` redirects in this order: language chosen? → token? → profile has name and age? → `/(tabs)`.

**Tabs:** NativeTabs only on iOS 26+ (`usesNativeTabs` in `src/config.ts`); everything else uses JS `Tabs`. Tab screens pad the bottom by `usesNativeTabs ? insets.bottom : 0`.

**Snapshot as source of truth:**
- `useSnapshot` fetches `/sync/snapshot`, saves it encrypted (`saveOffline`) and re-syncs the local reminders.
- On a network error it loads the cached copy and shows `OfflineBanner`.
- Mutations (`useMarkDose`, stock edits, scan save) update or invalidate `["snapshot"]`.
- Writes made while offline are **not** queued yet (Level 4).

**Scan (`app/scan.tsx`):**
- Upload uses `upload()` → `uploadForm`.
- It polls `GET /prescriptions/{id}` every 3 s, up to 70 times (~210 s). The server worst case is about 160 s.
- On `failed`, the draft is deleted and a translated error is shown.
- On unmount, an unsaved draft is deleted (`draftId` ref).
- Save sends `confirmed_fields` and `removed_draft_indexes`, then `router.back()`.
- Each uncertain field shows a warning row with a localised reason and a **Verify** button. Save stays disabled until nothing is pending and every medicine has a name, dose and at least one slot.

**Voice (`hooks/useVoiceRecorder.ts`):**
- expo-audio HIGH_QUALITY preset with `isMeteringEnabled`, polled every 150 ms.
- Speech is counted above −42 dB. Recording auto-stops after 1.6 s of silence once speech has started, after 7 s with no speech, or at 28 s maximum.
- On web, metering may be missing, so the patient taps to stop.
- Uploads are `audio/m4a` on native and `audio/webm` on web.
- Permission states (granted, denied, blocked) are handled, with an Open Settings button and a typed-question fallback.

**Assistant (`(tabs)/assistant.tsx`) phases:**
- idle → listening → transcribing → review (editable transcript, English shown if unchanged) → thinking → speaking → answered or error.
- `question_english` is sent only if the transcript wasn't edited.
- Errors of 5xx (or 404) show the translated `assistantDown` message; network errors show `needsInternet`.

**Reminders:**
- One DAILY notification per slot (08:00 / 13:00 / 18:00 / 21:00) listing the medicines due, on Android channel `medicine-reminders`.
- `data.url = /reminder?slot=…`, and the tap is routed in `_layout.tsx`.
- Notifications cannot speak while the app is closed. Speech starts once the reminder screen opens.
- Permission is requested from Profile → Reminders card (pre-explanation, then Open Settings if blocked).

**i18n:** every UI string comes from `strings(language)`. Medicine data from the DB is never translated. Indic text looks spaced oddly in headless screenshots only because the test browser lacks the fonts.

**Theme:** light only. Use tokens from `src/theme.ts`, never hex literals in `.tsx`. Large text and 48–64 px touch targets.

**testIDs:** present on every interactive element in kebab-case (e.g. `login-phone-input`, `dose-taken-morning-0`, `scan-med-2-slots-verify-button`, `assistant-typed-ask-button`).

---

## 9. Preview environment operations (important)

**PostgreSQL in the preview:** the container has no Postgres by default. A **container reset removes the apt install and supervisord state**, which happened once during the build. Run:
```bash
bash /app/scripts/preview_postgres.sh
```
This installs PG15 if missing and initialises `/app/.pgdata` if it doesn't exist (the data persists because it lives under /app and is gitignored). It also:
- writes `/etc/supervisor/conf.d/postgres.conf`
- starts supervisord if needed
- creates the roles and DB with passwords from `backend/.env` (only on a fresh data dir)
- runs `alembic upgrade head` and the seed
- restarts the backend

**Services:**
- Restart with `supervisorctl restart backend expo`.
- Logs: `/var/log/supervisor/backend.err.log` and `postgres.err.log`.
- The backend auto-reloads when files under `/app/backend` change, including tests. Don't edit test files while a long request is running.

**Tests:**
```bash
cd /app/backend && API_URL=http://localhost:8001 /root/.venv/bin/pytest -q -n 0 tests/test_api.py tests/test_voicefarma_full.py
```
22 passed last run. `test_voicefarma_edge.py` was written by the testing agent. `-n 0` is needed because `pytest.ini` forces xdist.

**Manual API check:** request an OTP for 9900000001, read `demo_otp`, verify, then use the Bearer token. Requests for the same phone must be at least 10 s apart.

**Protected / don't touch:**
- `frontend/metro.config.js` and `frontend/eas.json` (Emergent-managed)
- the template `.env` keys (`EXPO_PACKAGER_*`, `EXPO_PUBLIC_BACKEND_URL`, `MONGO_URL`)
- `ios.bundleIdentifier` / `android.package` in app.json

**Package installs:**
- Frontend: only `yarn expo install <pkg>`. `yarn add` is blocked by a command guard; `@types/crypto-js` was therefore replaced by `src/crypto-js.d.ts`.
- Backend: pip install, then `pip freeze > requirements.txt`. Keep `requirements.docker.txt` in sync by hand for Docker.

---

## 10. Testing history

**Manual curl checks against the real services (all passed):**
- Vision read 3 of 3 medicines at confidence 1.0, with OD flagged.
- Saaras: Kannada transcript, English translation, `kn-IN` detected.
- Gemini: Kannada answer, plus a confirmation request for the mismatched-dose question.
- Bulbul: about 570 KB of WAV audio.

**Testing agent iteration 1:**
- Backend passed 21 of 22. The failure was a scan returning 502 because the long synchronous request hit the proxy timeout; scans now run in the background with polling.
- Other findings, all fixed:
  - partial translations
  - a verify bypass via `draft_index` null
  - onboarding language ignored for returning users
  - `router.replace` stacking duplicate screens
  - no Gemini timeout
  - confirm follow-up length
  - generic 422 messages
  - orphan drafts
  - design nits (phone input overflow, 44 px link, progress counting skipped doses, age error, preview cropping)

**Testing agent iteration 2:** all retests passed. Follow-ups, all fixed:
- `/voice/ask` returned 502 (the ingress replaces 502 bodies), so it now returns 503 and the app shows a translated message.
- Times stayed empty when Gemini failed, so the non-AI timing parser was added.
- Poll and timeout limits were aligned.
- Outdated scan tests were updated.
- Toast shortened to 2.5 s; localised date; login hint.

**Test data left behind:** TEST_ patients (e.g. 9718121338 "TEST_UI Edited") and extra `voice_queries` rows on 9900000001. Demo seed data is intact, though today's first dose for 9900000002 may be marked "skipped".

**Not tested in this environment:** microphone recording, notifications and the SQLite encrypted cache (native only, so they need Expo Go on a phone), and the Docker compose stack (Docker isn't available in the preview).

---

## 11. Roadmap and extension points

- **Level 2 (next):**
  - `backend/app/agent/tools.py` already wraps `record_intake` / `doses_for`. Wrap them with FastMCP `@mcp.tool()` and give Gemini tool calling, enabling voice actions: "I took my BP tablet", "I bought 30 more", "remind me at 9", appointments.
  - Add a `jobs` table and `app/worker.py` using `SELECT … FOR UPDATE SKIP LOCKED` with lease expiry, retries and idempotency keys, then enable the commented `worker` service in docker-compose.
  - Native WebRTC noise suppression and VAD need a dev build.
- **Level 3:**
  - multiple prescriptions per patient (already supported in data)
  - conversational memory and rolling summaries (`voice_queries` exists)
  - teach-back checks
  - caregiver accounts and permissions (RLS policies will need a caregiver-link table)
  - missed-dose and low-stock alerts
- **Level 4:** offline write queue and sync, streaming STT/TTS, WhatsApp and calendar, monitoring, scaling.
- **Small known gaps:**
  - Reminder times are fixed per slot (`SLOT_TIMES` in both backend config and `src/i18n.ts`; keep them in sync).
  - No account deletion.
  - No real SMS OTP.
  - Login is phone-only.
  - The Publish button may not host PostgreSQL; the Docker package is the supported self-host route. Use HTTPS (a reverse proxy) outside the LAN.

---

## 12. Demo credentials

| Phone | Patient | Language | Medicines |
|---|---|---|---|
| 9900000001 | Lakshmi Devi (Demo), 68 | kn | Metformin 500mg (morning, night), Amlodipine 5mg (morning), Atorvastatin 10mg (night) |
| 9900000002 | Ramesh Kumar (Demo), 72 | hi | Thyronorm 50mcg (morning), Paracetamol 650mg (morning, afternoon, night; 5 days) |

Any other 10-digit number creates a new patient and goes through profile setup. The OTP is shown on screen (Demo OTP mode).
