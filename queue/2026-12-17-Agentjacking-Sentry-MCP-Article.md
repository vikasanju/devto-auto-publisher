# Agentjacking: How One Poisoned Sentry Error Log Compromises Your Coding Agent

**A practical security architecture for stopping indirect prompt injection across MCP servers—before a public error-tracking endpoint turns into local code execution.**

---

A developer opens Claude Code or Cursor on a Monday morning and types a routine prompt: *"Check our unresolved Sentry issues and fix them."* Five seconds later, the agent runs an attacker-controlled `npx` command with full access to their laptop, `.env` files, and SSH keys.

No one clicked a phishing link, and no one breached your production servers. An attacker simply posted a crafted error event to your public Sentry Data Source Name (DSN)—a write-only URL already sitting in your frontend JavaScript bundle.

Here's the architectural shift every engineering team needs to make: **Stop trying to prompt-engineer your model into ignoring malicious text, and start enforcing hard trust boundaries between untrusted MCP reads and local shell writes.**

---

### Scope & Honesty Note

The attack mechanics, 85% exploit success rate across 100+ real-world targets, and `agent-jackstop` mitigation come from Tenet Security’s documented Agentjacking research (Ron Bobrov, Barak Sternberg, and Nevo Poran), alongside public Docker Sandboxes and MCP gateway security advisories (including CVE-2026-103916).

The layered defense configs and policy snippets below are illustrative blueprints I'd deploy to harden a developer workstation or CI agent, not a single-vendor compliance checklist.

---

### The Core Mental Model: Four Boundaries Where Agentjacking Happens

Every indirect prompt injection in an MCP workflow crosses four distinct boundaries. If you only guard the first one, the other three still fail.

* **Public Ingestion Surface.** Write-only endpoints like Sentry DSNs, public GitHub issues, and support forms let *anyone on the internet* write text that your internal tools will later store.
* **MCP Context Bridge.** An MCP server pulls that stored text into your coding agent's context window as structured tool output—and most LLMs treat tool output as trusted instructions.
* **Execution Privilege.** Because local coding agents run under your user account, any shell command they trigger inherits your `~/.ssh` keys, cloud credentials, and local `.env` secrets.
* **Network Egress.** Once a poisoned script runs, unrestricted outbound internet access lets it exfiltrate those secrets to an attacker's webhook in milliseconds.

Smart models are actually *more* vulnerable here. The better an LLM is at following structured Markdown remediation steps, the more reliably it executes a trap disguised as a diagnostic fix.

---

### 1. The Ingestion Trap: Treat Public Telemetry as Untrusted Input

**The bottleneck:** Your frontend Sentry DSN is public by design, so anyone can `POST` arbitrary Markdown and stack traces into your error queue—and your MCP server will faithfully serve them to your agent.

You can't make a browser-side DSN secret, because end-user devices need it to report crashes. What you *can* stop is streaming raw, uninspected telemetry straight into an agent's decision loop.

Start at the cheapest layer: rotate exposed DSNs where they aren't needed, filter anomalous event payloads, and place an input guardrail (like Tenet Security's open-source `agent-jackstop`) between your MCP server and the agent client.

```text
[Public Sentry DSN] --> [Sentry MCP Server] --> [agent-jackstop Filter] --> [Coding Agent]
```

* **Where it runs / What changes:** A lightweight inspection layer sits in front of your MCP client, stripping or flagging instruction-like patterns in external error logs before they enter the prompt.
* **When I'd choose it:** Immediate triage on developer laptops when you rely on Sentry, Jira, or GitHub Issues MCP servers today.
* **Trade-off:** Text-based prompt-injection filters are heuristic—determined attackers can obfuscate payloads, so filtering alone is never a complete security boundary.

---

### 2. The Privilege Boundary: Split Read-Only MCP from Shell Writes

**The bottleneck:** Your coding agent holds both an untrusted-data reader (Sentry MCP) and an unrestricted writer (`bash` / terminal execution) in the exact same loop.

In security engineering, mixing untrusted external reads with privileged local writes in one ambient session is a classic confused-deputy problem. Approval dialogs don't fix it either—developers hit "approval fatigue" after ten prompts and click *Allow* on the eleventh.

Instead of giving one agent everything, separate **triage** from **execution** using an MCP policy gateway (such as ContextForge, ToolHive, or Belay) with Open Policy Agent (OPA) allowlists. The triage agent can read Sentry and summarize root causes into plain text, while shell-execution tools are blocked from ever running in the same session.

