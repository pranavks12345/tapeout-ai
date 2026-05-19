#!/usr/bin/env bash
# scripts/linux_signoff_preflight.sh — preflight gate for the
# `linux_sign_off_validation` task.
#
# What it does:
#   1. Runs `scripts/check_signoff_env.py` to probe Docker + image +
#      PDK + host tools and emit a canonical
#      `tool_availability.json`.
#   2. Records the host kernel / arch / Docker version into a
#      summary log.
#   3. Optionally runs a tiny Stage 4 smoke test inside Docker —
#      `yosys -V`, `magic -dnull -noconsole -version`,
#      `netgen -batch lvs -version` — to verify the image actually
#      has the signoff tools and the PDK volume mount works.
#   4. Emits a clear PASS / PARTIAL / FAIL verdict to stdout and to
#      `runs/linux_signoff_preflight_pack/logs/validation.log`.
#
# Exit codes mirror `check_signoff_env.py`:
#   0  PASS    — go run linux_sign_off_validation.
#   2  PARTIAL — Docker-only path works but performance / completeness
#                limits broad signoff. Probably macOS arm64; consider
#                a Linux host.
#   1  FAIL    — missing Docker, image, or PDK. Run the fix steps
#                in `docs/LINUX_SIGNOFF_SETUP.md` before retrying.
#
# Usage:
#   bash scripts/linux_signoff_preflight.sh
#   bash scripts/linux_signoff_preflight.sh --smoke         # run smoke test
#   bash scripts/linux_signoff_preflight.sh --probe-image   # also peek
#                                                            inside Docker
#
# Critical: this script does NOT run real Stage 4 signoff. It only
# verifies the host is capable. Do NOT mark DRC/LVS verified unless
# Magic/netgen actually run on a real netlist.

set -u   # NOT -e: we want to capture failures and print the verdict.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

RUN_DIR="runs/linux_signoff_preflight_pack"
LOG_FILE="$RUN_DIR/logs/validation.log"
TOOL_JSON="$RUN_DIR/artifacts/tool_availability.json"
mkdir -p "$RUN_DIR/logs" "$RUN_DIR/artifacts"

# Parse flags
SMOKE=0
PROBE_IMAGE=0
for arg in "$@"; do
    case "$arg" in
        --smoke)       SMOKE=1;;
        --probe-image) PROBE_IMAGE=1;;
        --help|-h)
            sed -n '2,40p' "${BASH_SOURCE[0]}"
            exit 0;;
        *)
            echo "unknown flag: $arg" >&2
            exit 1;;
    esac
done

{
    echo "=== Linux signoff preflight — started $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
    echo "Host:     $(uname -srm)"
    echo "Repo:     $REPO_ROOT"
    echo "Args:     SMOKE=$SMOKE PROBE_IMAGE=$PROBE_IMAGE"
    echo ""
} | tee "$LOG_FILE"

# ── STEP 1: env probe (Python) ───────────────────────────────────────
echo "--- STEP 1: env probe via check_signoff_env.py ---" | tee -a "$LOG_FILE"
PROBE_ARGS=""
if [[ "$PROBE_IMAGE" -eq 1 ]]; then
    PROBE_ARGS="--probe-image"
fi
# shellcheck disable=SC2086  (we want word-splitting for the empty/single arg case)
python3 scripts/check_signoff_env.py $PROBE_ARGS 2>&1 | tee -a "$LOG_FILE"
PROBE_RC=${PIPESTATUS[0]}
echo "" | tee -a "$LOG_FILE"
echo "[check_signoff_env.py exit=$PROBE_RC]" | tee -a "$LOG_FILE"
echo "" | tee -a "$LOG_FILE"

# Decode the probe verdict (file is canonical; rc is convenience).
if [[ ! -f "$TOOL_JSON" ]]; then
    echo "FAIL: $TOOL_JSON not written by check_signoff_env.py" | tee -a "$LOG_FILE"
    exit 1
fi

PROBE_VERDICT=$(python3 -c "import json; print(json.load(open('$TOOL_JSON'))['verdict'])" 2>/dev/null || echo "FAIL")
echo "Probe verdict: $PROBE_VERDICT" | tee -a "$LOG_FILE"
echo "" | tee -a "$LOG_FILE"

