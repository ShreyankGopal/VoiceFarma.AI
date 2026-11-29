# VoiceFarma.AI — PRD

## Original problem statement
Android-first Expo (React Native + TS) app + FastAPI + PostgreSQL (no MongoDB) multilingual voice-first healthcare assistant for Indian patients (elderly, chronic illness, multiple medicines). Kannada/Hindi/Tamil/Telugu/English incl. code-mixed speech. Pipeline: Mic → preprocessing → Sarvam Saaras STT (translate + original) → Gemini (answers in patient's language from verified DB data) → Sarvam Bulbul TTS. Level 1 now (prescription companion); Levels 2–4 prepared only. Docker compose, Alembic migrations + RLS, .env.examples, synthetic seed, README, tests mandatory.

## Architecture
- backend/app: config (env validation, mock mode), db (RLS context per transaction), models (SQLAlchemy), security (JWT + demo OTP), routers (auth, profile, prescriptions, medicines/schedule/intake/snapshot, voice), services (sarvam, gemini w/ retry+fallback model, extraction, medication, mock), agent/tools.py (Level 2 FastMCP extension point), seed.py
- Alembic 0001: tables patients, otp_challenges, prescriptions, medicines, medication_schedules, intake_records, reminders, voice_queries; RLS policies; SECURITY DEFINER phone lookup; runtime role vf_app (non-owner)
- Preview: PostgreSQL 15 under supervisor, data in /app/.pgdata (scripts/preview_postgres.sh re-installs after container reset)
- frontend: expo-router, tabs Today/Medicines/Assistant/Profile, onboarding (language, login, profile), scan modal, reminder modal; expo-audio (record w/ metering VAD, playback), expo-image-picker, expo-notifications (daily local reminders), expo-sqlite + AES (offline cache), full 5-language UI strings
- docker-compose.yml (db w/ healthcheck + named volume, backend, prescription_files volume, commented worker), backend/Dockerfile, db/init/01-roles.sh

## Implemented (2026-11-27)
- Phone + DEMO OTP login (hashed, expiry, 5-attempt lock, throttle), language picker, profile
- Prescription scan: background Sarvam Vision schema extraction w/ confidence → Gemini timing interpretation (+ deterministic notation fallback) → review screen with highlighted uncertain fields, server-enforced verification
- Medicine cards with editable stock, daily schedule by slot, Taken/Skip (transactional, idempotent, stock adjust)
- Voice assistant: record → Saaras codemix + translate → transcript correction → Gemini (de-identified context, read-back confirmation) → Bulbul audio; typed fallback
- Local reminders + spoken reminder screen; encrypted offline snapshot
- All integrations LIVE & tested (Sarvam Vision/Saaras/Bulbul, Gemini gemini-3.8-flash with fallback gemini-3.1-flash-lite)
- 22 backend tests passing; testing agent iterations 1–2 passed

## Preview recovery (2026-11-27)
- Container reset removed the PostgreSQL install and stopped services (502). Ran scripts/preview_postgres.sh: reinstalled PG15, reused persisted /app/.pgdata, migrated + seeded; restarted backend + expo. Verified by testing agent iteration 3 (all checks passed, data intact).
- Note: when gemini-3.8-flash stalls, the first answer can take ~40 s (30 s timeout, then fallback model). Lowering the timeout in app/services/gemini.py would shorten this.

## Backlog
- P1: Level 2 — FastMCP tools + Gemini tool calling (voice "I took my BP tablet", stock refill, reminder times, appointments); SKIP LOCKED worker
- P1: Custom reminder times per slot; offline dose queue sync
- P2: Level 3 caregivers, missed-dose / low-stock alerts, conversation memory, teach-back
- P2: Native WebRTC noise suppression/VAD (dev build), streaming voice, WhatsApp/calendar
