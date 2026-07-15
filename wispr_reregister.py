#!/usr/bin/env python3
"""
wispr_reregister.py — Automated Wispr Flow trial reset via API bypass.

End-to-end: create temp email → signup Wispr via API → verify email →
extract access_token → inject session.json + config.json → restart app.

Tested: 2026-07-14, Python 3.12 on WSL2 Ubuntu, Windows 11 host.

Usage:
    python3 wispr_reregister.py

Cron-friendly: prints structured status lines, exits non-zero on failure.
"""

import json
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
import time
import urllib.error
import urllib.request


# ─── Configuration ────────────────────────────────────────────────────────────

MAIL_API = "https://api.mail.tm"
WISPR_API = "https://api.wisprflow.ai"

# Hardcoded in Wispr Flow Electron app — see docs/session.json.structure.md
SUPABASE_PROJECT = "dodjkfqhwrzqjwkfnthl"

# Windows path to Wispr Flow executable (Squirrel-installed)
EXE_PATH_WINDOWS = r"C:\Users\taras\AppData\Local\WisprFlow\app-1.6.30\Wispr Flow.exe"

# Wispr Flow user data dir on Windows
ROAM_WINDOWS = r"C:\Users\taras\AppData\Roaming\Wispr Flow"
ROAM_WSL = "/mnt/c/Users/taras/AppData/Roaming/Wispr Flow"

# Account identity to seed for new users
FULL_NAME = "Alex Morgan"


# ─── HTTP helpers ─────────────────────────────────────────────────────────────

def http(method, url, body=None, headers=None, timeout=20):
    """Lightweight HTTP client. Returns (status_code, parsed_json)."""
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        h.update(headers)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode() or "{}"
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode() or "{}"
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"_raw": raw[:300]}


def extract_members(resp):
    """mail.tm responses sometimes use hydra:member, sometimes return lists directly."""
    if isinstance(resp, list):
        return resp
    if isinstance(resp, dict):
        return resp.get("hydra:member", resp.get("member", []))
    return []


# ─── Phase A: create mail.tm inbox ───────────────────────────────────────────

def phase_a_create_mail_account():
    """Returns (email, password, jwt_token)."""
    print("[A] mail.tm: fetching domain")
    code, dom = http("GET", f"{MAIL_API}/domains")
    members = extract_members(dom)
    if code != 200 or not members:
        sys.exit(f"FATAL: domains endpoint failed: {code} {dom}")
    domain = members[0]["domain"]

    local = "wf_" + "".join(
        secrets.choice(string.ascii_lowercase + string.digits) for _ in range(10)
    )
    email = f"{local}@{domain}"

    pwd_parts = ["WF"] + [
        secrets.choice(string.ascii_letters + string.digits) for _ in range(16)
    ] + ["!"]
    password = "".join(pwd_parts)

    print(f"[A] mail.tm: creating account {email}")
    code, _ = http("POST", f"{MAIL_API}/accounts", {"address": email, "password": password})
    if code not in (200, 201):
        sys.exit(f"FATAL: account create failed: {code}")

    print(f"[A] mail.tm: requesting JWT")
    code, tok = http("POST", f"{MAIL_API}/token", {"address": email, "password": password})
    if code != 200 or "token" not in tok:
        sys.exit(f"FATAL: token failed: {code} {tok}")

    return email, password, tok["token"]


# ─── Phase B: signup Wispr via direct API ────────────────────────────────────

def phase_b_signup_wispr(email, password):
    """Returns user_id (Supabase UUID)."""
    print(f"[B] wispr: signup via POST /email/signup")
    code, resp = http("POST", f"{WISPR_API}/email/signup", {
        "email": email,
        "password": password,
        "full_name": FULL_NAME,
    })
    if code not in (200, 201):
        sys.exit(f"FATAL: signup failed: {code} {resp}")
    user_id = resp.get("user_id")
    if not user_id:
        sys.exit(f"FATAL: signup response missing user_id: {resp}")
    print(f"[B] wispr: created user_id={user_id}")
    return user_id


# ─── Phase C: poll mail.tm inbox for verification link ───────────────────────

