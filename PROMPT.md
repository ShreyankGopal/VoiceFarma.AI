# PROMPT.md — Your Brief for Continuing VoiceFarma.AI

You're picking up a project that **works**. Level 1 of VoiceFarma.AI, a voice-first medication companion for elderly Indian patients, runs end to end on real services:
- Sarvam Vision reads prescription photos.
- Saaras understands Kannada and code-mixed speech.
- Gemini answers only from the patient's verified prescriptions.
- Bulbul speaks the answer back in the patient's language.

Every one of these was tested live, not mocked. Three rounds of full-app testing passed, and 22 backend tests are green.

Almost every problem below was solved in minutes once someone **read the log, found the real cause, and fixed that** rather than the symptom. You have the logs, the scripts and this guide. Debugging here mostly comes down to doing that step by step.

---

## 1. Read these first (about 10 minutes)

1. `PROJECT_STRUCTURE.md`: the code map and the `.web.ts` vs `.ts` platform split. Read §4 carefully.
2. `PROJECT_HANDOFF.md`: the security model (RLS), API contract, env vars, AI pipeline, testing history.
3. `memory/test_credentials.md`: demo logins (`9900000001` Kannada, `9900000002` Hindi; the OTP is shown on screen).
4. `memory/PRD.md`: what's done and the prioritised backlog.

---

## 2. First five minutes of every session: health check

The preview container **can be reset at any time**. When that happens PostgreSQL and supervisord disappear and the preview shows **502**. Check before you assume anything is broken in the code:

```bash
pgrep -x supervisord >/dev/null && echo "supervisord up" || echo "supervisord DOWN"
ls /usr/lib/postgresql/15/bin/postgres 2>/dev/null || echo "postgres NOT installed"
curl -s -m 5 localhost:8001/api/health || echo "backend down"
```

If anything is down, run the recovery script (about 2 minutes; your data survives in `/app/.pgdata`):
```bash
bash /app/scripts/preview_postgres.sh > /tmp/pgsetup.log 2>&1 &   # run in background, apt is slow
sleep 100; tail -5 /tmp/pgsetup.log                               # expect "postgres ready"
supervisorctl restart backend expo
curl -s localhost:8001/api/health   # want: database "connected", sarvam/gemini "live"
```

