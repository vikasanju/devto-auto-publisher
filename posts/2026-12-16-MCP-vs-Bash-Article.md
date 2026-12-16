# MCP vs. Bash: Why Your Coding Agent Doesn’t Need 44,000 Tokens of JSON Schemas

**A practical architecture map for deciding when your agent needs Model Context Protocol governance—and when a plain bash shell beats it on tokens, latency, and reliability.**

---

You connect five MCP servers to your coding agent—GitHub, Sentry, Postgres, Slack, and Playwright—and open a fresh session. Before you type a single word, 44,000 tokens of JSON tool schemas are already sitting in your context window.

Your agent hasn't read one line of your codebase yet, and it's already paying the "MCP tax" on every turn. That bloat is why Peter Steinberger (creator of OpenClaw) sparked a firestorm by calling MCP a mistake and arguing that bash is better.

Here's the pragmatic truth: **Not every agent integration needs a protocol—use Bash for local inner-loop speed and token economy, and reserve MCP for multi-user OAuth boundaries and stateful SaaS.**

---

### Scope & Honesty Note

The token numbers, protocol mechanics, and benchmarks in this article come from documented developer audits, Anthropic's Tool Search documentation, and public community benchmarks (such as GitHub MCP's ~18,000-token footprint across ~27 tools and 44,000–67,000+ tokens across 5–7 eager-loaded servers).

The configuration sketches, proxy patterns, and architectural tiers below are illustrative blueprints I'd use to structure a production coding harness, not rigid vendor mandates.

---

### The Core Mental Model: Four Boundaries That Decide Protocol vs. Shell

Before you rip out every MCP server or rewrite every bash script, split your agent's tool surface into four distinct boundaries.

* **Discovery Cost.** How many tokens does the model burn just learning what tools exist before it takes its first action?
* **Composability.** Can the agent filter, pipe, and chain outputs in one turn (`git diff | grep ...`), or does every filter step require another LLM round-trip?
* **Session State.** Does the tool spin up cleanly per command (`gh pr view`), or does it hold expensive persistent state like an open browser tab?
* **Trust & Auth Boundary.** Does the tool run on your local machine with your own credentials, or on a shared server handling per-user OAuth tokens and untrusted inputs?

Bash dominates the first two boundaries. MCP exists for the last two.

---

### 1. The Token Budget Bottleneck: Eager MCP vs. Native Bash

**The bottleneck:** Your team connects GitHub, Sentry, and internal Jira MCP servers, and Time-to-First-Token (TTFT) spikes while tool-selection accuracy drops from choice overload.

When an MCP client eager-loads 100 to 150 tools at session start, the model has to parse 44,000 to 67,000+ tokens of JSON schemas on every prompt. GitHub's MCP server alone consumes roughly 18,000 tokens for ~27 tools.

A bash-first setup flips that math completely. You give the agent a single `bash` tool definition (~100 tokens) and let it lean on decades of pre-training—models already know `git`, `gh`, `curl`, and `jq`, and can run `--help` on demand.

```bash
# 100-token tool definition vs. 18,000-token GitHub MCP schema
gh pr list --state open --json number,title,author | jq '.[] | select(.author.login == "alex")'
```

* **Where it runs / What changes:** The agent runs locally inside a shell harness with standard CLI binaries (`gh`, `psql`, `jq`) instead of eager-loading local stdio MCP servers.
* **When I'd choose it:** Local coding agents, solo developer workflows, and any repo where standard CLIs already exist.
* **Trade-off:** Raw bash is a "YOLO" security posture—if the agent runs in your main shell, it inherits every secret in your environment variables.

---

### 2. The Round-Trip Bottleneck: Unix Pipes vs. JSON-RPC Loops

**The bottleneck:** Your agent takes six turns and 25 seconds just to fetch a JSON payload, filter three fields, and inspect a matching file.

Every MCP call is a single-purpose JSON-RPC round-trip. If an MCP tool returns a 10,000-line JSON dump, the model has to ingest that entire blob into context, burn tokens reasoning over it, and issue a second tool call.

Unix pipes eliminate those intermediate turns. An agent in bash chains `&&`, `| grep`, and `| jq` in a single execution block, slashing both token consumption (often 2x–3x lower than MCP equivalents) and total wall-clock latency.

```bash
# Single turn: fetch logs, filter errors, and extract stack traces without flooding context
kubectl logs deploy/api --tail=500 | grep -E "ERROR|Panic" | tail -n 20
```

* **Where it runs / What changes:** Output filtering moves from the LLM's context window down to OS-level pipes before `stdout` ever reaches the model.
* **When I'd choose it:** Log triage, codebase search, database inspection, and any workflow with noisy terminal output.
* **Trade-off:** You lose strict schema validation—badly quoted bash commands or platform differences (macOS vs. Linux flags, PowerShell vs. bash) can cause syntax retries.

