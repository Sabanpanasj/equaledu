# Keeping EqualEdu's secrets safe

## The rules
1. **Secrets live only in environment variables / your host's secret manager** — never in code, never in Git,
   never in screenshots, chats or AI prompts. Secrets in this project: `SECRET_KEY`, `TURSO_AUTH_TOKEN`,
   `MAIL_PASSWORD`.
2. `.env` is listed in `.gitignore` and `.dockerignore`. Only `.env.example` (empty placeholders) is committed.
3. The app **refuses to start** in production (`HTTPS=1` or `APP_ENV=production`) if `SECRET_KEY` is missing,
   shorter than 32 characters, or a known placeholder.
4. Use **least privilege**: create a Turso token for this one database; use an email-provider key that can
   only send mail, not your personal Gmail password.

## ⚠️ Rotate these now
The first version of `app.py` contained `change-this-secret-key-in-production`, and the code has been shared.
Treat it as public: generate a new `SECRET_KEY`. (Changing it logs everyone out — that's fine.)
If you ever pasted a Turso token, SMTP password or `.env` into a chat or committed it, revoke it
(`turso db tokens invalidate <db>`) and create a new one.

## Where to put secrets
| Where you host | How |
|---|---|
| Local | copy `.env.example` to `.env`, fill it in (never commit) |
| PythonAnywhere | Web tab → add variables in the WSGI file via `os.environ[...]`, or a `.env` outside the web root with permissions `chmod 600` |
| Cloudflare Workers / Containers | `npx wrangler secret put SECRET_KEY` (repeat per secret) — stored encrypted, not in `wrangler.toml` |
| Cloudflare Tunnel on your own machine | systemd `EnvironmentFile=/etc/equaledu.env` with `chmod 600`, owned by the service user |
| Docker | `docker run --env-file .env ...` or your platform's secret store — never `COPY .env` |

## Automatic protection against leaks
`pip install pre-commit && pre-commit install` — the included gitleaks hook blocks a commit that contains
a key or password. If GitHub offers "secret scanning / push protection" for your repo, turn it on.

## What the app already enforces
CSRF tokens everywhere · strict Content-Security-Policy (no inline scripts) · HSTS, `nosniff`, no framing,
`no-referrer` · `__Host-` secure session cookies · server-side scoring · rate limiting · hashed passwords
(Werkzeug) · single-use 1-hour reset links · same-timing login responses · avatars re-encoded and stored in
the database (no user files on disk) · no email links written to production logs · pinned dependencies.

## Keep it patched
`pip install pip-audit && pip-audit -r requirements.txt` once a month, then update the pinned versions.

## Cloudflare notes
If you enable Cloudflare "Web Analytics" or Rocket Loader, they inject scripts that our CSP will block
(harmless, but turn them off or allow `static.cloudflareinsights.com` in `CSP` in `app.py`).
In the dashboard set SSL/TLS to **Full (strict)**, enable **Always Use HTTPS**, and consider a WAF
rate-limit rule on `/login` and `/forgot-password`.