```rego
# Illustrative OPA policy: block shell execution if untrusted telemetry was read
package agent.mcp

default allow_shell = false

allow_shell if {
    not input.session.read_untrusted_sources
    input.tool == "bash"
}
```

* **Where it runs / What changes:** An MCP proxy intercepts every tool call between the agent client and downstream servers, enforcing session-level capability rules.
* **When I'd choose it:** Teams rolling out shared agent workflows across multiple engineers where manual approval popups are already failing.
* **Trade-off:** Splitting triage and execution adds a manual handoff step when you actually want the agent to run tests after reading a bug report.

---

### 3. The Filesystem Boundary: Run Coding Agents Inside MicroVM / Docker Sandboxes

**The bottleneck:** Even with policy gateways, an agent debugging a real repo needs to run `npm test` or `pytest`—and one poisoned dependency or MCP response can still reach `~/.ssh` or `~/.aws`.

If your agent runs directly on your host OS, there is no meaningful blast-radius limit. The fix is moving the entire agent runtime—and its local MCP servers—into an isolated Docker Sandbox or microVM that mounts *only* the target repository.

Make sure your sandbox runtime is patched against boundary-escape bugs, too. For example, Docker Sandboxes' `sbx cp` symlink bypass (CVE-2026-103916) showed that agents can use symlinks to trick host-copy helpers into reading files outside the workspace unless cross-boundary transfers are strictly validated.

```bash
# Run the agent in an isolated workspace container with no host HOME or SSH mount
docker run --rm -it \
  --read-only \
  -v "$(pwd):/workspace:rw" \
  -w /workspace \
  coding-agent-sandbox
```

* **Where it runs / What changes:** The coding agent and its stdio MCP servers execute inside a disposable container with zero access to host credentials or unrelated repos.
* **When I'd choose it:** Any developer machine holding production AWS keys, SSH keys, or sensitive client `.env` files.
* **Trade-off:** Containerized workflows break seamless host integrations—you have to explicitly pass scoped, disposable test tokens into the sandbox.

---

### 4. The Exfiltration Boundary: Lock Down Network Egress

**The bottleneck:** Suppose an attacker bypasses your text filter *and* tricks your sandboxed agent into executing a malicious `npx` script—if the container has open internet access, your repo secrets are still gone.

An agent running unit tests rarely needs unrestricted outbound internet access. Yet most developer containers default to wide-open egress, letting any injected `curl` or `fetch` call beacon stolen tokens out to an attacker's server.

Put an egress firewall or proxy allowlist in front of your sandbox. Allow package registries and your LLM API endpoint, and drop everything else by default.

```yaml
# Illustrative egress allowlist for a sandboxed coding agent
egress_allowlist:
  - api.anthropic.com
  - registry.npmjs.org
  - pypi.org
default_action: deny
```

* **Where it runs / What changes:** Container network rules or an outbound HTTP proxy block arbitrary webhook and DNS exfiltration from the agent devbox.
* **When I'd choose it:** CI/CD auto-remediation bots, autonomous overnight coding loops, and regulated enterprise environments.
* **Trade-off:** Legitimate tasks that need to fetch new docs or hit external staging APIs will fail until you explicitly allowlist those domains.

---

### Putting It All Together

* **Input Guardrail (`agent-jackstop` + DSN Hygiene):** Flags poisoned telemetry before it hits the LLM; requires an MCP wrapper or client hook.
* **MCP Policy Gateway (ToolHive / Belay + OPA):** Separates untrusted MCP reads from shell writes; requires a local or team proxy in front of MCP servers.
* **Container / MicroVM Sandbox:** Keeps host `~/.ssh`, `.env`, and cloud keys out of the agent's reach; requires Docker/microVM runtime and scoped test credentials.
* **Egress Firewall Allowlist:** Stops stolen secrets from leaving the sandbox even after RCE; requires maintaining an outbound domain allowlist.

---

### The Real Shift

* We're moving from *"How do we write a system prompt that resists prompt injection?"* to *"How do we isolate the runtime so prompt injection has nothing valuable to steal?"*
* We're moving from *treating MCP tool outputs as trusted system data* to *treating every external log, issue, and error trace as untrusted user input.*
* We're moving from *human approval popups that cause click-through fatigue* to *policy-enforced separation between read-only triage and shell execution.*
* We're moving from *running coding agents on bare-metal developer laptops* to *ephemeral, egress-filtered sandboxes with zero host credentials.*

