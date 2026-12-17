# Stop Upgrading Your LLM. Start Engineering Your Agent Harness.

**A practical architecture guide to fixing failing coding agents—not by swapping in a bigger model, but by tightening the execution harness around it.**

---

Your coding agent gets stuck in a three-turn loop editing the wrong file, hallucinates a flag, and burns 80,000 tokens before giving up. So you swap in the newest frontier model, pay 3x more per million tokens, and watch it fail in the exact same way.

That frustration is why "harness engineering" has taken over Hacker News—from empirical studies like *HarnessTax* to debates comparing minimalist self-editing harnesses like *Pi* against batteries-included frameworks like *OpenCode*.

Here's the pragmatic truth: **Not every agent failure is a model-intelligence problem—most are harness design failures in context hygiene, tool feedback, and edit constraints.**

---

### Scope & Honesty Note

The harness patterns, empirical themes, and framework references here are grounded in public Hacker News discussions on *HarnessTax*, *Pi*, and *OpenCode*, as well as documented coding-agent benchmarks on diff-only edits and test-loop verification.

The directory layouts, guardrails, and loop configurations below are illustrative patterns I'd build into a production agent harness, not a single framework's official spec.

---

### The Core Mental Model: Four Layers of an Agent Harness

Before you blame the LLM's reasoning, separate your coding agent's surrounding cybernetic loop into four layers.

* **Context Gate.** What enters the prompt before the model thinks (system instructions, repo maps, `AGENTS.md`, and tool schemas)?
* **Tool Wrapper.** How does the agent invoke tools, and how noisy is the `stdout`/`stderr` returned back into context?
* **Edit Contract.** Does the model rewrite entire 600-line files from memory, or is it constrained to targeted diffs?
* **Verification Loop.** Does the agent guess whether its edit worked, or does the harness force a deterministic compile/test check before exiting?

Upgrading the model only tweaks reasoning inside those four walls. Fixing the harness upgrades every model you plug into it.

---

### 1. The Context Gate: Replace Giant Prompts with `AGENTS.md`

**The bottleneck:** You dump a 2,000-line global system prompt plus 40,000 tokens of tool schemas into every session, and the model forgets your test command by turn four.

Context pollution degrades instruction following faster than people admit. When everything is in the prompt, nothing is prioritized.

Keep the root prompt minimal and move repo-specific build, lint, and style rules into a local `AGENTS.md` file (and lazy-loaded task skills) that load only when the agent enters that directory.

```markdown
# AGENTS.md (repo root)
- Run tests with: `pytest -q tests/`
- Never edit generated files under `dist/`
- Always output unified diffs, never full-file rewrites
```

* **Where it runs / What changes:** The harness reads `AGENTS.md` at the working directory level instead of carrying monolithic global instructions.
* **When I'd choose it:** Every multi-repo engineering team using Claude Code, Cursor, Codex, or custom harnesses.
* **Trade-off:** If `AGENTS.md` itself grows past 200 lines, you've recreated the exact same context bloat locally.

---

### 2. The Tool Wrapper: Trim Noisy Output Before It Hits Context

**The bottleneck:** Your agent runs `npm test` or `git diff`, gets 4,000 lines of stack traces and boilerplate back, and blows half its context window on one turn.

Raw terminal output is designed for human eyes, not LLM token budgets. Every line of progress bars, ANSI colors, and repeated warnings dilutes the signal the model actually needs.

Wrap noisy CLI commands with a filtering proxy (like `rtk` or a custom `stdout` trimmer) that strips ANSI codes, collapses repeated lines, and caps output to the relevant failure tail.

```bash
# Harness wrapper: keep only the failing assertions and last 40 lines
pytest -q --tb=short 2>&1 | tail -n 40
```

* **Where it runs / What changes:** Output sanitization sits inside the harness's tool-execution layer, before tool results are appended to message history.
* **When I'd choose it:** Any coding agent running test suites, builds, or log inspections.
* **Trade-off:** Aggressive truncation can hide an earlier root-cause error, so always write the full raw log to a temp file path the agent can inspect if needed.

---

### 3. The Edit Contract: Enforce Diffs Over Full-File Rewrites

**The bottleneck:** You ask the agent to fix a three-line bug in a 400-line module, and it rewrites the whole file—accidentally deleting comments and introducing two regressions.

