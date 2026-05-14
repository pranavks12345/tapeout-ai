#!/usr/bin/env bash
# B3 SV construct test harness.
# For each construct snippet, exercise three frontends:
#   1. plain Verilog mode  (yosys read_verilog        — V2001 baseline)
#   2. SV mode             (yosys read_verilog -sv    — small SV subset)
#   3. SV+formal mode      (yosys read_verilog -sv -formal — accepts assertions)
# Record whether yosys reached `synth -auto-top` without erroring.
# Result tagged: PASS / PARSE_FAIL / SYNTH_FAIL.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SNIP="${HERE}/snippets"
LOG="${HERE}/logs/construct_tests"
mkdir -p "${LOG}"

CSV="${HERE}/artifacts/construct_matrix.csv"
mkdir -p "$(dirname "${CSV}")"
echo "construct,file,mode,verdict,top_module,note" > "${CSV}"

run_one () {
    local snip="$1"
    local mode="$2"            # "v" | "sv" | "sv_formal"
    local top="$3"
    local stem
    stem="$(basename "${snip}" .sv)"
    local read_cmd
    case "${mode}" in
        v)         read_cmd="read_verilog ${snip}";;
        sv)        read_cmd="read_verilog -sv ${snip}";;
        sv_formal) read_cmd="read_verilog -sv -formal ${snip}";;
    esac
    local logfile="${LOG}/${stem}.${mode}.log"
    yosys -q -p "${read_cmd}; hierarchy -top ${top}; proc; opt_clean" \
        >"${logfile}" 2>&1
    local rc=$?
    local verdict
    if [ ${rc} -eq 0 ]; then
        verdict="PASS"
    else
        if grep -qiE "(syntax error|Parser error|Failed to parse|Read verilog .* failed|ERROR.*read_verilog|unsupported)" "${logfile}"; then
            verdict="PARSE_FAIL"
        else
            verdict="SYNTH_FAIL"
        fi
    fi
    local note
    note="$(grep -m1 -iE "(error|warning)" "${logfile}" | head -c 180 | tr ',\n' ';;' )"
    echo "${stem},${snip##*/},${mode},${verdict},${top},\"${note}\"" >> "${CSV}"
}

# (construct, file, top_module)
declare -a CASES=(
    "c01_logic.sv                c01_logic"
    "c02_always_comb.sv          c02_always_comb"
    "c03_always_ff.sv            c03_always_ff"
    "c04_typedef_enum.sv         c04_typedef_enum"
    "c05_packed_struct.sv        c05_packed_struct"
    "c06_localparam.sv           c06_localparam"
    "c07_generate.sv             c07_generate"
    "c08_unique_case.sv          c08_unique_case"
    "c09_assert.sv               c09_assert"
    "c10_multidim_array.sv       c10_multidim_array"
    "c11_package_import.sv       c11_package_import"
    "c12_interface.sv            c12_interface"
)

for entry in "${CASES[@]}"; do
    f="${entry%% *}"
    top="${entry##* }"
    file="${SNIP}/${f}"
    run_one "${file}" v          "${top}"
    run_one "${file}" sv         "${top}"
    run_one "${file}" sv_formal  "${top}"
done

echo "wrote ${CSV}"
