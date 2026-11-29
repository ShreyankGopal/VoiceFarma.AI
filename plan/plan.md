# VoiceFarma.AI – Voice-First Prescription Companion

An Android-first app that reads a patient's prescription photo, turns it into checked medicine cards and a daily schedule, and answers spoken questions about it.
Patients can speak Kannada, Hindi, Tamil, Telugu, English or a mix, and the app answers out loud in their chosen language.

## Who it's for
- Elderly patients in India who struggle with small print, English-only labels or typing.
- People with chronic illness who take several medicines a day.
- Family members who help a patient set up the app (caregiver accounts come later).

## Core features and experience (Phase 1)
- **Sign up and log in by phone number** with a clearly labelled **Demo OTP mode**: the code is shown on screen, and no real SMS is sent.
- **Language choice** (Kannada, Hindi, Tamil, Telugu, English). It can be changed later in the profile and controls every spoken and written answer.
- **Profile**: name, age, and optional medical history (conditions, allergies).
- **Prescription capture**: take a photo or pick one from the gallery. Sarvam Vision reads the text. The app then pulls out medicine name, dose, how often, how long, before/after food, and doctor/hospital details when they appear.
- **Verify before saving**: unclear or low-confidence fields are highlighted in a warning colour. The patient must check or correct every highlighted field before the prescription can be saved. The app never fills in a guess.
- **Medicine cards**: each verified medicine shows its dose, timing, food instruction and a stock count the patient can edit (for example, "18 tablets left").
- **Daily schedule**: built from verified prescriptions and grouped Morning / Afternoon / Evening / Night, with a big "Taken" or "Skip" button for each dose. Confirming a dose lowers the stock count.
- **Reminders**: local phone notifications at each dose time. Opening a reminder reads it aloud in the patient's language and asks them to confirm the dose.
- **Voice assistant**: tap the mic once and speak; recording stops on its own when the patient goes quiet.
  - The app shows what it heard, and the patient can correct it before it is answered.
  - Answers come only from the patient's own verified prescriptions and are spoken aloud by Sarvam Bulbul. They also appear as text.
  - If a medicine name, dose, quantity or time is unclear, the assistant repeats what it understood and asks "Is that right?" instead of guessing.
  - It does not diagnose. It tells the patient to contact their doctor for anything beyond their prescription.
- **Offline access**: the prescription summary, medicine cards, schedule and dose history are stored on the phone and viewable without internet. Voice questions and photo reading need internet.
- **Privacy**: each patient can only see their own data, both in the app and at the database level. Only the medicine details needed to answer a question are sent to the AI. Name, phone number and age are not sent. Prescription photos are stored privately.
- **Self-hosting package**: Docker setup (database, backend, photo storage), example settings files, synthetic demo patients and prescriptions, a README with step-by-step setup and demo instructions (including connecting a physical Android phone), and basic backend health and integration tests.

## User flow
1. Open the app → choose language → enter phone number → enter the demo OTP shown on screen.
2. Fill in profile (name, age, optional history).
3. Home shows today's doses and a large mic button.
4. Tap "Add prescription" → photo → wait while it is read → review highlighted fields → confirm → medicine cards and schedule are created.
5. At dose time a reminder arrives → open it → hear it → tap "Taken".
6. Any time: tap the mic → ask "When do I take my sugar tablet?" (in any supported language) → check the transcript → hear the answer.

## UI/UX feel
- Large text, high contrast, and big touch targets designed for older eyes and hands.
- Calm, trustworthy healthcare look with warm accents. One clear action per screen.
- The mic is always within reach and shows clear listening, thinking and speaking states.
- Uncertain information is always shown with a clear warning style, never hidden.
- Bottom tabs: **Today**, **Medicines**, **Assistant**, **Profile**.

## Implementation phases
**Phase 1 – Prescription Companion (MVP, built now)**
Everything in "Core features" above. It runs on PostgreSQL in the preview, and the Docker package is provided for self-hosting. The full patient journey is tested with real Sarvam and Gemini calls once keys are entered.

**Phase 2 – Agentic medication management (later)**
- The assistant can take actions by voice: "I took my BP tablet", "I bought 30 more", "remind me at 9", and book appointments. These run through FastMCP tools with Gemini tool calling.
- Reliable background jobs on the server (retries, no duplicate actions).
- Stronger on-device noise suppression and speech detection, which needs an installed app build rather than Expo Go.

**Phase 3 – Caregiver and advanced platform (later)**
- Several prescriptions per patient with conversation memory and summaries, and optional "teach-back" checks.
- Caregiver access with permissions, missed-dose alerts and low-stock alerts.
- Full offline sync, streaming voice, WhatsApp and calendar links, monitoring and scaling.

## Assumptions
- **Gemini** uses your own Gemini API key, and **Sarvam** (Vision, Saaras, Bulbul) uses your own Sarvam API key. Both are entered in a secure card and kept only on the server, never in the app.
- If a key is missing, the app runs in a clearly labelled **Mock mode** with a visible banner. Mock results are never presented as real.
- The language model is the latest recommended Gemini Pro model. Sarvam uses its current models: Vision for reading, Saaras v4 for speech (translate mode to English plus the original transcript), and Bulbul v4 for voice.
- Sarvam Vision reads the prescription text, and Gemini then sorts it into medicine fields and flags anything uncertain.
- A single voice question can be up to about 30 seconds long (a Sarvam limit).
- PostgreSQL runs inside the preview. Emergent's Publish button may not host PostgreSQL, so the Docker package is the supported way to run it on your own server.
- Phase 1 noise handling uses the phone's built-in microphone noise suppression and loudness-based silence detection. Full WebRTC noise suppression and voice detection need a native app build and are planned for Phase 2.
- Notification sounds cannot speak while the app is closed. The spoken reminder plays when the patient opens the notification.
- Demo OTP mode only. Real SMS login is not part of Phase 1.
- Phone storage is protected: sensitive offline records are encrypted with a key kept in the phone's secure storage.
- Each patient has one active profile. Several prescriptions can be added, but the assistant reasons over all verified ones together.
- Synthetic demo data is clearly fake: two sample patients with sample prescriptions.
