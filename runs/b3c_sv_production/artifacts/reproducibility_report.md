# B3C Reproducibility Report

Two repeated runs per case. The engine must produce the same
status (and the sv2v frontend must produce byte-stable output)
across runs. The sv2v-determinism row probes the STOP-condition
from the B3C brief: 'sv2v produces nondeterministic output across
two runs of the same input'.

| case | phase | statuses | reproducible? |
| ---- | ----- | -------- | ------------- |
| sv_pkg_user | reproducibility_safe | equivalent,equivalent | True |
| sv_iface_user | reproducibility_safe | equivalent,equivalent | True |
| sv_pkg_param | reproducibility_safe | equivalent,equivalent | True |
| ibex_alu.identity | reproducibility_real_rtl | equivalent,equivalent | True |
| sv2v_determinism_ibex_alu | reproducibility_frontend | byte_stable | True |

**All reproducible:** True