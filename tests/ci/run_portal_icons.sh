#!/usr/bin/env bash
# 20.0.3.19.5 -> portal icons, then a repeated update, isolated synthetic fixtures only.
set -Eeuo pipefail
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
: "${ODOO_IMAGE:?Use the pinned image}"
run_id=${TM_CI_ID:-local_$$}
[[ "$run_id" =~ ^[a-zA-Z0-9_]+$ ]] || exit 2
results=${TM_RESULTS_DIR:-$repo/test-results/portal_icons}
mkdir -p "$results"
results=$(cd "$results" && pwd)
work_dir=$(mktemp -d)
container=tm_portal_icons_${run_id}_odoo
volume=tm_portal_icons_${run_id}_data
cleanup() {
  rc=$?
  trap - EXIT
  docker rm -f "$container" > "$results/container-cleanup.log" 2>&1 || true
  if ! docker volume rm "$volume" > "$results/volume-cleanup.log" 2>&1; then
    if docker volume inspect "$volume" > /dev/null 2>&1; then rc=1; fi
  fi
  rm -rf "$work_dir"
  exit "$rc"
}
trap cleanup EXIT
run_odoo() {
  docker run --rm -i --name "$container" --network "${TM_PORTAL_ICONS_NETWORK:-host}" \
    -e HOST="${TM_PORTAL_ICONS_DB_HOST:-127.0.0.1}" -e USER=odoo -e PASSWORD=fictional_ci_password \
    -e PORTAL_ICONS_PHASE="${PORTAL_ICONS_PHASE:-}" \
    -v "${TM_ADDONS_DIR:-$repo/addons}:/mnt/extra-addons:ro" -v "$volume:/var/lib/odoo" \
    "$ODOO_IMAGE" odoo "$@" -d "${TM_PORTAL_ICONS_DATABASE:-tm_s01_test_portal_icons}" --workers=0 --max-cron-threads=0 --http-interface=127.0.0.1 --http-port=0
}
step() {
  local name=$1
  shift
  "$@" > "$results/$name.log" 2>&1 || { tail -70 "$results/$name.log"; return 1; }
  if rg -q ' CRITICAL | [1-9][0-9]* failed,| [1-9][0-9]* error\(s\)' "$results/$name.log"; then tail -70 "$results/$name.log"; return 1; fi
  printf '%s OK\n' "$name"
}
git -C "$repo" archive b8dfa8397e4e94b47f335380076242ed904092b5 addons | tar -x -C "$work_dir"
TM_ADDONS_DIR="$work_dir/addons" step baseline run_odoo -i training_management --without-demo --stop-after-init
TM_ADDONS_DIR="$work_dir/addons" PORTAL_ICONS_PHASE=before step before run_odoo shell --no-http < "$repo/tests/probes/portal_icons.py"
step upgrade run_odoo -u training_management --stop-after-init
PORTAL_ICONS_PHASE=after step after run_odoo shell --no-http < "$repo/tests/probes/portal_icons.py"
step replay run_odoo -u training_management --stop-after-init
PORTAL_ICONS_PHASE=preserved step preserved run_odoo shell --no-http < "$repo/tests/probes/portal_icons.py"