---

### 3. The Scale Bottleneck: When You Actually Need 50+ Tools (Lazy-Loaded MCP)

**The bottleneck:** Your platform team insists on MCP for internal SaaS tools (Slack, Notion, Google Docs, Linear) where no clean CLI exists, but eager-loading them blows past your context budget.

You don't have to abandon MCP to fix the 44,000-token tax. Modern harnesses solve cold-start bloat with **deferred loading**—Anthropic's Tool Search (`defer_loading: true`) automatically kicks in once tool definitions cross 10% of the context window (~10K+ tokens).

Instead of dumping every schema upfront, the client exposes a lightweight Regex or BM25 search index. When the agent needs Linear or Slack, it queries the index and pulls only the 3 to 5 matching schemas (~3,000 tokens), cutting initial schema overhead by 85% to 95%.

```json
{
  "type": "mcp_toolset",
  "server": "linear",
  "default_config": { "defer_loading": true }
}
```

* **Where it runs / What changes:** Your agent harness or API client swaps static schema injection for on-demand tool discovery.
* **When I'd choose it:** Multi-SaaS integrations without mature CLIs, or teams standardized on Claude Code / API clients that natively support deferred tool search.
* **Trade-off:** Tool discovery adds one extra search turn before the first use of a new tool, and Regex/BM25 matching can miss poorly named tools.

---

### 4. The Latency Exception: Stateful Sessions (Browser & IDE Loops)

**The bottleneck:** You wrap Playwright or a headless debugger in a CLI command, and your agent slows to a crawl spawning a fresh browser process on every click.

Stateless CLIs pay a process-startup penalty on every invocation. For `git` or `grep`, that's milliseconds; for a Chromium instance or a persistent database tunnel, it's seconds per step.

This is where persistent `stdio` or HTTP-backed MCP servers legitimately outperform bash wrappers. Keeping one live Playwright session open across 15 reactive UI steps avoids cold-starting a subprocess 15 times.

* **Where it runs / What changes:** A long-lived MCP daemon holds the browser or debugger state in memory across turns while the agent sends lightweight action calls.
* **When I'd choose it:** Browser automation, live UI inspection, language-server (LSP) queries, and multi-step stateful debugging.
* **Trade-off:** You now have to babysit background daemons—zombie Node/Python processes, port collisions, and silent transport disconnects are real operational tax.

---

### 5. The Security & Multi-Tenant Boundary: Sandboxed MCP + CLI Bridges

**The bottleneck:** Security blocks your agent rollout because a raw bash tool can read `~/.ssh` or `.env`, and public MCP feeds (like Sentry error logs) expose you to prompt-injection "Agentjacking."

In a multi-user or enterprise environment, giving an LLM raw shell access on a shared host is non-negotiable risk. MCP earns its complexity here by enforcing typed parameters, per-user OAuth scoping, and explicit permission gates between what an agent *reads* and what it *executes*.

The sharpest teams combine both worlds using **MCP-to-CLI bridges** inside a container. They keep OAuth and policy enforcement in an isolated MCP gateway, while exposing a clean, pipe-friendly CLI inside the agent's sandbox—and trim noisy `stdout` with a token-compression proxy like `rtk` before it hits the model.

```text
[Agent in Sandbox] --(bash + jq)--> [CLI Bridge / rtk] --(OAuth + Policy)--> [Remote MCP Gateway]
```

* **Where it runs / What changes:** The agent runs inside a locked-down container with zero host credentials, talking to external SaaS only through an audited gateway.
* **When I'd choose it:** Production customer-facing agents, CI/CD auto-remediation bots, and enterprise engineering orgs with compliance boundaries.
* **Trade-off:** Highest infrastructure overhead—you're maintaining container images, gateway auth, and schema-to-CLI wrappers.

---

### Putting It All Together

* **Local Bash + Standard CLIs (`gh`, `jq`, `curl`):** Drops schema overhead to ~100 tokens and cuts round-trips via Unix pipes; requires zero extra infra, but inherits host shell permissions.
* **Deferred MCP (Tool Search):** Cuts eager-loading bloat by 85%–95% for 50+ SaaS tools; requires a client that supports `defer_loading` or a routing proxy.
* **Persistent MCP Daemons:** Eliminates subprocess cold-starts for stateful tools like Playwright; requires daemon lifecycle and reconnect handling.
* **Sandboxed Container + MCP Gateway Bridge:** Enforces per-user OAuth and isolates untrusted data from host secrets; requires container sandboxing and gateway maintenance.

---

### The Real Shift

