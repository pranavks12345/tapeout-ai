# B3B Reproducibility Report

Three repeated runs per case. The engine must produce the
same status (and byte-stable message for error paths)
across runs.

| case | phase | statuses | reproducible? |
| ---- | ----- | -------- | ------------- |
| sv_logic_adder | reproducibility-safe | equivalent,equivalent,equivalent | True |
| sv_always_comb_xor | reproducibility-safe | equivalent,equivalent,equivalent | True |
| sv_always_ff_reset | reproducibility-safe | equivalent,equivalent,equivalent | True |
| interface | reproducibility-unsafe | equivalent,equivalent,equivalent | True |
| package_import | reproducibility-unsafe | equivalent,equivalent,equivalent | True |
| class | reproducibility-unsafe | error,error,error | True |

**All reproducible:** True