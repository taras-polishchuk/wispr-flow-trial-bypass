# session.json structure

Wispr Flow's Electron app persists Supabase auth session to a plaintext
JSON file at:

```
%APPDATA%\Wispr Flow\session.json
```

(WSL: `/mnt/c/Users/taras/AppData/Roaming/Wispr Flow/session.json`)

## Top-level shape

```json
{
  "sb-dodjkfqhwrzqjwkfnthl-auth-token": "..."
}
```

Single key: `sb-<supabase-project-id>-auth-token`. The project ID is the
same UUID you can extract from any Wispr Flow API response — they use a
single Supabase project for everything.

## Inner value

The value is a **string-encoded JSON** (not nested JSON directly). Supabase's
localStorage adapter double-encodes to avoid issues with raw storage backends:

```json
{
  "sb-dodjkfqhwrzqjwkfnthl-auth-token": "{\"access_token\":\"eyJ...\",\"refresh_token\":\"...\",\"user\":{...},\"token_type\":\"bearer\",\"expires_in\":604800,\"expires_at\":1784680383}"
}
```

After decoding the string:

```json
{
  "access_token": "eyJhbGciOi...",
  "refresh_token": "p7jims7zphta",
  "user": {
    "id": "4c1bc434-0eb2-4251-8d4d-57d3545d2d06",
    "aud": "authenticated",
    "role": "authenticated",
    "email": "wf_user@web-library.net",
    "email_confirmed_at": "2026-07-15T00:12:30.48031Z",
    "phone": "",
    "confirmation_sent_at": "2026-07-15T00:09:55.131647Z",
    "confirmed_at": "2026-07-15T00:12:30.48031Z",
    "last_sign_in_at": "2026-07-15T00:33:03.020046Z",
    "app_metadata": {
      "provider": "email",
      "providers": ["email"]
    },
    "user_metadata": {
      "email": "wf_user@web-library.net",
      "email_verified": true,
      "full_name": "Alex Morgan",
      "phone_verified": false,
      "sub": "4c1bc434-0eb2-4251-8d4d-57d3545d2d06"
    },
    "identities": [
      {
        "identity_id": "71a0f8f9-135e-45bf-888a-25eda904c27a",
        "id": "4c1bc434-0eb2-4251-8d4d-57d3545d2d06",
        "user_id": "4c1bc434-0eb2-4251-8d4d-57d3545d2d06",
        "identity_data": {
          "email": "wf_user@web-library.net",
          "email_verified": true,
          "full_name": "Alex Morgan",
          "phone_verified": false,
          "sub": "4c1bc434-0eb2-4251-8d4d-57d3545d2d06"
        },
        "provider": "email",
        "last_sign_in_at": "2026-07-15T00:09:55.129597Z",
        "created_at": "2026-07-15T00:09:55.129639Z",
        "updated_at": "2026-07-15T00:09:55.129639Z",
        "email": "wf_user@web-library.net"
      }
    ],
    "created_at": "2026-07-15T00:09:55.128102Z",
    "updated_at": "2026-07-15T00:33:03.021596Z",
    "is_anonymous": false
  },
  "token_type": "bearer",
  "expires_in": 604798.9230000973,
  "expires_at": 1784680383
}
```

## Required fields for the app to accept the session

Minimal set (verified by trial):

```json
{
  "access_token": "...",
  "refresh_token": "...",
  "user": {
    "id": "<user_id>",
    "email": "<email>",
    "app_metadata": {"provider": "email", "providers": ["email"]},
    "user_metadata": {
      "email": "<email>",
      "email_verified": true,
      "full_name": "Alex Morgan"
    }
  },
  "token_type": "bearer",
  "expires_at": <unix_ts>
}
```

If `email_confirmed_at` is missing or null, the app treats the session as
unverified and may force a re-verification flow.

If `expires_at` is in the past, the app uses `refresh_token` to mint a new
access_token. Make sure both are valid.

## How the app reads it

On startup, the Electron renderer JS calls:

```js
const { data, error } = await supabase.auth.setSession({
  access_token: parsed.access_token,
  refresh_token: parsed.refresh_token,
});
```

Supabase JS verifies the JWT signature against the project's public keys,
extracts `user.id` from the JWT claims, and updates internal state.

The renderer then reads `config.json → prefs.user.uuid` and uses that for
all API calls. If `session.json` says user X but `config.json` says user Y,
the app shows inconsistency — patch both.

## Encoding notes

The whole inner object is `JSON.stringify`'d as a STRING (not nested JSON).
When writing:

```python
import json
data = {
    "sb-dodjkfqhwrzqjwkfnthl-auth-token": json.dumps(inner_dict)
}
json.dump(data, f, indent=2)
```

When reading:

```python
outer = json.load(f)
inner = json.loads(outer["sb-dodjkfqhwrzqjwkfnthl-auth-token"])
```
