#!/usr/bin/env bash
# Health-check the classroom demo stack started by scripts/start-demo.sh.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=demo-common.sh
source "$SCRIPT_DIR/demo-common.sh"

demo_mkdir
demo_load_env

fail=0
pass() { echo "OK   $1"; }
warn() { echo "WARN $1"; }
bad()  { echo "FAIL $1"; fail=1; }

echo "=== QuestBoard classroom demo — check ==="

# Tools
command -v curl >/dev/null 2>&1 && pass "curl available" || bad "curl missing"
if mysql_ping; then
  pass "MySQL reachable at ${MYSQL_HOST}:${MYSQL_PORT}"
else
  bad "MySQL not reachable at ${MYSQL_HOST}:${MYSQL_PORT}"
fi

if mysql_query "SELECT DATABASE()" >/dev/null 2>&1; then
  users="$(mysql_query "SELECT COUNT(*) FROM users" 2>/dev/null || echo '?')"
  items="$(mysql_query "SELECT COUNT(*) FROM catalogue_items" 2>/dev/null || echo '?')"
  pass "Database $MYSQL_DATABASE usable (users=$users, items=$items)"
else
  bad "Cannot query $MYSQL_DATABASE"
fi

# Real MySQL binding check (Docker publish + host listeners) — not a tunnel body scrape
if demo_mysql_binding_check; then
  pass "MySQL binding check (loopback / explicit override)"
else
  bad "MySQL binding check failed — rebind to 127.0.0.1 or set DEMO_ALLOW_NON_LOOPBACK_MYSQL=1 knowingly"
fi

if demo_require_schema; then
  pass "Required migrations and core tables present"
else
  bad "Schema incomplete — apply missing migrations manually (no auto wipe/create)"
fi

# API local
api_pid="$(demo_read_pid api 2>/dev/null || true)"
if demo_pid_alive "$api_pid"; then
  pass "Tracked API process alive (pid $api_pid)"
elif [[ -n "$api_pid" ]]; then
  bad "Tracked API pid $api_pid is stale — run scripts/stop-demo.sh then start-demo.sh"
else
  warn "No tracked API pid (API may have been started outside these scripts)"
fi

if curl -fsS --max-time 5 "$(api_health_url)" >/dev/null 2>&1; then
  pass "Local API health $(api_health_url)"
else
  bad "Local API health failed at $(api_health_url)"
fi

# Tunnel
tunnel_pid="$(demo_read_pid tunnel 2>/dev/null || true)"
if demo_pid_alive "$tunnel_pid"; then
  pass "Tracked tunnel process alive (pid $tunnel_pid)"
else
  bad "No tracked tunnel process — phones cannot reach the API"
fi

if [[ ! -f "$URL_FILE" ]]; then
  bad "Missing $URL_FILE — run scripts/start-demo.sh"
else
  public_url="$(tr -d '[:space:]' <"$URL_FILE")"
  echo "     Public API: $public_url"
  if demo_valid_public_api_origin "$public_url"; then
    pass "Public API origin shape (https://host, no path)"
  else
    bad "Public API origin invalid: $public_url"
  fi
  if demo_curl_ok "${public_url}/health"; then
    pass "Public HTTPS /health via tunnel"
  else
    bad "Public HTTPS /health failed for ${public_url}/health"
    echo "     Check $TUNNEL_LOG and laptop firewall/network."
    echo "     Tip: ISP DNS may fail on *.trycloudflare.com; dig @1.1.1.1 should still resolve."
  fi
  # Login probe without printing tokens (DNS workaround when needed).
  login_code="000"
  host="${public_url#https://}"; host="${host%%/*}"
  ip="$(dig +short "$host" @1.1.1.1 A 2>/dev/null | awk 'NR==1 && $1 ~ /^[0-9.]+$/ {print; exit}')"
  if [[ -n "$ip" ]]; then
    login_code="$(curl -sS -o /tmp/qb-demo-login.json -w '%{http_code}' --max-time 15 \
      --resolve "${host}:443:${ip}" \
      -H 'Content-Type: application/json' \
      -d '{"email":"__demo_missing__@example.com","password":"x"}' \
      "${public_url}/auth/login" || true)"
  else
    login_code="$(curl -sS -o /tmp/qb-demo-login.json -w '%{http_code}' --max-time 15 \
      -H 'Content-Type: application/json' \
      -d '{"email":"__demo_missing__@example.com","password":"x"}' \
      "${public_url}/auth/login" || true)"
  fi
  if [[ "$login_code" == "401" || "$login_code" == "422" ]]; then
    pass "Public /auth/login reachable (HTTP $login_code as expected for bad credentials)"
  else
    bad "Public /auth/login unexpected HTTP $login_code"
  fi
fi

# caffeinate
if [[ "$(uname -s)" == "Darwin" ]]; then
  caff_pid="$(demo_read_pid caffeinate 2>/dev/null || true)"
  if demo_pid_alive "$caff_pid"; then
    pass "caffeinate running (pid $caff_pid)"
  else
    warn "caffeinate not tracked — laptop may sleep mid-demo"
  fi
fi

# Frontend reminder / Sites alignment (read-only)
if [[ "${VITE_DISCUSSIONS_API}" == "true" ]]; then
  warn "VITE_DISCUSSIONS_API=true — Sites build must bake the same live Grove flag"
