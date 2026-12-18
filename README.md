# EqualEdu — updated version

## What changed
**Security:** secret key from environment · CSRF protection on every form and API call · open-redirect fix ·
POST-only logout · avatars verified and re-encoded with Pillow · scores computed on the server (quiz,
myth/fact and story answers never reach the browser) · 8+ char passwords with a letter and number ·
login/register/reset rate limiting · secure cookies · debug off by default.

**New:** email verification · forgot/reset password (1-hour, single-use links) · leaderboard (opt-out) ·
progress bars and badges · printable certificate · admin dashboard · "Get Help" page with Philippine
hotlines · custom 404/500 pages · SEO/Open Graph tags · loading and error states on activities.

## Database: Turso
Set `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` (see `.env.example`) and install `requirements-turso.txt`.
With neither set, the app uses a local SQLite file for development. Run `python check_db.py` to test the
connection. To move your existing data: back up `instance/users.db`, then import it with the Turso CLI
(`turso db create equaledu --from-file instance/users.db` — check Turso's docs for the current syntax) and
run `python upgrade_db.py` against the new database. Profile pictures now live in the database.

See **SECURITY.md** for how to handle secrets.

## Update an existing install
1. **Back up** `instance/users.db` and `static/uploads/`.
2. Copy these files over your project (unchanged files such as `learn.html`, `roles.html`,
   `issues.html`, `style.css`, `default.svg` stay as they are).
3. `pip install -r requirements-turso.txt` (or `requirements.txt` if you don't use Turso)
4. `python upgrade_db.py` — adds the new columns; existing users are marked verified.
5. Set the environment variables from `.env.example`.
6. Make yourself admin: `python make_admin.py <your-username>`

## Run locally
```
pip install -r requirements.txt
python app.py        # emails are printed in the terminal when MAIL_SERVER is empty
```

## Email (needed for verification + password reset)
Use any SMTP provider (Brevo and Gmail app passwords both work). Cloudflare Email Routing only
*receives* mail, so it can't send these. Send from an address on your own domain and add the
SPF/DKIM DNS records your provider gives you, or messages will land in spam.

## Hosting with Cloudflare — see the options in the chat reply
Quick version for **Cloudflare Tunnel** (Flask on a PC/VPS you control):
```
gunicorn -w 2 -b 127.0.0.1:8000 app:app
cloudflared tunnel login
cloudflared tunnel create equaledu
cloudflared tunnel route dns equaledu equaledu.yourdomain.com
```
`~/.cloudflared/config.yml`:
```
tunnel: equaledu
credentials-file: /home/YOU/.cloudflared/<TUNNEL-ID>.json
ingress:
  - hostname: equaledu.yourdomain.com
    service: http://127.0.0.1:8000
  - service: http_status:404
```
then `cloudflared tunnel run equaledu` (or `cloudflared service install` to run on boot).
Set `TRUST_PROXY=1`, `TRUST_CLOUDFLARE=1`, `HTTPS=1`, `SITE_URL=https://equaledu.yourdomain.com`.