Full-file rewrites waste output tokens, spike latency, and invite silent deletions. Even frontier models drift when regenerating hundreds of untouched lines.

Constrain the harness to accept only search-and-replace blocks or unified diffs, and reject any edit whose target lines don't match the file on disk.

```text
Rule: Apply edits via exact Target -> Replacement blocks.
On mismatch: return the 10 surrounding lines around the nearest match and require retry.
```

* **Where it runs / What changes:** The file-editing tool in your harness validates exact context matching before touching disk.
* **When I'd choose it:** Always—especially when running smaller or open-weight coding models (like 24GB-class local models) where full-file drift is common.
* **Trade-off:** Exact-match edits fail when the model miscounts whitespace, requiring a clean retry error message.

---

### 4. The Verification Loop: Never Let the Agent Self-Certify

**The bottleneck:** The agent replies *"Fixed!"* with total confidence, and you open the repo to find a syntax error and three broken tests.

Language models predict plausible completion text—they don't know if code compiles until a compiler or test runner tells them.

Build a mandatory verification gate into the harness: before the agent can return a final answer after editing code, the harness runs the repo's linter or targeted test suite and feeds any non-zero exit code straight back into the loop (up to a strict retry cap, like 3 attempts).

* **Where it runs / What changes:** A post-edit hook in the harness runs deterministic checks and blocks task completion until checks pass or max retries are hit.
* **When I'd choose it:** Autonomous bug-fixers, CI bots, and overnight coding agents.
* **Trade-off:** Running full test suites on every edit adds latency; scope the gate to fast unit tests or type-checks (`tsc --noEmit`, `pytest -q`).

---

### Putting It All Together

* **Repo-Scoped `AGENTS.md`:** Cuts global prompt bloat; requires maintaining concise per-repo markdown rules.
* **Tool Output Trimmer (`tail` / `rtk`):** Prevents terminal logs from flooding context; requires a lightweight wrapper around shell execution.
* **Diff-Only Edit Tool:** Eliminates accidental deletions and halves output tokens; requires exact-match validation on disk.
* **Deterministic Verification Gate:** Catches syntax and logic bugs before the agent exits; requires fast local test/lint commands.

---

### The Real Shift

* We're moving from *"Which frontier model should we buy?"* to *"How tight is the feedback loop around the model we already have?"*
* We're moving from *2,000-line static system prompts* to *repository-native `AGENTS.md` files and on-demand skills.*
* We're moving from *full-file rewrites* to *strictly validated diff-only edits.*
* We're moving from *trusting the agent's "Done!" message* to *deterministic test-loop gates before completion.*

---

### Final Thought

A great model inside a sloppy harness still loops, hallucinates edits, and burns your token budget. A mid-sized model inside a tight, well-instrumented harness ships working pull requests.

Before you upgrade your API tier next month, audit your context gate, your tool output wrappers, and your edit verification loop.

What single harness change gave your coding agent the biggest jump in reliability?

---

### Sources

* **Harness Engineering & Empirical Studies (*HarnessTax*, *Pi* vs. *OpenCode*):** [Hacker News Discussion](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEvX9hkJlhIvLR_ZiE0iH9le8EWRg403p8Mjt6mRsDlcsTHI5qUw46TIC2ZnYeBT4lx31xamB3dgr5uxTkCxIAGbhqFuaVz6bjnCYEWgkb2cuNqr227QwP-Vss8iysnLVaqwss=), [HN Pi vs. OpenCode](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHNU04vqpAmqJgo8r6FQRk1S3RzLtyP8pfu4RCTBJd5d4FPkmW1_EUTkQEq2Ht1Cm88uvIeLpoWVJRhrJXgvH0E_vZVD7ZAuAQ-GLj02kYw5kIm7n-1LA6EtZJWkR4FPBwb8MI=)
* **`AGENTS.md` Standard & Modular Context:** [agents.md](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFK-0Fd9Us4Kci3sbPBn4wcKXVYS5hsIs9BByLpPWRBw8SPjEOB14anOV3io3Ic6b18ZS-kxOkBXn5HbOZx9YILgbxv-e3Odg==)
* **CLI Token Trimming (`rtk-ai/rtk`):** [RTK](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHBrMHDuCYQFqNjZlejpRe0gh_0nG1SJmur6DbsLVy_Do_knbd4Z7xNczn9FZDece3NnE0oJRnpJ2xMW26t5yrPobIsyJMLkcf0-Ych)
