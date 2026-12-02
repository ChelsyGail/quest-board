# Classroom demo — ChatGPT Sites + laptop API

Students open a **stable Sites frontend** (QR code). The Mac runs **MySQL + FastAPI** and an **HTTPS tunnel for the API only**. MySQL is never published.

Keep operational truth here. After a session, update untracked `CHATGPT_HANDOFF.md` (newest section first) with the **current** public API URL and readiness levels — do not treat historical tunnel hostnames as live.

## Agent / operator commands (no re-asking config)

| Phrase | Meaning |
|---|---|
| **startup** / **start the demo** | Full safe start + verify: Docker → MySQL volume → schema check → API `:8010` → tunnel → caffeinate → health. Prefer `Start QuestBoard.command` or `bash scripts/start-demo.sh` then `bash scripts/check-demo.sh`. |
| **check the demo** | Read-only: `bash scripts/check-demo.sh`. Reports **LOCAL READY**, **PUBLIC API READY**, **FRONTEND ALIGNED**, **DEMO VERIFIED** separately. |
| **stop the demo** | `Stop QuestBoard.command` or `bash scripts/stop-demo.sh` — stops only verified demo API / tunnel / caffeinate PIDs. |

Config lives in gitignored `scripts/demo.env` + `.devcontainer/.env`. Do not invent credentials. Do not start `npm run dev` for the public class.

## Double-click shortcuts (this Mac)

| Shortcut | Path |
|---|---|
| **Start** | `Start QuestBoard.command` (repo root) |
| **Stop** | `Stop QuestBoard.command` (repo root) |

Opens Sites in the browser **only** when `var/demo-run/visitor-ready.txt` is `1` (published frontend matches the verified public API).

## Exact commands

```bash
cd /Users/mohamedtahakhorchani/Documents/quest-board

bash scripts/start-demo.sh
bash scripts/check-demo.sh

# If Public API URL changed (quick tunnel), rebuild then re-publish Sites:
bash scripts/build-sites-frontend.sh   # uses var/demo-run/api-public-url.txt
# Upload apps/frontend/dist/ to existing Sites project (preserve Sites URL + QR).

bash scripts/stop-demo.sh
```

### Readiness levels (never conflate)

1. **LOCAL READY** — `questboard_presentation` usable; `http://127.0.0.1:8010/health` OK  
2. **PUBLIC API READY** — verified HTTPS origin in `var/demo-run/api-public-url.txt` returns `/health` (use dig `@1.1.1.1` if ISP DNS fails on `*.trycloudflare.com`)  
3. **FRONTEND ALIGNED** — published Sites JS calls that same origin (`SITES_ORIGIN`)  
4. **DEMO VERIFIED** — hosted user journey passed (not claimed by routine start/check)

Visitors are ready only when 1–3 are YES (and ideally 4 after a phone test).

## Known layout (confirm against checkout)

| Item | Typical value |
|---|---|
| Branch / tip | `taha-classroom-release` / see `git rev-parse HEAD` |
| PR | https://github.com/ChelsyGail/quest-board/pull/27 |
| Sites URL (QR) | https://questboard.tahakhorchani.chatgpt.site |
| Sites project | `appgprj_6b06fecff9488191943005a3cd3d3d11` |
| Local API | `http://127.0.0.1:8010` |
| MySQL | Docker `test-app-mysql-container`, volume `test-app-mysql-data`, `127.0.0.1:3306`, DB `questboard_presentation` |
| Proof media | `apps/backend/var/proof-media-presentation` |
| Runtime | `var/demo-run/` (`demo.pids`, `api-public-url.txt`, `api.log`, `tunnel.log`) |
| Accounts | `docs/presentation/ACCOUNTS.local.md` (gitignored) |

Discover the **live** tunnel URL every start. Historical hostnames (e.g. old `*.trycloudflare.com`) are not guaranteed.

## Stable tunnel (recommended — one-time)

This Mac may have **no** named Cloudflare tunnel / ngrok reserved domain. Quick tunnels **change** and are **not** stable.

1. **Cloudflare named tunnel** — set in `scripts/demo.env`:
   ```bash
   DEMO_CLOUDFLARED_CONFIG=/absolute/path/to/config.yml
   DEMO_TUNNEL_HOSTNAME=YOUR_API_HOST
   ```
2. **ngrok reserved domain** (only if you already have one): `DEMO_TUNNEL_PROVIDER=ngrok`, `DEMO_NGROK_DOMAIN=…`.

Do not purchase domains from these scripts.

| URL | Role |
|---|---|
| **Sites URL** (QR) | Frontend only |
| **Tunnel URL** (`VITE_API_BASE_URL`) | HTTPS → laptop FastAPI — baked at build time |
| `http://127.0.0.1:8010` | Local API (loopback) |
| MySQL `127.0.0.1:3306` | Laptop only — **not** tunneled |

Default DB: `questboard_presentation`. Default API port: **8010**.