`integrations: mock` means an AI key is missing. Check with the `secrets_list` tool, never by grepping `.env` (the keys aren't stored there). If a key exists but isn't picked up, restart the backend.

---

## 3. Debugging playbook (symptom → where to look)

| Symptom | First move | Usual cause |
|---|---|---|
| Preview shows 502 / blank | §2 health check | Container reset; Postgres or supervisord gone |
| `/api/...` returns 502 and the body is HTML | `tail -n 80 /var/log/supervisor/backend.err.log` | Backend crashed on import, or the request took longer than the proxy allows (~60 s). **The ingress replaces 502 bodies**, so the app never sees your error message |
| Assistant says "busy" | grep `503\|UNAVAILABLE\|Gemini` in backend.err.log | Gemini overloaded. The fallback model normally takes over, but the first answer can take ~40 s |
| Scan never finishes / "could not read" | GET `/api/prescriptions/{id}` → check `draft.state` / `draft.error`; logs `voicefarma.prescriptions` | Sarvam job failed or timed out (120 s cap) |
| User stuck on login / logged out | Check `storage.secureGet("auth_token")` and the key name | SecureStore rejects keys with `:` or `/` **on phones only** |
| Data from another patient missing, 404 | Expected behaviour | RLS: rows from other patients are invisible |
| A query unexpectedly returns 0 rows | Is the session from `patient_db` / `session_for(pid)`? | No `app.patient_id` was set → RLS hides everything |
| Works on web, breaks on phone | `PROJECT_STRUCTURE.md` §4 | Paired `.web.ts` file differs, or uploads didn't go through `uploadForm` |
| Change in `.env` ignored | `tr '\0' '\n' < /proc/$(pgrep -f "uvicorn server:app"\|head -1)/environ \| grep NAME` | The platform injects env at container start (fixed with `load_dotenv(override=True)`) |
| UI change not visible | `sudo supervisorctl restart expo` | Metro cache |

**Useful commands:**
```bash
tail -n 100 /var/log/supervisor/backend.err.log          # backend errors + our named loggers (voicefarma.*)
tail -n 50  /var/log/supervisor/postgres.err.log
supervisorctl status
cd /app/frontend && npx tsc --noEmit -p . 2>&1 | grep -v node_modules   # catches what the linter misses
su postgres -c "psql -h /tmp -d voicefarma -c 'select phone,name from patients'"   # owner view (bypasses RLS)
```

**Quick API session (respect the 10 s OTP throttle per phone):**
```bash
B=localhost:8001/api
OTP=$(curl -s -X POST $B/auth/request-otp -H 'content-type: application/json' -d '{"phone":"9900000001"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['demo_otp'])")
T=$(curl -s -X POST $B/auth/verify-otp -H 'content-type: application/json' -d "{\"phone\":\"9900000001\",\"code\":\"$OTP\"}" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s $B/schedule -H "Authorization: Bearer $T"
```

---

## 4. Errors already solved (with the reasoning behind each fix)

These were real problems during the build. Each one is fixed, but knowing why they happened will save you hours.

1. **The container reset wiped PostgreSQL** (502 everywhere; `unix:///var/run/supervisor.sock no such file`).
   - Cause: apt packages and `/var/lib` don't survive a reset, but `/app` does.
   - Fix: the data dir moved to `/app/.pgdata`, and `scripts/preview_postgres.sh` reinstalls, starts supervisord if needed, migrates and seeds idempotently.
2. **`gemini-2.5-flash` returned 404 NOT_FOUND.**
   - Cause: Google retired it for new keys.
   - Fix: list the models the key can actually use, then pick from that list:
     `curl "https://generativelanguage.googleapis.com/v1beta/models?key=$KEY"` (read the key from the process env and never print it).
     Then probe each candidate with a tiny generateContent call. That is how `gemini-3.8-flash` (primary) and `gemini-3.1-flash-lite` (fallback) were chosen.
3. **Changing `GEMINI_MODEL` in `.env` did nothing.**
   - Cause: the process env already held the old value, injected at container start, and `load_dotenv` doesn't override by default. This was proven by reading `/proc/<pid>/environ`.
   - Fix: `load_dotenv(..., override=True)`.
4. **Gemini 503 "high demand", over and over.**
   - Fix: `services/gemini.py` now retries only on transient errors, caps each attempt at 30 s, then switches to the fallback model.
   - Extra protection: extraction has a non-AI timing parser (`apply_fallback_timing`), so scans still produce useful drafts while Gemini is down.
5. **Prescription scan returned 502 (synchronous Sarvam job ~40 s, hitting the proxy timeout).**
   - Fix: a background task plus `draft.state` polling.
   - Lesson: **any AI call that might take more than ~20 s must be async with polling.**
6. **`/voice/ask` errors reached the app as a generic 502.**
   - Cause: the ingress replaces 502 bodies.
   - Fix: return **503** with a code (`assistant_unavailable`) and show a translated message on the client.
7. **Wrong OTP attempts weren't counted.**
   - Cause: raising `HTTPException` inside `with db.begin():` rolled back the attempt increment.
   - Fix: commit first, then raise. Watch for this in any "count failures" logic.
8. **Verification could be bypassed** by sending draft medicines with `draft_index: null`.
   - Fix: the server now requires every draft medicine to be either kept (and confirmed) or listed in `removed_draft_indexes`.
   - Lesson: enforce safety rules on the server, not just in the UI.
9. **Tests failed with 429.**
   - Cause: the OTP throttle is 1 request per phone per 10 s.
   - Fix: tests cache tokens per phone. Also run pytest with **`-n 0`**, because `pytest.ini` forces xdist.
10. **The backend restarted mid-test.**
    - Cause: uvicorn auto-reloads when any file under `/app/backend` changes, including test files.
    - Fix: don't edit backend files while a long request is running; put scratch tests in `/app/tests`.
11. **`yarn add` was blocked** ("cmd-guard: blocked yarn").
    - Fix: use `yarn expo install <pkg>` only. `@types/crypto-js` couldn't be added, so `src/crypto-js.d.ts` declares the modules instead.
12. **TypeScript errors that ESLint didn't catch:**
    - `storage.secureGet` returns `string | null`, which needed a cast in `offline.ts`.
    - The tab icon `color` type needed adjusting.
    - `onRefresh={snap.refetch}` returned a Promise, so it became `() => { snap.refetch(); }`.
    - Always run `npx tsc --noEmit` after big frontend edits.
13. **Returning users' language was ignored, and saving a scan stacked duplicate tabs.**
    - Fixes: `verify-otp` now applies the chosen language, and the scan screen uses `router.back()` instead of `router.replace("/(tabs)")` from a modal.
14. **Kannada text looked broken in screenshots.** This is not a bug: the headless browser simply lacks Indic fonts. Real phones render it correctly.
15. **`apt-get` and other long commands time out** in the foreground (120 s limit). Run them in the background with `&`, then poll the log.

---

## 5. What to build next (in order)

1. **Level 2: agentic medication management.**
   - `backend/app/agent/tools.py` already wraps the transactional services. Wrap them as FastMCP tools and enable Gemini tool calling.
   - Then voice can drive actions: "I took my BP tablet", "I bought 30 more", "remind me at 9".
   - **Always read back and get a confirmation before any write**, consistent with the never-guess rule.
   - Call `integration_expert` for FastMCP and Gemini tool calling before coding.
2. **Background worker.**
   - Add a `jobs` table and `app/worker.py` that claims jobs with `SELECT … FOR UPDATE SKIP LOCKED`, using leases, retry counts and idempotency keys.
   - Enable the commented `worker` service in `docker-compose.yml`.
3. **Custom reminder times** per patient. Today they are fixed in **two places** (`backend/app/config.py` and `frontend/src/i18n.ts` `SLOT_TIMES`), so move them to the profile.
4. **Level 3:**
   - Caregiver accounts. This needs a link table **and** new RLS policies; design those first.
   - Low-stock and missed-dose alerts.
   - Conversation memory from the `voice_queries` table.
5. **Small cleanups noted:**
   - `auth.tsx` serialises the profile to JSON twice. It works, but simplify it if you touch that file.
   - `offline.web.ts` `clearOffline` removes only the snapshot key; update it if you cache more keys.

Don't build Level 4 (streaming, WhatsApp, full sync) until Levels 2–3 work.

---

## 6. Working principles (they kept this project reliable)

- **Reproduce before you fix.** Use curl for the backend, a screenshot for the UI, and a log line for the cause.
- **Fix root causes, not symptoms.** Every item in §4 was a one-line diagnosis followed by a small, permanent fix.
- **Never guess on medical data.** Uncertain means highlighted and confirmed by the patient. The server enforces it, and the AI reads back before acting.
- **Privacy:** only `ai_context()`-style de-identified data goes to AI providers. No name, phone, age or ids. Patient tables always get RLS policies.
- **Honest integrations:** don't claim something works without a live test. Mock mode must stay visibly labelled.
- **Phone ≠ web preview.** Mic, notifications, secure storage, SQLite and uploads differ (see `PROJECT_STRUCTURE.md` §4). Say clearly what still needs a device test.
- **Use the platform tools:**
  - `integration_expert` before any new integration or auth change
  - `secrets_request` for keys (never chat or files)
  - `testing_agent` after features and bug fixes
  - the expo restart after UI changes
- **Keep docs alive.** Update `memory/PRD.md`, `PROJECT_HANDOFF.md` and `memory/test_credentials.md` whenever you change behaviour, env vars or accounts.

The foundation is solid and the hard integration problems are already solved. Start each session with the health check in §2, then pick up the next item in §5.
