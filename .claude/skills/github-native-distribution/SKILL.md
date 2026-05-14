---
name: github-native-distribution
description: TapeOut AI's distribution philosophy — OSS-first, GitHub Action-first, frictionless install, bottom-up adoption. Trigger when the user asks about packaging, install UX, GitHub Action design, marketplace listing, CLI entry point, or any "how do users start using this" question.
---

# github-native-distribution

TapeOut AI ships **bottom-up via GitHub**, not top-down via enterprise
sales. The distribution surface is, in priority order:

1. **GitHub Action** — `uses: tapeoutai/check@v1` in a workflow.
2. **CLI** — `tapeoutai check` for local use and CI systems other than
   GitHub Actions.
3. **Library** — Python import, for users who want to embed FEC into their
   own pipelines.

Anything beyond these three (hosted SaaS, web UI, dashboard, marketplace
beyond the Action listing) is deferred. See
[docs/DEFERRED_WORK.md](../../../docs/DEFERRED_WORK.md).

## Why OSS-first

- **Trust.** A verification tool that ships closed source asks engineers
  to trust a black box about whether their chip is safe. They won't.
  Open source is table stakes for the proof layer.
- **Distribution.** Hardware engineers find tools through GitHub, papers,
  and word of mouth — not through sales calls. A great `README.md` and a
  `uses:` line beat a sales pipeline at the discovery stage.
- **Eval surface.** OSS users run the tool on their own RTL. Their bug
  reports and starred repos are the real eval set.

## Why GitHub Action-first

- **Frictionless install.** Adding a check to a repo should be one PR
  that adds one `.github/workflows/tapeoutai.yml` file. No agent install,
  no auth setup, no account.
- **PR-native UX.** Reviews live in PRs. The check belongs where the
  conversation already is — not in a separate dashboard.
- **Credible signal.** A green/yellow/red check next to "tests passed"
  is the unit of trust developers already understand.

## Install target

The north star for "frictionless":

```yaml
# .github/workflows/tapeoutai.yml
name: tapeoutai
on: pull_request
jobs:
  formal-review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - uses: tapeoutai/check@v1
```

That is the **entire** integration. No tokens (for the OSS check), no
config file, no per-repo setup. Anything that makes that block longer
needs an explicit justification.

A `config:` input may exist for power users, but every option must have
a sane default and the default workflow above must work on any
Verilog/SystemVerilog repo with a recognizable module structure.

## CLI target

```bash
$ tapeoutai check
Analyzing changes vs origin/main...
  mod_a    ✓ EQUIVALENT       equiv_induct   4.1s
  mod_b    ⚠ UNDETERMINED     bmc seq=50    60.0s
  mod_c    ✗ NOT_EQUIVALENT   bmc seq=75    27.4s

3 modules checked: 1 equivalent, 1 undetermined, 1 not equivalent
Counterexample: runs/local/cex/mod_c.v
Exit code: 1
```

Exit codes: `0` = all `EQUIVALENT`, `1` = any `NOT_EQUIVALENT`, `2` = any
`UNDETERMINED` (configurable to be `0` for users who treat undetermined
as soft-fail).

## Why bottom-up matters

Hardware verification tools historically sell into procurement: long
cycles, high price, slow feedback. TapeOut bypasses that by being:

- free to start
- one PR to install
- visible on a public repo's CI badge

The leverage is that one engineer at a serious company can install us
on a Friday. We do not need to convince their VP first.

The corollary: **every speed bump in the install path is a tax on the
funnel.** Auth dialogs, account creation, license keys, Docker images
that take 90s to pull — each one halves the conversion rate. Default to
removing friction.

## Why enterprise / platform sprawl is deferred

Auth, billing, SSO, RBAC, audit logs, hosted dashboards, custom
deployments — these are all real things real customers will eventually
ask for. They are also all infinite work that delays the only thing that
matters right now: a tool that proves what AI ships.

We will build them when an enterprise contract has been signed
contingent on them, not before. Until then, every minute spent on them
is a minute not spent on FEC soundness, real-RTL support, or the
GitHub-native check flow.

## Anti-patterns to refuse

- "We'll launch the CLI first, then add the Action later." Backwards.
  The Action is the install path; the CLI is the power-user fallback.
- "Let's require an API key for the OSS check." No. The OSS check runs
  fully locally in the Action runner.
- "We should host a dashboard so users can see their history." No.
  History lives in `results.json` artifacts on the workflow run, which
  GitHub already hosts for free.
- "Let's add a config file with 40 options." No. Sane defaults; one or
  two opt-ins. The default config should pass the install target above
  on every supported repo.
