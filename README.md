# VoiceFarma.AI — Multilingual Voice-First Prescription Companion (Level 1)

## Quick Start (Docker)

> **Important:** Ensure no previous Docker volumes for the project exist (e.g., `docker volume rm voicefarma_pgdata voicefarma_prescription_files`).

```bash
# Build and start all services (Postgres, backend, frontend) in one command
docker compose up --build
```

This will:
- Create fresh PostgreSQL data volume.
- Run Alembic migrations automatically.
- Start the FastAPI backend on port 8001.
- Launch the Expo frontend on port 8081.


Android-first Expo app + FastAPI + PostgreSQL. It reads a prescription photo (Sarvam Vision), asks the patient to verify anything uncertain, builds medicine cards and a daily schedule, sends local reminders, and answers spoken questions in Kannada, Hindi, Tamil, Telugu or English (Saaras STT → Gemini → Bulbul TTS).

```
backend/            FastAPI API (app/), Alembic migrations + RLS, seed, tests, Dockerfile
frontend/           Expo (React Native + TypeScript) mobile app  ("mobile" app)
db/init/            Postgres first-boot script (creates RLS-restricted runtime role)
docker-compose.yml  PostgreSQL + backend + persistent prescription storage
```

## 1. Prerequisites
- Docker + Docker Compose v2
- Node 20+, Yarn 1.x, an Android phone with **Expo Go** (Play Store)
- API keys (optional — without them the app runs in clearly labelled **MOCK MODE**):
  - **Sarvam** – https://dashboard.sarvam.ai → API Keys (Vision, Saaras, Bulbul)
  - **Gemini** – https://aistudio.google.com/apikey

## 2. Where each key goes
All secrets live **only** in `backend/.env` (copy from `backend/.env.example`). The mobile app never sees AI keys.

| Variable | Purpose |
|---|---|
| `SARVAM_API_KEY` | Sarvam Vision prescription extraction, Saaras STT, Bulbul TTS |
| `GEMINI_API_KEY` | Gemini answers + timing interpretation (`GEMINI_MODEL`, default `gemini-3.8-flash`) |
| `JWT_SECRET`, `OTP_PEPPER` | Session signing / OTP hashing — `openssl rand -hex 32` |
| `DB_PASSWORD` | Owner role `vf_owner` (migrations, seed) |
| `APP_DB_PASSWORD` | Runtime role `vf_app` (subject to Row-Level Security) |
| `DATABASE_URL` | Runtime connection (host `db` in Docker) |
| `MIGRATIONS_DATABASE_URL` | Owner connection for Alembic |
| `DEMO_OTP_MODE` | `true` shows the OTP on screen, no SMS (demo only) |

`frontend/.env` needs only `EXPO_PUBLIC_API_URL` (see `frontend/.env.example`).

At startup the backend validates config and logs `MOCK MODE` for any missing AI key. `GET /api/health` reports `database` and `integrations.sarvam / gemini = live | mock`; the app shows a yellow MOCK banner.

## 3. Start backend + database
```bash
cp backend/.env.example backend/.env      # fill keys + passwords
export $(grep -E '^(DB_PASSWORD|APP_DB_PASSWORD)=' backend/.env | xargs)
docker compose up -d --build
docker compose logs -f backend            # wait for "Application startup complete"
curl http://localhost:8001/api/health
```
The backend container runs `alembic upgrade head` (tables + RLS policies) and `python -m app.seed` (synthetic data) automatically. Manual run:
```bash
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.seed
```

## 4. Start the Expo app on a physical Android phone
1. Find your computer's LAN IP (`ipconfig` / `ip addr`), e.g. `192.168.1.10`. Phone and computer must be on the same Wi-Fi, port 8001 allowed in the firewall.
2. `cd frontend && cp .env.example .env` and set `EXPO_PUBLIC_API_URL=http://192.168.1.10:8001`
3. `yarn install && npx expo start` → scan the QR code with Expo Go.

> Use HTTPS (reverse proxy such as Caddy/Nginx with TLS) for any non-local deployment.

## 5. Demo script (Level 1 journey)
1. Choose **ಕನ್ನಡ** → number `9900000001` → **Get code** → the demo OTP appears on screen (DEMO OTP MODE label) → verify.
   - Synthetic patients: `9900000001` Lakshmi Devi (Kannada), `9900000002` Ramesh Kumar (Hindi). Any other number creates a new patient and asks for name/age/history.
2. **Today** shows doses by Morning/Afternoon/Evening/Night. Tap **Taken** → stock drops by tablets-per-dose (transactional, idempotent).
3. **Medicines** → change stock with +/−.
4. **Add prescription** → take/choose a photo → Sarvam Vision extracts fields with confidence scores → yellow fields must be **Verify**-ed (save stays disabled; the server also rejects unconfirmed fields) → pick times → **Confirm and save**. Cards and schedule are created.
5. **Assistant** → tap mic → ask e.g. "ಸಕ್ಕರೆ ಮಾತ್ರೆ ಯಾವಾಗ ತೆಗೆದುಕೊಳ್ಳಬೇಕು?" → it auto-stops on silence → correct the transcript if needed → **Ask this** → hears the answer in Kannada. Unclear medicine/dose/time → it reads back and asks "Is that right?".
6. **Profile** → **Turn on reminders** → daily notifications at 08:00/13:00/18:00/21:00. Tapping one opens the reminder screen, which speaks it and offers Taken/Skip.
7. Turn on airplane mode → schedule, cards and summaries still show (encrypted SQLite cache, "Offline" banner).

## 6. Security model
- JWT auth; OTP hashed with HMAC + pepper, 5-minute expiry, 5 attempts, per-phone request throttle.
- PostgreSQL **Row-Level Security** on every patient table (`app.patient_id` set per transaction); the API connects as non-owner `vf_app`. Phone lookup at login uses a `SECURITY DEFINER` function returning only the id.
- Backend also scopes every query to the authenticated patient; dose/stock updates use row locks inside transactions.
- Prescription photos stored in a private volume, served only through `GET /api/prescriptions/{id}/image` with auth.
- AI providers receive only medication facts / the question — never name, phone, age or ids.
- Phone cache encrypted with AES-256 (key in Android Keystore via SecureStore).

## 7. Tests
```bash
docker compose exec backend pytest -q tests/test_api.py      # API_URL defaults to http://localhost:8001
```
Covers health/DB connectivity, auth required, OTP lockout, RLS patient isolation, idempotent intake + stock, verification gate.

## 8. Notes and limits
- Saaras REST accepts up to ~30 s per question; recording auto-stops at 28 s.
- Noise handling: Android's voice-processing mic + loudness-based silence detection. Full WebRTC noise suppression/VAD needs a native build (Level 2).
- Notifications cannot speak while the app is closed; the spoken reminder plays when the notification is opened.
- Real SMS OTP is not part of Level 1.

## 9. Roadmap (extension points already in place)
- **Level 2** – `backend/app/agent/tools.py` holds the FastMCP tool surface (record dose, update stock…) for Gemini tool calling; `docker-compose.yml` has a commented `worker` service for a `SKIP LOCKED` job queue with leases/retries/idempotency.
- **Level 3** – `voice_queries` table stores Q&A for conversational memory/rolling summaries; caregivers, missed-dose and low-stock alerts.
- **Level 4** – offline write sync, streaming voice, WhatsApp/calendar, monitoring.