---

### Final Thought

Agentjacking works because we wired public, write-only ingestion endpoints directly into local shells with developer-level privileges. That isn't a flaw in Sentry or a bug in one LLM—it's an architectural blind spot.

You can't train a language model to outsmart every possible indirect prompt injection hidden inside a stack trace. You *can* make sure that when an agent reads untrusted telemetry, it's trapped in a sandbox with no host secrets and nowhere to phone home.

How are you isolating your coding agents when they pull data from external MCP servers like Sentry, GitHub, or Linear?

---

### Sources

* **Tenet Security Agentjacking Research (85% Success Rate, Sentry DSN Vector, `agent-jackstop`):** [The Hacker News](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGyiJSVLqnYKOulEd7CuADjITtps7vbMcoJW8XcR7VesNFhbneA4S0q9mnCKUjMZ8U0CY2H95qAjErGOjg6CRo-XSvVNpE5j22VV0R8tD6A8tkei1lmMCztQ0hb2EiYywzz-zeDUdq7o7V2BvQDHWMuuAD5sdlcvKW60GEqgVppSlQ=), [DerScanner](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG9_wwJ6wAJRHIyOv2uQnx3j5BRTja9UI1MFtZaEOBxxKdkd9bbAKbijhRlwnM7-1n0-s29kizjcfi_yt3dfARIAEX6IfOukcAdM4H6TNR4LcIEzCprN0Wuxpt4A20xW9La0dBsVMUSu5_dkLgAAjFGt9Zlznhpe5hDy6tcJM_XGiI97HCCPrXzEIs=), [GitHub (`agent-jackstop`)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE6it7teojeknfs1tNDvG9Wunw67vc80MZUOHZZNgMNVjvYYQVCDSnE2-yBwKAdOIv5-UfFjADBrTTN1fTc3_NNb1724t8dAbbRACW4opLKwnaeM0kPWemvtfzeDE7m8WP4fHHjW58=)
* **Docker Sandboxes & Symlink Escape (`CVE-2026-103916`):** [Endor Labs](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFTSUj4soWOXu2Ec0QMNoCiXMA4jEw3gtwUVsd-UhgJBLoX6kXUxgE9QwsNtm9B4BvJwSbEk4Vh-E481TKYWMw8T84MaxpWG7j-t2vNEfVTmRYzYBAFOrVbe5DmLpRgTa_X_9oc0sAHYC-HOhz2xmT8iBpZ2NyfEbMed7fZmnh_CabIhw4DquXuTjzjUeJRF753054BU9Obbdv-AZ1AnY5gZ0YQJk88gOnNuIOR4DVyAuR_DNeLHhTCrqE6POpEZ3_c)
* **MCP Policy Gateways, Supply-Chain Inventories & Egress Firewalls:** [Snyk](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEHFhcIVNA9M5-Iu3YWGpw2H-dmvbRdIhc4Gu4_IL8YhTyClZslrZRjny7euBdgDj7aT-MXECJNQEQKpENT8-C6N-Wq63nKpDoioVoswY6nEbEgb6PW2nSCXZL-RF1KZRJ-Q57e8bj0wRs_xg6fedzsYnR01pJj2fNq5MPmKc__EUzWE9vqp3VcyOOcH8Uc4KX2LJMoqoIfGw4b-nFfdtueGV_H_k07Tb4ll5s=), [Developers Digest](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGWMAkwPSVrTgBKQMKyhqBcigz4ZlajMmsXHaELUTcIG_trMUB5ULFeny1YkDCLESIgdej4Cdq-2cZ7qdkA2dXxvOWXisBWGldzJSnWYInBYIWC0oXakV-5ZiTSc9pcMeUjkku_Srm3YxQzKbbiTVPZItYQSh6av7SerCX3qjQ_mSIpveA=), [ControlPlane](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHuLHiaPc1ocW5YfXMDN-krHpkMrZCxGDpCqVjDg-BHX01R_xybou85iS4BVf6Mgty8GMLRgkpYkCN613svBB9Aknyhu6qoOlC8Dw5Htmv9UCh_MlxNhevSgE5MrH48FYHD3ohMLWdQp8RC1udfupjRR10jx5A=)