* We're moving from *"Should we use MCP or Bash?"* to *"Which boundary—inner-loop execution or outer-loop governance—does this tool sit on?"*
* We're moving from *eager-loading 44,000 tokens of JSON schemas* to *lazy-loading schemas on demand or discovering flags via `--help`.*
* We're moving from *dumping raw API blobs into the context window* to *filtering payloads at the OS pipe or CLI proxy layer before a token is billed.*
* We're moving from *implicit trust in local shell and MCP responses* to *containerized sandboxes that treat external logs and tool outputs as untrusted input.*

---

### Final Thought

MCP wasn't a mistake—treating it as a universal replacement for the Unix shell was. Protocols shine when you need typed contracts, OAuth boundaries, and persistent state across trust zones.

For everything else inside your local coding loop, `bash` has had 50 years of composability baked into both Linux and your model's training weights. Don't pay a 44,000-token protocol tax just to avoid writing a three-line shell command.

Where have you seen MCP genuinely beat a plain CLI in your own stack—and where did ripping out an MCP server immediately speed up your agent?

---

### Sources

* **Anthropic Tool Search & Deferred Loading (85%–95% Context Reduction):** [Wati Engineering](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFJW8CwRxuFZWQ7l4uKbKnc7Lz-3XM-5J7N33Wom22ImZN_V2XSK-nK2u-xMMEkaJchehZcTGOkFdxI0i4zlLsclgMzbMarb22DJZqMTXisljzkct93B54WV9K_lVwLCsiwE3ICgLM3ktGWNnxcQPUBJh8=), [Claude Docs / Cyrus](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQETPqCSD_k1jxACCTmeQd3dKGX4iRn3eFeXjJeNn4XqiVvsh9G0UrqFWxbJVTsNEnkQlb8bEji-D-wvWqc_9gFYV2R0Jfm1Z9E-2fUyKZArO8uIrlVXkJZN43HWOIQwh7UOtVNHNGwkHiDv9Kg7DMJ0F9eVixnC-rpgZG_tbD9kfTIC1rxfgtcj)
* **GitHub MCP (~18K Tokens) & 44K–67K+ Multi-Server Schema Overhead:** [Claude World](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEltgTrc1iCrdbeZUvcKvNzNz_DHR5wF7ptKiP7zR0tH8k0wWEPIDuhAOnkK9xdtAXAkoVjBV2-m2maUgPxdjKaltxaD33e0BDM4JWu6HnbbNmKISXQRfQvwHeSixgKMkzQYBf5749afg==), [LeanZero](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFt6LWrNml0UXHr4Nt9NK7PdbiSdtFH57qd0dTgp7zH2FrztI44w1MuY6FmiH97PzeScSD6NGxhIfCRMzUCKZuHOBsof24cQcjB9pRR279ZaZMv3ezlxmIGkqtGGXCepWmAJO1QCMcboyCpuDh5TbXw)
* **Peter Steinberger (*"MCP were a mistake"*) & CLI vs. MCP Benchmarks:** [Firecrawl](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEsstLUM19DpYc4vSH63ZxU9QfBupjaMHNZcL5os9bBn6imsOXcUhbyeaIxU2I8o0OIC09ORVRXhOdUYYsorsXfAo8A7rk25u4snPBKE4jMyVEbmshvASXc97ahO3Gn), [Hacker News Discussion](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH3VI0dd4IgA8GAe87eE2iVYPT5sLD97TepM5tr0wirMZeKZkRn-Stlg6_d0DZv_60Vb1wsih35LI2z9Rn-_eKPZ4PqBK8_j4-BMdOThR1_MMzERA-zWYJPYUb5EQfL0YCWbg=), [Matthew Hall](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEbIK70cLmBwgDY38rW7mtx7p82oLkkINnbUrX3Zow9udsxfl0gPSEI2d79uLqVTp-0_O-nhaAiTxSreF7gKiXLXGIHqxOd4TURr3zeIvU3_L99nMWvcXXIOKL_YzpMT_zEf2e4LogS3b6OnMSHxELLWw==)
* **Token Compression Proxies (`rtk-ai/rtk`):** [RTK](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHBrMHDuCYQFqNjZlejpRe0gh_0nG1SJmur6DbsLVy_Do_knbd4Z7xNczn9FZDece3NnE0oJRnpJ2xMW26t5yrPobIsyJMLkcf0-Ych)
* **Agentjacking & MCP Security Boundaries:** [The Hacker News](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGfOJ9hISsv5mYschZLHGg_KM9fNd9aTWeZYLvuV0ix0ly6XyoVUCIu5_2JyDF8cTOdZBI_RTbAvGzugzlTXls-yYhvLPEVI55zMR6Jnjam_uGS0_0oLdBBpqurFYp08Uqd5Pk4jAdL5K6yDwto5hcrLmGbdZWWwpT2njwvDOMj9Jk=)
