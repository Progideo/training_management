#!/usr/bin/env bash
set -euo pipefail
old=$(mktemp -d)
trap 'rm -rf -- "$old"' EXIT
git archive b8dfa8397e4e94b47f335380076242ed904092b5 addons | tar -x -C "$old"
run() {
    local source=$1 log=$2
    shift 2
    docker run --rm -i --name "${TM_CI_ID}_odoo" --network "$TM_CI_ID" \
        -e HOST=postgres -e USER=odoo -e PASSWORD=fictional_ci_password \
        -v "$source:/mnt/extra-addons:ro" -v "${TM_CI_ID}_data:/var/lib/odoo" \
        "$ODOO_IMAGE" odoo "$@" -d tm_suite_test --workers=0 --max-cron-threads=0 \
        > "$TM_RESULTS_DIR/$log.log" 2>&1
}
probe() {
    { echo "phase = '$2'"; cat tests/probes/portal_icons.py; } | run "$1" "$2" shell --no-http
    grep -F "PORTAL_ICONS_OK $2" "$TM_RESULTS_DIR/$2.log"
}
run "$old/addons" baseline -i training_management --without-demo --stop-after-init
probe "$old/addons" before
run "$PWD/addons" upgrade -u training_management --stop-after-init
probe "$PWD/addons" after
run "$PWD/addons" replay -u training_management --stop-after-init
probe "$PWD/addons" preserved