---

## One-time setup on another laptop

1. Clone and check out the release commit that includes these scripts.
2. Install: Docker (MySQL), Python 3.13 + Poetry (`cd apps/backend && poetry install`), Node 20+ (`cd apps/frontend && npm install`), `curl`, `mysql` client, `caffeinate` (macOS), cloudflared (`.tools/cloudflared` or PATH).
3. Copy secrets (never commit):
   ```bash
   cp .devcontainer/.env.example .devcontainer/.env   # MYSQL_* + JWT_*
   cp scripts/demo.env.example scripts/demo.env
   ```
4. Ensure MySQL is loopback-bound, `questboard_presentation` exists, and **all** SQL files under `apps/backend/src/database/schema/` are applied (currently through `0023` name parts + collection instructions — verify with `schema_migrations`, do not hardcode forever).
5. **Do not** wipe/reseed on normal start. Before new migrations: restorable dump under `var/mysql-backups/`.
6. Accounts in `docs/presentation/ACCOUNTS.local.md`. Classroom aliases need `QUESTBOARD_CLASSROOM_DEMO=1` and matching passwords in `demo.env`.
7. Build/publish Sites once the verified tunnel URL is known.

---

## If the tunnel URL changes

1. Read new origin from start output / `var/demo-run/api-public-url.txt` (after public `/health` OK).
2. Rebuild: `bash scripts/build-sites-frontend.sh https://NEW_HOST`
3. Re-upload `apps/frontend/dist/` to the **existing** Sites project. Preserve Sites URL + QR.
4. `bash scripts/check-demo.sh` until FRONTEND ALIGNED is YES.
5. Phone test on mobile data when possible.

Changing a local `.env` does **not** update an already published Vite bundle.

---

## Frontend flags (Sites production build)

`scripts/build-sites-frontend.sh` writes gitignored `apps/frontend/.env.sites.local`. Required for classroom release:

```bash
VITE_API_BASE_URL=https://<verified-current-tunnel-origin>
VITE_CLASSROOM_DEMO=true
VITE_DISCUSSIONS_API=true
VITE_PROOFS_API=true
VITE_MODERATION_API=true
VITE_REWARDS_API=true
VITE_ROLE_REQUESTS_ENABLED=true
VITE_QUESTS_ENABLED=true
VITE_CATALOGUE_ENABLED=true
# all other VITE_*_DEMO=false
```

Backend: `QUESTBOARD_CLASSROOM_DEMO=1`. Normal signup / password-change rules stay unchanged. API URL must be an HTTPS origin with **no** path suffix.

---

## Recovery notes (bounded; never wipe)

| Symptom | Action |
|---|---|
| Docker down | Open Docker Desktop; start waits up to `DEMO_DOCKER_WAIT_SECONDS` (default 90). |
| MySQL down | `docker start` existing `DEMO_MYSQL_CONTAINER` — same volume. Never `compose down -v`. |
| API unhealthy | Inspect `var/demo-run/api.log`; restart only tracked demo API if identity matches. Do not kill foreign owners of `:8010`. |
| Tunnel `Unauthorized: Tunnel not found` | Stale quick tunnel — start recovers tunnel only when local API is healthy; expect a **new** URL → Sites rebuild. |
| ISP DNS fails on trycloudflare | Scripts retry via `dig @1.1.1.1` + `curl --resolve`. |
| Stale lock/PID | Verify process; clear bookkeeping only if confirmed stale. No broad `pkill`. |

Laptop must stay **powered, online, awake, Docker running**. `caffeinate` helps idle sleep; it does **not** make closing the lid safe.

---

## Safe accounts

- Presentation accounts in `docs/presentation/ACCOUNTS.local.md`.
- Do not share JWT / MySQL secrets with students.
- Moderator: Sites → Proof review → approve/reject.
- Auth JSON uses **`email` + `password`** (classroom aliases still go through the login form when `VITE_CLASSROOM_DEMO=true`).

---

## Pre-class phone test (mobile data)

1. Start + check until LOCAL + PUBLIC + FRONTEND ALIGNED are YES.  
2. Phone on cellular: Sites QR → student login → join → proof upload.  
3. Moderator approve/reject; student sees outcome; claim reward / collection instructions if in scope.  
4. Mark **DEMO VERIFIED** only after that journey (or label NOT TESTED).

---

## Local fallback (tunnel or Sites unavailable)

```bash
# API already from start-demo; optional static preview of dist (not for students off-laptop):
cd apps/frontend && npx --yes serve dist -l 4173
```

Do **not** use this as the public class path.

---

## What the scripts never do

- Publish MySQL through the tunnel  
- `DROP` / wipe / reseed on normal start  
- Delete proof uploads  
- Kill unrelated processes on stop (only PIDs in `var/demo-run/demo.pids`)  
- Start the React development server for the hosted class  
- Merge PRs or force-push as part of startup  