# ── STEP 2: tiny Docker smoke test (optional) ───────────────────────
SMOKE_VERDICT="skipped"
if [[ "$SMOKE" -eq 1 ]]; then
    echo "--- STEP 2: tiny Docker signoff smoke test ---" | tee -a "$LOG_FILE"
    if [[ "$PROBE_VERDICT" == "FAIL" ]]; then
        SMOKE_VERDICT="skipped (probe FAIL)"
        echo "$SMOKE_VERDICT" | tee -a "$LOG_FILE"
    else
        # Resolve PDK_ROOT (honor env var; else use detected).
        PDK_ROOT_RESOLVED=$(python3 -c "import json,os; \
            p=json.load(open('$TOOL_JSON'))['pdk_sky130']['pdk_root_detected']; \
            print(os.environ.get('PDK_ROOT') or p or '')")
        if [[ -z "$PDK_ROOT_RESOLVED" ]]; then
            SMOKE_VERDICT="skipped (PDK_ROOT unresolved)"
            echo "$SMOKE_VERDICT" | tee -a "$LOG_FILE"
        else
            SMOKE_LOG="$RUN_DIR/logs/smoke.log"
            echo "Mounting PDK from: $PDK_ROOT_RESOLVED -> /pdk" | tee -a "$LOG_FILE"
            # Run a 60-second-timeout container; report tools.
            timeout 120 docker run --rm \
                --entrypoint sh \
                -v "$PDK_ROOT_RESOLVED:/pdk:ro" \
                efabless/openlane:latest \
                -c 'echo "--- inside container ---"; uname -srm;
                    for t in yosys openroad magic netgen klayout sta sv2v iverilog verilator; do
                        command -v $t >/dev/null 2>&1 && echo "$t: $(command -v $t)" || echo "$t: missing";
                    done;
                    echo "--- PDK mount ---";
                    ls /pdk 2>/dev/null | head -8 || echo "PDK mount empty / unreadable";
                    test -f /pdk/sky130A/libs.tech/magic/sky130A.tech \
                        && echo "magic_tech_file: ok" || echo "magic_tech_file: MISSING";
                    test -f /pdk/sky130A/libs.tech/netgen/sky130A_setup.tcl \
                        && echo "netgen_setup_file: ok" || echo "netgen_setup_file: MISSING";
                    ' > "$SMOKE_LOG" 2>&1
            SMOKE_RC=$?
            cat "$SMOKE_LOG" | tee -a "$LOG_FILE"
            echo "[docker smoke exit=$SMOKE_RC]" | tee -a "$LOG_FILE"
            if [[ $SMOKE_RC -eq 0 ]] \
                && grep -q "magic: " "$SMOKE_LOG" \
                && grep -q "netgen: " "$SMOKE_LOG" \
                && grep -q "magic_tech_file: ok" "$SMOKE_LOG" \
                && grep -q "netgen_setup_file: ok" "$SMOKE_LOG"; then
                if grep -q "magic: missing" "$SMOKE_LOG" \
                    || grep -q "netgen: missing" "$SMOKE_LOG"; then
                    SMOKE_VERDICT="FAIL (magic/netgen missing inside image)"
                else
                    SMOKE_VERDICT="PASS"
                fi
            elif [[ $SMOKE_RC -eq 124 ]]; then
                SMOKE_VERDICT="TIMEOUT (Docker on macOS arm64 is slow)"
            else
                SMOKE_VERDICT="FAIL (rc=$SMOKE_RC; see logs/smoke.log)"
            fi
        fi
    fi
    echo "Smoke verdict: $SMOKE_VERDICT" | tee -a "$LOG_FILE"
    echo "" | tee -a "$LOG_FILE"
fi

# ── STEP 3: final verdict ───────────────────────────────────────────
echo "--- STEP 3: final verdict ---" | tee -a "$LOG_FILE"

FINAL_VERDICT="$PROBE_VERDICT"
# Smoke can downgrade PASS → PARTIAL/FAIL but cannot upgrade PARTIAL → PASS.
if [[ "$SMOKE" -eq 1 ]]; then
    case "$SMOKE_VERDICT" in
        PASS) ;;  # leave probe verdict alone
        TIMEOUT*)
            if [[ "$FINAL_VERDICT" == "PASS" ]]; then
                FINAL_VERDICT="PARTIAL"
            fi
            ;;
        FAIL*)
            FINAL_VERDICT="FAIL"
            ;;
    esac
fi

{
    echo ""
    echo "=== Linux signoff preflight — FINAL ==="
    echo "  probe_verdict: $PROBE_VERDICT"
    echo "  smoke_verdict: $SMOKE_VERDICT"
    echo "  FINAL:         $FINAL_VERDICT"
    echo ""
    case "$FINAL_VERDICT" in
        PASS)
            echo "Next: run 'linux_sign_off_validation' on this host."
            ;;
        PARTIAL)
            echo "Next: a real signoff run is possible BUT performance"
            echo "      or completeness is degraded on this host."
            echo "      See artifacts/macos_limitations.md and"
            echo "      artifacts/linux_cloud_setup_checklist.md."
            echo "      For broad claims, run on Linux x86_64."
            ;;
        FAIL)
            echo "Next: install missing components per"
            echo "      docs/LINUX_SIGNOFF_SETUP.md, then re-run this"
            echo "      script. Do NOT proceed to linux_sign_off_validation."
            ;;
    esac
    echo ""
    echo "Tool availability:  $TOOL_JSON"
    echo "Full log:           $LOG_FILE"
} | tee -a "$LOG_FILE"

case "$FINAL_VERDICT" in
    PASS)    exit 0;;
    PARTIAL) exit 2;;
    *)       exit 1;;
esac