def phase_c_poll_verification_email(jwt, timeout=200):
    """Returns verification URL string."""
    print(f"[C] mail.tm: polling inbox for verification email (timeout {timeout}s)")
    start = time.time()
    attempt = 0
    while time.time() - start < timeout:
        attempt += 1
        code, msgs = http(
            "GET", f"{MAIL_API}/messages",
            headers={"Authorization": f"Bearer {jwt}"},
        )
        if code == 200:
            members = extract_members(msgs)
            if members:
                code2, full = http(
                    "GET", f"{MAIL_API}/messages/{members[0]['id']}",
                    headers={"Authorization": f"Bearer {jwt}"},
                )
                if code2 == 200:
                    raw_html = full.get("html") or ""
                    if isinstance(raw_html, list):
                        raw_html = "\n".join(str(x) for x in raw_html)
                    urls = re.findall(r'https?://[^\s"\'<>)]+', raw_html)
                    for u in urls:
                        # Supabase verify endpoint
                        if "auth/v1/verify" in u and "token=" in u:
                            link = u.replace("&amp;", "&")
                            print(f"[C] mail.tm: found verification link (attempt {attempt}, {int(time.time()-start)}s)")
                            return link
        time.sleep(8)
    sys.exit(f"FATAL: no verification email received in {timeout}s")


# ─── Phase D: extract access_token from Supabase redirect ────────────────────

def phase_d_extract_tokens_from_verify(verify_link):
    """Returns (access_token, refresh_token) from URL fragment via curl."""
    print(f"[D] curl: GET verify URL, capture Location header")
    r = subprocess.run(
        ["curl", "-s", "-D", "-", "-o", "/dev/null", verify_link],
        capture_output=True, text=True, timeout=30,
    )
    location = ""
    for line in r.stdout.split("\n"):
        if line.lower().startswith("location:"):
            location = line.split(":", 1)[1].strip()
            break

    if not location:
        print("[D] curl: no Location header — will fallback to /email/signin")
        return "", ""

    def get_param(url, name):
        frag = url.split("#", 1)[1] if "#" in url else ""
        for pair in frag.split("&"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                if k == name:
                    return v
        return ""

    access = get_param(location, "access_token")
    refresh = get_param(location, "refresh_token")
    print(f"[D] curl: access_token={len(access)} chars, refresh_token={len(refresh)} chars")
    return access, refresh


# ─── Phase E: signin for canonical tokens + verify access ─────────────────────

def phase_e_signin(email, password, fallback_access, fallback_refresh):
    """Returns (access_token, refresh_token, user_id, expires_at)."""
    print(f"[E] wispr: POST /email/signin")
    code, resp = http("POST", f"{WISPR_API}/email/signin", {
        "email": email,
        "password": password,
    })
    if code != 200:
        sys.exit(f"FATAL: signin failed: {code} {resp}")

    # Prefer verify tokens (fresher) if we got them
    access = fallback_access or resp.get("access_token", "")
    refresh = fallback_refresh or resp.get("refresh_token", "")
    user_id = resp.get("user_id")
    expires_at = resp.get("expires_at") or (int(time.time()) + 604800)

    if not access or not user_id:
        sys.exit(f"FATAL: missing access_token or user_id from signin")

    print(f"[E] wispr: user_id={user_id}, tokens OK")
    return access, refresh, user_id, int(expires_at)


# ─── Phase F: write session.json (Supabase auth-token structure) ─────────────

def phase_f_write_session_json(user_id, email, access_token, refresh_token, expires_at):
    """Writes Supabase-format auth token to %APPDATA%/Wispr Flow/session.json."""
    session_obj = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "user": {
            "id": user_id,
            "aud": "authenticated",
            "role": "authenticated",
            "email": email,
            "email_confirmed_at": "2026-07-15T00:00:00Z",
            "phone": "",
            "confirmed_at": "2026-07-15T00:00:00Z",
            "last_sign_in_at": "2026-07-15T00:00:00Z",
            "app_metadata": {"provider": "email", "providers": ["email"]},
            "user_metadata": {
                "email": email,
                "email_verified": True,
                "full_name": FULL_NAME,
                "phone_verified": False,
                "sub": user_id,
            },
            "identities": [],
            "created_at": "2026-07-15T00:00:00Z",
            "updated_at": "2026-07-15T00:00:00Z",
            "is_anonymous": False,
        },
        "token_type": "bearer",
        "expires_in": 604800,
        "expires_at": expires_at,
    }

    session_data = {
        f"sb-{SUPABASE_PROJECT}-auth-token": json.dumps(session_obj)
    }

    session_path = os.path.join(ROAM_WSL, "session.json")
    config_path = os.path.join(ROAM_WSL, "config.json")

    # Backup current
    for p in (session_path, config_path):
        if os.path.exists(p):
            shutil.copy(p, p + ".bak")
    print(f"[F] session.json: backups created (.bak)")

    with open(session_path, "w") as f:
        json.dump(session_data, f, indent=2)
    print(f"[F] session.json: written ({os.path.getsize(session_path)} bytes)")


