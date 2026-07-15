# Why API bypass beats captcha solver

Brief comparison for the specific case of "automate trial reset for a SaaS
that uses hCaptcha on signup."

---

## Option A — Captcha solver (2Captcha / CapSolver / Anti-Captcha)

**How it works:**
1. Open signup page in real browser (Playwright/Puppeteer)
2. Read `data-sitekey` from hCaptcha iframe
3. POST to solver service → receive token in 10–30 seconds
4. Inject token into hidden form field
5. Submit form, parse response, log in

**Cost:** ~$2–3 per 1000 captchas. Per-run cost: ~$0.003.
**Time:** 60–120 seconds end-to-end (solver roundtrip is the bottleneck).
**Reliability:** 95%+ on first run, but **degrades fast**. hCaptcha learns
fingerprint + IP reputation. After 2–3 runs from same IP, you start seeing
image challenges that take 2–5 minutes each, or outright rejections.

**Dependencies:**
- Real browser (Playwright + Chromium binary)
- Captcha solver API key + balance
- Maintenance for browser fingerprint detection

---

## Option B — API bypass (this project)

**How it works:**
1. Find a non-captcha signup endpoint via OpenAPI / binary inspection
2. Call it directly via curl
3. Standard email verification (programmatic, not browser)
4. Inject session token into app local storage

**Cost:** $0 (mail.tm is free public API)
**Time:** ~30 seconds end-to-end
**Reliability:** 100% as long as the API endpoint stays open
**Dependencies:**
- None outside Python stdlib + `curl`

---

## Tradeoff matrix

| Dimension | Captcha solver | API bypass |
|---|---|---|
| Cost per run | $0.003 | $0 |
| Total time | 60–120s | 30s |
| Reliability on first run | ~95% | ~100% |
| Reliability on run 5 from same IP | ~60% | ~100% |
| Maintenance burden | Browser updates, fingerprint detection | Watch for endpoint changes |
| External dependencies | Solver API + Playwright | None |
| Ethical gray area | Higher (paying to bypass) | Lower (using intended endpoint) |
| Reversibility | None (changes IP reputation) | None |

---

## When captcha solver IS the right choice

- No alternative endpoint exists (e.g. signup is *only* via web form)
- Reverse engineering the binary is blocked (no public API, no app.asar)
- Long-term: SaaS moves signup behind the same endpoint for everyone

## When API bypass is the right choice

- Desktop app exists (almost always has a separate, captcha-free auth flow)
- Public OpenAPI / GraphQL spec exists
- Binary is unpackable (Electron, Tauri, CEF, even native via decompiler)

## The general principle

**Solving captchas is fighting the front door. Finding the API endpoint is
walking in through the loading dock.** The loading dock almost always exists
because mobile/desktop apps need it. SaaS companies rarely close it because
they don't want to break their own mobile apps.

Before paying for captcha solving, spend 15 minutes looking for:
- `/.well-known/openapi.json`
- `/.well-known/api.json`
- App.asar / .app / .dmg / .exe unpacker
- Mobile app traffic capture (mitmproxy)

You'll find the loading dock 70%+ of the time.
