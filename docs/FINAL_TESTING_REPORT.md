# QuestBoard final testing report (classroom release candidate)

**Date:** 2026-11-29
**Branch:** `taha-classroom-release`
**Tip SHA:** `cbb7b699fdd0b72c724beccf71ddf19c427ad830`
**PR:** https://github.com/ChelsyGail/quest-board/pull/27 (open; not merged)
**Scope:** Presentation-feedback features (names, password strength, claim instructions) + classroom release packaging on PR #27.
**Architecture unchanged:** React/Vite frontend + FastAPI/MySQL backend.

## Commands and results

| Check | Command / method | Result |
|---|---|---|
| FE unit | `cd apps/frontend && npm test` | **378 passed** (31 files) |
| FE production build | `npm run build` | **OK** |
| Sites build | `VITE_DISCUSSIONS_API=true VITE_CLASSROOM_DEMO=true bash scripts/build-sites-frontend.sh <public-api>` | **OK** — API host baked; old tunnels absent |
| Backend unit + integration | `QUESTBOARD_INTEGRATION=1 MYSQL_DATABASE=questboard_rc_fresh PYTHONPATH=src poetry run pytest tests/ -q` | **59 passed** |
| `git diff --check` | on release changes | **Clean** (no whitespace errors reported) |
| Black (touched files only) | `poetry run black <touched>` | **Applied** |
| Flake8 (touched new modules) | max-line-length 100 on new/changed modules | **Clean** for targeted set; repo-wide pre-existing E501 remain |
| Migrations fresh | apply_schema → `questboard_rc_fresh` (empty) | **23 migrations**; idempotent re-run OK |
| Migrations upgrade | clone of presentation @21 → apply 0022/0023 | **users 10→10**, names preserved NULL first/last; idempotent OK |
| Presentation apply | backup then apply 0022/0023 | **users 10→10, rewards 3→3**; 23 migrations |
| Live API journeys | local `:8010` + public tunnel | **PASS** (see `docs/evidence/rc-live-api-journeys.txt`) |
| Demo start after migrate | `bash scripts/start-demo.sh` (+ forced API restart) | **OK**; tunnel recovered to new quick URL |

## Backup

- Path: `var/mysql-backups/20261129-220425-pre-0022-0023/questboard_presentation.sql` (gitignored)
- Taken with `--set-gtid-purged=OFF` before presentation migration apply.
- Restore note included in that directory.

## Current runtime

| Item | Value |
|---|---|
| Public API (healthy) | `https://adapted-sit-beach-flux.trycloudflare.com` |
| Sites URL (QR) | `https://questboard.tahakhorchani.chatgpt.site` |
| Sites artifact | `var/sites-dist/questboard-sites-20261129-221038/` (gitignored) |
| Deployment | **PENDING** manual ChatGPT Sites re-upload of `dist/` |

## Limitations / deferred

1. **Sites not re-uploaded** — visitors not ready until artifact is published.
2. **No stable tunnel** — quick tunnel URL changes on cold start.
3. **Phone on mobile data** not tested.
4. **Interactive phone-width browser** of preview/Sites blocked in this automation environment (localhost unreachable from MCP browser). CSS mobile breakpoints present; manual 390px check recommended after Sites upload.
5. Twists still unimplemented (pre-existing).
6. Large HEIC / multi‑MB video boundary not re-exercised this session.

## PR relationship

| PR | Status | Relation to this candidate |
|---|---|---|
| **#27** | Open | **Release candidate** — classroom + Grove + this feedback work |
| **#24** | Open | **Superseded** — last-sprint backend history; product features already on main via #25 / this branch |
| **#26** | Open | **Largely superseded** — RC report/hosting/seed content folded into #27; keep only if reviewers want the isolated handoff commits |
