# Competitive Positioning

## The defensible lane

> **Formal-first + GitHub-native + fail-closed proof artifacts.**

Each of the three terms in that lane is necessary; all three together
exclude the categories where TapeOut would lose.

### Formal-first

Every verdict comes from a proof primitive, not from a generator's
confidence score. The B9 contract — "bounded BMC alone never implies
forever-equivalence" — is the architectural commitment that distinguishes
us from any LLM-judge approach. We measure soundness with a
`false_equivalent_rate`; competitors that don't are not in the same
category.

### GitHub-native

The check is a GitHub Action that runs entirely in the user's runner. No
account, no backend, no API key. This is the distribution flank where the
incumbents (commercial FEC + EDA verification tools) can't follow without
fundamentally changing their business model. See
[.claude/skills/github-native-distribution/](../../../.claude/skills/github-native-distribution/SKILL.md).

### Fail-closed proof artifacts

`UNDETERMINED` and `ERROR` are first-class verdicts, and every run
produces a checked-in artifact bundle (results.json + Yosys log + CEX
reproducer). Reviewers can verify any claim against the artifact without
re-running the tool. Competitors that ship a green/red without receipts
ship a black box.

---

## Category map

| Category | Examples (illustrative, not endorsed) | Their game | Why TapeOut is different |
|---|---|---|---|
| Commercial FEC | Synopsys Formality / VCS Verdi / Conformal | Top-down enterprise sales; closed-source proof engines; on-prem licenses | OSS-first; GitHub-native install; OSS proof engine (Yosys); free at the wedge |
| AI hardware copilot | Various LLM-RTL startups | Generate / suggest RTL edits; quality scored by an LLM judge | We do not generate. We *prove* whether a generated diff is safe. Different layer of the stack. |
| Formal property tools | OneSpin / JasperGold | Property-verification IP; mostly used on safety-critical sub-blocks | We start at equivalence, not properties. Property verification is Phase 7. |
| EDA dashboards | Various | UI on top of pre-existing flows | Dashboards don't gate merges. Reviews live in PRs. |
| Open-source FEC | yosys `equiv_*` / EQY / SymbiYosys | Primitives; not products | We *build a product on top* of these primitives, with a soundness contract and a PR-native UX. |
| Generic AI verification | Various | Vague "AI checks your code" framings | We have a measurable metric (false-EQUIVALENT rate) and a published soundness contract. |

## What competitors can copy

In order of how easily they can:

1. **The Yosys-based FEC primitive.** OSS; anyone can call it. *Mitigation:*
   the moat is not the primitive, it is the contract (B9), the soundness
   regression suite (B3D-style benchmarks across real RTL), and the depth
   of audited corner cases. A naïve copy will produce false-EQUIVALENT
   verdicts on the first sequential design they hit.
2. **The Action surface and the PR comment template.** Markdown +
   `action.yml`. Plausibly cloned in a weekend. *Mitigation:* surface is
   only as good as the engine behind it; a clone shipped without the
   regression suite will be a hollow demo within one PR cycle.
3. **The eval JSON schema.** Public via
   [.claude/skills/eval-harness/](../../../.claude/skills/eval-harness/SKILL.md).
   *Mitigation:* publishing the schema **is** the moat — copies have to
   publish their numbers in our format, which makes head-to-head
   comparison possible and embarrassing for hand-wavy claims.

## What is hard to copy

1. **A reproducible, labeled real-RTL benchmark cohort.** B3D's
   `digest 3de14b25fcd835ee` is a real thing. Building that for a new
   tool is months of work — and it has to come *with* a soundness
   contract or it's a vanity number.
2. **A soundness audit trail.** Every B-number (B1, B4, B5, B6, B9,
   B3A–D, B9-followups) is a written audit of a failure mode the engine
   no longer has. Competitors arriving later have to do those audits
   themselves; we have the head start.
3. **The "fail-closed" reputation.** Trust is earned one PR at a time. A
   single shipped false-EQUIVALENT torches that reputation; the bar is
   asymmetric.
4. **Process discipline encoded in skills/commands** (`.claude/skills/`,
   `.claude/commands/`). The B9 contract is not just code — it's also a
   skill that future contributors invoke. That structural commitment is
   harder to copy than the code itself.

## What we must prove technically

| Claim | Evidence today | Required before claim is public |
|---|---|---|
| "`false_equivalent_rate = 0` on labeled real-RTL set" | B3D: 12 mutations, 0 false EQUIVALENT, reproducible | Same metric at 5–10× scale (B3E target ≥ 60 mutations) |
| "Counterexamples re-simulate end-to-end" | B9-followup: 4/4 CEX had empty `differing_outputs` — *not* yet at the bar | Parser fix + measured `cex_extraction_success_rate` on a labeled set |
| "p95 runtime ≤ N s on real RTL" | B3D p95 = 37.58 s; B3C ibex_alu p95 = 2.64 s | Strict timeout enforcement (B9-followup-2) so the published budget is the real budget |
| "Reproducible across runs" | B9-followup: verdict-level 12/12 = 100%; byte-level 0/12 (Yosys log timestamps) | Continue advertising verdict-level only; never claim byte-level |
| "GitHub Action installs in one PR" | Not yet built | Phase 2 (T4 in [roadmap_30_60_90.md](roadmap_30_60_90.md)) |
| "Eval-harness gate in CI" | Not yet built | Phase 5 (T7) |

## What public OSS adoption could look like

Sequence:

1. **Phase 2 GA.** Action listed on the marketplace. README has three
   working PR examples on a public picorv32 fork. Zero hype.
2. **First 10 external users.** Hardware engineers at small chip teams.
   Hand-held via GitHub issues. We watch which RTL constructs surface as
   `UNDETERMINED` or `ERROR` and feed those into B3F+ planning.
3. **First 100 stars.** Bug reports become the eval set. We add a
   weekly-rebuilt benchmark cohort from anonymized failures.
4. **First named adoption** (a public chip project running the Action on
   their main repo). This becomes the case study, *with their permission*,
   in the README. Numbers are quoted from the artifact tree on their
   workflow runs — not from our internal benchmarks.

Anti-pattern to avoid: chasing OpenROAD / OpenLane partnership announcements
before the wedge has organic OSS adoption. Partnerships before product-pull
is the same trap that buried the pre-pivot codebase.

## Defensibility — one sentence

**A verification tool is defensible to the extent that its `false-safe
rate` is measurable, traceable to a checked-in run log, and lower than
every competing tool's measured rate. Everything else is a feature.**

Our entire repo discipline (CLAUDE.md hard rules, TESTING_RULES.md, the
B-number audit chain) is structured around making that measurement
credible. The moat is the audit trail.