else
  pass "Discussions stay disabled for Sites (VITE_DISCUSSIONS_API=false)"
fi

local_ready=0
public_ready=0
frontend_aligned="UNKNOWN"
demo_verified="NOT_TESTED"

if curl -fsS --max-time 5 "$(api_health_url)" >/dev/null 2>&1 && mysql_ping; then
  local_ready=1
fi

public_url=""
if [[ -f "$URL_FILE" ]]; then
  public_url="$(tr -d '[:space:]' <"$URL_FILE")"
fi
if [[ -n "$public_url" ]] && demo_valid_public_api_origin "$public_url" && demo_curl_ok "${public_url}/health"; then
  public_ready=1
fi

baked=""
if [[ -n "${SITES_ORIGIN:-}" ]]; then
  baked="$(demo_sites_baked_api_origin || true)"
  if [[ -z "$baked" ]]; then
    frontend_aligned="UNKNOWN"
    warn "Could not extract baked API origin from published Sites ($SITES_ORIGIN)"
  elif [[ -n "$public_url" && "$baked" == "$public_url" ]]; then
    frontend_aligned="YES"
    pass "Published Sites baked API matches current public API"
  else
    frontend_aligned="NO"
    warn "Published Sites baked API ($baked) does not match current public API ($public_url)"
    warn "Rebuild+re-upload Sites before claiming visitors are ready (QR/Sites URL can stay the same)."
  fi
  echo "     Sites URL: $SITES_ORIGIN"
  [[ -n "$baked" ]] && echo "     Sites baked API: $baked"
else
  warn "SITES_ORIGIN unset — cannot judge FRONTEND ALIGNED"
fi

# CORS probe (bearer-token SPA: ACAO * is acceptable; credentials cookies would need a specific origin)
if [[ -n "$public_url" && -n "${SITES_ORIGIN:-}" ]]; then
  cors_host="${public_url#https://}"; cors_host="${cors_host%%/*}"
  cors_ip="$(dig +short "$cors_host" @1.1.1.1 A 2>/dev/null | awk 'NR==1 && $1 ~ /^[0-9.]+$/ {print; exit}')"
  if [[ -n "$cors_ip" ]]; then
    cors_hdr="$(curl -sS -m 8 -D - -o /dev/null -X OPTIONS \
      --resolve "${cors_host}:443:${cors_ip}" \
      -H "Origin: ${SITES_ORIGIN}" \
      -H 'Access-Control-Request-Method: POST' \
      -H 'Access-Control-Request-Headers: content-type,authorization' \
      "${public_url}/auth/login" 2>/dev/null | tr -d '\r' | grep -i '^access-control-allow-origin:' | head -1 || true)"
  else
    cors_hdr="$(curl -sS -m 8 -D - -o /dev/null -X OPTIONS \
      -H "Origin: ${SITES_ORIGIN}" \
      -H 'Access-Control-Request-Method: POST' \
      -H 'Access-Control-Request-Headers: content-type,authorization' \
      "${public_url}/auth/login" 2>/dev/null | tr -d '\r' | grep -i '^access-control-allow-origin:' | head -1 || true)"
  fi
  if echo "$cors_hdr" | grep -Fqi '*' || echo "$cors_hdr" | grep -Fqi "${SITES_ORIGIN}"; then
    pass "CORS preflight Allow-Origin present for Sites origin (bearer/token SPA)"
  else
    warn "CORS preflight Allow-Origin missing or unexpected: ${cors_hdr:-<empty>}"
  fi
fi

echo
echo "=== Readiness (do not conflate these) ==="
if [[ "$local_ready" -eq 1 ]]; then
  echo "1. LOCAL READY: YES — DB + local API healthy"
else
  echo "1. LOCAL READY: NO"
fi
if [[ "$public_ready" -eq 1 ]]; then
  echo "2. PUBLIC API READY: YES — $public_url"
else
  echo "2. PUBLIC API READY: NO"
fi
echo "3. FRONTEND ALIGNED: $frontend_aligned"
echo "4. DEMO VERIFIED: $demo_verified (hosted user journey not part of routine check)"
echo "   Phone / mobile-data / full Sites walkthrough: NOT TESTED by this script."

# Keep visitor-ready.txt honest for Start QuestBoard.command
visitor_ready=0
if [[ "$local_ready" -eq 1 && "$public_ready" -eq 1 && "$frontend_aligned" == "YES" ]]; then
  visitor_ready=1
fi
printf '%s\n' "$visitor_ready" >"$RUN_DIR/visitor-ready.txt"

echo
if [[ "$fail" -ne 0 ]]; then
  echo "RESULT: FAILED — fix the items above before claiming visitors are ready."
  exit 1
fi
if [[ "$visitor_ready" -eq 1 ]]; then
  echo "RESULT: OK — LOCAL + PUBLIC + FRONTEND ALIGNED."
else
  echo "RESULT: OK (laptop) — local/public stack healthy enough to continue, but visitors are NOT ready"
  echo "         until FRONTEND ALIGNED is YES (rebuild + re-publish Sites if the tunnel URL changed)."
fi
echo "Phone test: open the Sites URL on mobile data, log in, join a quest, upload proof."
echo "Moderator: use the moderator account from docs/presentation/ACCOUNTS.local.md (gitignored)."
exit 0
