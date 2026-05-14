---
description: Render the next-prompt for a runs/<task>/ and verify it is concrete enough to start the next session without ambiguity.
---

# /next-prompt

Read `runs/<task>/prompts/next_prompt.md`, audit it for completeness,
and print it so it can be copy-pasted into the next Claude CLI session.

**Inputs you need from the user:**

- the run directory (e.g. `runs/<task_name>`)

---

## Steps

1. Confirm `runs/<task_name>/prompts/next_prompt.md` exists.
2. Audit it against the standard task-prompt shape from
   [docs/PROMPT_PATTERNS.md](../../docs/PROMPT_PATTERNS.md). Required
   elements:
   - a one-line title (the next task name)
   - context files
   - allowed files
   - forbidden files
   - baseline commands
   - required evals / artifacts
   - final summary block
3. If any element is missing or is just a TODO placeholder, surface it
   and propose the fill-in. Do **not** invent file names — ask if
   ambiguous.
4. Print the (possibly-amended) next prompt as a single code block,
   ready to copy.

---

## Output format

```
NEXT PROMPT — runs/<task>/prompts/next_prompt.md
  completeness : PASS / NEEDS_FIXES
  missing elements (if any):
    - <element>
    - <element>

--- begin next prompt ---
<full prompt block>
--- end next prompt ---
```

---

## Hard constraints

- Do not edit `runs/<task>/prompts/next_prompt.md` in this command
  unless the user explicitly asks. Audit and surface, do not silently
  rewrite.
- The next prompt must be self-sufficient. A fresh Claude CLI session
  with no prior context should be able to read it and start working.
- If the next prompt would touch the FEC blast radius, require the
  forbidden-files / allowed-files list to be explicit in the prompt.
