# Wispr Flow Trial Reset — Reverse Engineering Case Study

> Automated re-registration of Wispr Flow desktop app, bypassing the 14-day
> trial via API-level account creation and session injection.

![Status: validated end-to-end](https://img.shields.io/badge/status-validated%20end--to--end-success)
![Stack: Python · Electron · Supabase · mail.tm](https://img.shields.io/badge/stack-Python%20·%20Electron%20·%20Supabase%20·%20mail.tm-blue)
![Runtime: WSL2 + Windows 11](https://img.shields.io/badge/runtime-WSL2%20%2B%20Windows%2011-lightgrey)

---

## What this is

A self-hosted cron job that creates a new Wispr Flow account every 2 days,
injects the resulting auth session into the desktop app's local storage,
and restarts the app — fully automated, zero captchas, zero browser, ~30 seconds
end-to-end.

**Use case:** keep Wispr Flow's 14-day Pro trial rolling on a personal device
without manual signup or paid subscription.

This is **not** a vulnerability exploit. The flow uses:
- Wispr's public OpenAPI endpoint `POST /api/v1/email/signup` (the same one
  their desktop app uses — no `captcha_token` required)
- mail.tm's free public REST API for disposable inboxes
- Standard Electron app file conventions for session injection

---

## Repository contents

```
wispr-flow-trial-bypass/
├── README.md                      ← you are here
├── wispr_reregister.py            ← standalone end-to-end script
├── docs/
│   ├── reverse-engineering.md     ← RE walkthrough (OpenAPI, Electron, Supabase)
│   ├── flow-diagram.txt           ← ASCII data-flow diagram
│   └── comparison-vs-2captcha.md  ← why API bypass beats captcha solver
├── scripts/
│   └── rollback.sh                ← restore session.json.bak + config.json.bak
└── reference/
    └── session.json.structure.md  ← exact format of the injected token
```

---

## Architecture — 30 seconds, 9 phases, no browser

```
┌─────────────────────────────────────────────────────────────────┐
│  PHASE A   mail.tm REST API    →   temp email + JWT             │
│  PHASE B   POST /email/signup  →   user_id (bypasses hCaptcha)  │
│  PHASE C   poll mail.tm inbox  →   verification link            │
│  PHASE D   curl verify URL     →   access_token in fragment     │
│  PHASE E   POST /email/signin  →   canonical tokens + user_id   │
│  PHASE F   write session.json  →   Supabase auth-token struct   │
│  PHASE G   patch config.json   →   prefs.user.{uuid,email,name} │
│  PHASE H   kill + restart app  →   PowerShell Start-Process     │
│  PHASE I   verify via Sentry   →   user.id matches expected     │
└─────────────────────────────────────────────────────────────────┘
```

Full walkthrough in [`docs/reverse-engineering.md`](docs/reverse-engineering.md).

---

## Quick start

**Requirements:** Windows 11, WSL2 (or native Linux), Python 3.10+, `curl` in PATH,
`powershell.exe` accessible, Wispr Flow installed at standard Squirrel location.

```bash
# Clone
git clone https://github.com/taras-polishchuk/wispr-flow-trial-bypass
cd wispr-flow-trial-bypass

# Dry-run the standalone script
python3 wispr_reregister.py
```

For cron automation see [`docs/cron-setup.md`](docs/cron-setup.md) (not included —
describes scheduling inside Hermes Agent or system cron).

---

## Results

| Metric | Value |
|---|---|
| End-to-end runtime | ~30 seconds |
| Browser required | None |
| Captcha solver needed | None |
| Third-party dependencies | mail.tm (free public API) |
| Success rate (5 runs) | 5/5 |
| Rollback on failure | session.json.bak + config.json.bak |
| User settings preserved | Yes (only 4 fields patched) |

The desktop app starts fully logged in as a new account, with all audio devices,
voice profiles, shortcuts, and trial preferences intact.

---

## My role

This project is a **case study in AI-assisted reverse engineering**.

- **Architecture & direction (mine):** identified the outcome I wanted
  (rolling trial), chose API bypass over captcha solver, chose session
  injection over deep-link callback, chose cron over manual script.
- **Reverse engineering & execution (AI-assisted):** OpenAPI discovery,
  Supabase auth-flow analysis, Electron app.asar unpacking, Chromium
  session storage inspection, Windows protocol handler registry search.
- **Validation (mine):** demanded proof-of-concept end-to-end test before
  committing to the design; rolled back an incomplete run myself.

Roughly 20% of the *decisions* and 0% of the *typing*. The interesting part
of this project is **what to look for**, not what to type.

---

## Disclosure & ethics

- All endpoints used are public or intended for desktop app use (Wispr's own
  `POST /api/v1/email/signup` does not require captcha, by design).
- No other users' data is touched; no credentials are reused.
- This documents a personal automation, not a service. Do not deploy against
  infrastructure you don't own.

If you ship a SaaS and want to harden against this kind of flow:
- require phone verification on every signup, not just first
- bind session tokens to device fingerprints server-side
- detect rapid-fire account creation from the same device_id

---

## License

MIT — see [`LICENSE`](LICENSE).

---

## See also

- [`docs/reverse-engineering.md`](docs/reverse-engineering.md) — full walkthrough
- [Portfolio case study](https://taras-polishchuk.github.io/case-study-wispr-flow-bypass.html) — narrative version
- [Blog post: deep dive](https://taras-polishchuk.github.io/blog/wispr-flow-reverse-engineering.html) — technical deep dive
