# Presentation feedback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship separate first/last names, local password-strength feedback, and post-claim collection instructions end-to-end without touching presentation data or the live classroom tunnel.

**Architecture:** Additive SQL migrations (`0022` names, `0023` collection instructions), Pydantic/service/router updates matching Chelsy’s JSON:API style, React forms/pages with existing CSS patterns, focused pytest + vitest coverage, FE production build.

**Tech Stack:** FastAPI, SQLAlchemy text SQL, schema_migrations, React 19 + Vite, Vitest, `@zxcvbn-ts/core`.

---

### Task 1: Names — schema + API

**Files:** `apps/backend/src/database/schema/0022_add_user_name_parts.sql`, `models/users.py`, `services/user_service.py`, user router/response mappers, tests.

- [ ] Migration adds nullable `first_name`, `last_name`.
- [ ] Models + service persist/return fields + `display_name`.
- [ ] Tests: signup/profile round-trip; legacy user NULL parts keeps `display_name == name`; username not updatable via name-parts.

### Task 2: Names — frontend

**Files:** `api.js`, `Signup.jsx`/`Profile.jsx` (+ tests), any display helper.

- [ ] Signup username + first + last; Profile edit first/last; immutable username.
- [ ] Prefer `display_name` in UI chrome where a person name is shown.

### Task 3: Password strength UI

**Files:** `package.json`, small `passwordStrength.js`, `Signup.jsx`, `Profile.jsx`, tests.

- [ ] Local zxcvbn-ts estimator; strength vs validation distinction; classroom boundaries unchanged.

### Task 4: Collection instructions — API + UI

**Files:** `0023_add_reward_collection_instructions.sql`, reward models/service/router, `rewards.js`, `RewardsPage.jsx`, tests.

- [ ] Optional field on create/update/list; claim success + claimed cards show instructions or fallback; claiming guards preserved.

### Task 5: Validate + handoff

- [ ] Backend focused tests + FE vitest + `npm run build` against isolated test DB.
- [ ] Update `CHATGPT_HANDOFF.md` (untracked); do not restart tunnel or deploy Sites.
