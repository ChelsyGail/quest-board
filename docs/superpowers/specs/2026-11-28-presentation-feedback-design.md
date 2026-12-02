# Presentation feedback: names, password strength, claim instructions

Approved direction (2026-11-28). Small additive changes on the existing React/Vite + FastAPI/MySQL stack.

## 1. Separate first and last names

- Keep `users.name` as the immutable QuestBoard username (QB-169).
- Add nullable `first_name` / `last_name` (`VARCHAR(120)` utf8mb4) via non-destructive `0022_*.sql`.
- Signup requires username + first name + last name (both person names required for new accounts).
- Profile: username read-only; first/last editable.
- API: `UserCreate` / `UserUpdate` / `UserAttributes` gain the fields; responses also expose computed `display_name` = trimmed `"First Last"` when either is set, else `name`.
- Never auto-split legacy `name` values; leave first/last NULL until the user edits.
- Person-name validation: strip ends, 1–120 chars, allow letters/spaces/accents/hyphens/apostrophes (no inventing a restrictive ASCII-only charset beyond length + non-empty after strip).
- App surfaces that show a person continue to prefer `display_name`.

## 2. Password-strength feedback

- Preserve backend `Password` 12–128 and classroom login-only short-password gate.
- Frontend: local `@zxcvbn-ts/core` (+ language pack) strength estimate on Signup and Profile password change.
- UI distinguishes “meets length rules” from estimated strength; short improvement tips; accessible on phones.
- Never send passwords to an external service; never log them; no password-reset workflow.

## 3. Reward claim confirmation + collection instructions

- Add optional `collection_instructions` (TEXT, nullable) on `rewards` via non-destructive migration.
- Include on create/update/list/detail and claim-related payloads the FE already maps.
- After confirmed successful claim: show reward name, claimed status, and stored instructions — or honest fallback: “Your claim is recorded. Collection instructions have not been provided yet. Contact the organizer for details.”
- Claimed cards keep instructions visible after refresh from persisted reward data.
- Keep `claimingId` disable, duplicate-claim errors, and uncertain-network reconcile-before-success.

## Out of scope

- Stable tunnel / Sites deploy / restarting classroom API.
- Merging PRs; wiping or reseeding presentation data.
- Password reset; changing classroom demo auth.

## Test DB

Use an isolated test database for migrations/integration. Do not alter presentation volume data merely to test.