# ─── Phase G: patch config.json (only user identity fields) ───────────────────

def phase_g_patch_config_json(user_id, email):
    """Updates prefs.user.uuid/email/firstName/lastName, preserves everything else."""
    config_path = os.path.join(ROAM_WSL, "config.json")

    with open(config_path) as f:
        cfg = json.load(f)

    user = cfg.setdefault("prefs", {}).setdefault("user", {})
    user["uuid"] = user_id
    user["email"] = email
    user["firstName"] = FULL_NAME.split()[0]
    user["lastName"] = FULL_NAME.split()[-1]
    cfg.setdefault("flowState", {})["user_id"] = user_id

    with open(config_path, "w") as f:
        json.dump(cfg, f, indent=2)
    print(f"[G] config.json: uuid={user_id}, email={email}")


# ─── Phase H: restart Wispr Flow desktop app ─────────────────────────────────

def phase_h_restart_app():
    """Kills running Wispr Flow processes and starts a fresh instance."""
    print(f"[H] killing Wispr Flow processes")
    for proc_name in ("Wispr Flow.exe", "Wispr Flow Helper.exe"):
        subprocess.run(
            ["cmd.exe", "/c", "taskkill", "/F", "/IM", proc_name],
            capture_output=True, text=True, timeout=15,
        )
    time.sleep(2)

    print(f"[H] starting Wispr Flow via PowerShell Start-Process")
    ps_cmd = f'Start-Process -FilePath "{EXE_PATH_WINDOWS}"'
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
        capture_output=True, text=True, timeout=15,
    )
    time.sleep(8)

    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         'Get-Process -Name "Wispr Flow" -ErrorAction SilentlyContinue | '
         'Select-Object -First 1 Id | Out-String'],
        capture_output=True, text=True, timeout=10,
    )
    running = "Id" in r.stdout and len(r.stdout.strip()) > 5
    print(f"[H] Wispr Flow running: {running}")
    return running


# ─── Phase I: verify Sentry scope has new user ───────────────────────────────

def phase_i_verify_scope(user_id, email):
    """Reads %APPDATA%/Wispr Flow/sentry/scope_v3.json — desktop app writes new
    user.id there after reading session.json."""
    scope_path = os.path.join(ROAM_WSL, "sentry/scope_v3.json")
    if not os.path.exists(scope_path):
        print(f"[I] verify: scope file not found yet (app still loading)")
        return False
    try:
        with open(scope_path) as f:
            scope = json.load(f)
        scope_uid = scope.get("user", {}).get("id")
        scope_email = scope.get("user", {}).get("email")
    except Exception:
        return False

    match = (scope_uid == user_id) and (scope_email == email)
    print(f"[I] verify: scope.user.id={scope_uid}, scope.user.email={scope_email}, match={match}")
    return match


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    start = time.time()
    print("=" * 60)
    print("Wispr Flow trial reset — automated re-registration")
    print("=" * 60)

    email, password, jwt = phase_a_create_mail_account()
    user_id = phase_b_signup_wispr(email, password)
    verify_link = phase_c_poll_verification_email(jwt)
    access_v, refresh_v = phase_d_extract_tokens_from_verify(verify_link)
    access, refresh, user_id, expires_at = phase_e_signin(email, password, access_v, refresh_v)
    phase_f_write_session_json(user_id, email, access, refresh, expires_at)
    phase_g_patch_config_json(user_id, email)
    running = phase_h_restart_app()
    verified = phase_i_verify_scope(user_id, email)

    elapsed = int(time.time() - start)
    print("=" * 60)
    print(f"DONE in {elapsed}s")
    print(f"  email:        {email}")
    print(f"  user_id:      {user_id}")
    print(f"  app running:  {running}")
    print(f"  scope match:  {verified}")
    print("=" * 60)

    if not running:
        sys.exit(1)


if __name__ == "__main__":
    main()
