---
description: "SafeAI — the runtime security layer for AI agents. Block secrets, redact PII, enforce policies, and control tools across any AI provider."
hide:
  - navigation
  - toc
---

<div class="hero" markdown>

<div class="hero-shell">
<pre class="hero-ascii" aria-hidden="true">███████  █████  ███████ ███████  █████  ██
██      ██   ██ ██      ██      ██   ██ ██
███████ ███████ █████   █████   ███████ ██
     ██ ██   ██ ██      ██      ██   ██ ██
███████ ██   ██ ██      ███████ ██   ██ ██</pre>
</div>

<p class="eyebrow">Runtime Security for AI Agents</p>

# Your AI agents are powerful.<br><span class="text-accent">Make them safe.</span>

<p class="tagline">Block secrets before they leak. Redact PII before it escapes. Enforce policies before damage happens. SafeAI intercepts every prompt, tool call, and model response — across any provider, framework, and deployment.</p>

<div class="hero-command">
<code>$ pip install safeai-sdk && python -c "from safeai import SafeAI; SafeAI.quickstart()"</code>
</div>

</div>

<div class="badges" markdown>

<img src="https://img.shields.io/github/actions/workflow/status/enendufrankc/safeai/quality.yml?label=build&style=flat-square" alt="Build" width="90" height="20" loading="eager">
<img src="https://img.shields.io/badge/release-v0.8.2-blue?style=flat-square" alt="Release" width="100" height="20" loading="eager">
<img src="https://img.shields.io/pypi/v/safeai?style=flat-square&label=pypi" alt="PyPI" width="80" height="20" loading="eager">
<img src="https://img.shields.io/badge/license-Apache--2.0-green?style=flat-square" alt="License" width="120" height="20" loading="eager">
<img src="https://img.shields.io/github/stars/enendufrankc/safeai?style=flat-square" alt="Stars" width="70" height="20" loading="eager">

</div>

---

<div class="section-header" markdown>
<p class="section-kicker">The Problem</p>
<h2>AI Agents Ship to Production Unprotected</h2>
</div>

<div class="problem-block" markdown>

### Every day, AI agents in production are:

- **Leaking secrets** — API keys, tokens, and credentials embedded in prompts flow straight to LLM providers
- **Exposing PII** — customer emails, phone numbers, and SSNs appear in model responses, logs, and downstream systems
- **Calling unauthorized tools** — agents execute shell commands, access databases, and modify files without guardrails
- **Running dangerous operations** — `rm -rf /`, `DROP TABLE`, force pushes — with no human in the loop

Model safety training doesn't prevent any of this. You need enforcement at runtime, at the exact points where data crosses trust boundaries.

</div>

<div class="solution-block" markdown>

### SafeAI: Security enforcement where incidents actually happen

SafeAI is a **runtime security layer** that intercepts every prompt, tool call, agent message, and model response. It enforces deterministic policies — not AI judgment — at three boundaries. Every decision is logged. Every action is auditable. No exceptions.

</div>

---

<div class="section-header" markdown>
<p class="section-kicker">Quick Start</p>
<h2>Two Lines. Full Protection.</h2>
</div>

<div class="quickstart-block" markdown>

```python
from safeai import SafeAI

ai = SafeAI.quickstart()
```

Now wrap any AI call:

```python
# Block secrets before they reach the model
scan = ai.scan_input("Summarize this: API_KEY=sk-ABCDEF1234567890")
# => BLOCKED: secret detected — never leaves your system

# Redact PII from responses before users see them
guard = ai.guard_output("Contact alice@example.com or call 555-123-4567")
print(guard.safe_output)
# => "Contact [REDACTED] or call [REDACTED]"
```

</div>

<div class="cta" markdown>

[Get Started](getting-started/installation.md){ .md-button .md-button--primary }
[View on GitHub](https://github.com/enendufrankc/safeai){ .md-button }
[Auto-Configure with AI](guides/intelligence.md){ .md-button }

</div>

---

<div class="section-header" markdown>
<p class="section-kicker">Why SafeAI</p>
<h2>Built for How AI Agents Actually Fail</h2>
</div>

<div class="scenario-grid" markdown>

<div class="scenario-card" markdown>
<span class="scenario-emoji">🔑</span>

#### A developer pastes credentials into a prompt

SafeAI's input boundary detects the secret and **blocks the request before it ever reaches the LLM**. The incident is logged and an alert fires.
</div>

<div class="scenario-card" markdown>
<span class="scenario-emoji">📧</span>

#### A model response contains customer emails

SafeAI's output guard **redacts all PII** — emails, phone numbers, SSNs, credit cards — before the response reaches your application or your users.
</div>

<div class="scenario-card" markdown>
<span class="scenario-emoji">⚡</span>

#### An agent tries to run `rm -rf /`

SafeAI's action boundary intercepts the tool call and **blocks the dangerous command**. The agent receives a denial, not a destroyed filesystem.
</div>

<div class="scenario-card" markdown>
<span class="scenario-emoji">🤝</span>

#### A high-risk operation needs human sign-off

SafeAI's approval workflow **pauses the action and queues it for review**. The agent waits for a human to approve or deny — with TTL and deduplication.
</div>

</div>

---

<div class="section-header" markdown>
<p class="section-kicker">Platform</p>
<h2>Everything You Need to Secure AI Agents</h2>
</div>

<div class="stats-grid" markdown>

<div class="stat-card" markdown>
<span class="stat-number">3</span>
<span class="stat-label">Runtime Boundaries</span>
</div>

<div class="stat-card" markdown>
<span class="stat-number">80+</span>
<span class="stat-label">Built-in Detectors</span>
</div>

<div class="stat-card" markdown>
<span class="stat-number">5</span>
<span class="stat-label">AI Advisory Agents</span>
</div>

<div class="stat-card" markdown>
<span class="stat-number">8</span>
<span class="stat-label">Compliance Skill Packs</span>
</div>

</div>

<div class="feature-grid" markdown>

<div class="feature-card" markdown>
### :material-brain: Intelligence Layer
5 AI advisory agents that auto-configure policies, recommend rules, explain incidents, map compliance, and generate integration code. Bring your own model.
</div>

<div class="feature-card" markdown>
### :material-shield-lock: Secret Detection
API keys, tokens, and credentials blocked before they reach any LLM. Pattern-based and contextual detection across all boundaries.
</div>

<div class="feature-card" markdown>
### :material-account-lock: PII Protection
Emails, phone numbers, SSNs, and credit cards redacted or blocked automatically. Nested JSON and file payloads included.
</div>

<div class="feature-card" markdown>
### :material-file-document-check: Policy Engine
Priority-based YAML rules with tag hierarchies, boundary-specific matching, hot reload, and schema validation.
</div>

<div class="feature-card" markdown>
### :material-handshake: Tool Contracts
Declare what each tool accepts and emits. Undeclared tools are denied. Per-field stripping and response filtering built in.
</div>

<div class="feature-card" markdown>
### :material-badge-account: Agent Identity
Bind agents to tools and clearance levels. Cross-agent messaging is policy-gated. Zero-trust by default.
</div>

<div class="feature-card" markdown>
### :material-check-decagram: Approval Workflows
Human-in-the-loop gates for high-risk operations. Persistent queue with TTL, deduplication, and approve/deny flow.
</div>

<div class="feature-card" markdown>
### :material-lock: Encrypted Memory
Schema-enforced agent memory with field-level encryption and automatic expiry. Agents never access raw protected data.
</div>

<div class="feature-card" markdown>
### :material-key-chain: Capability Tokens
Scoped, time-limited tokens for secret access. Session-bound. Env, Vault, and AWS backends supported.
</div>

<div class="feature-card" markdown>
### :material-clipboard-text-clock: Audit Trail
Every decision logged with context hash. Filter by agent, action, boundary, tool, session, and time range.
</div>

<div class="feature-card" markdown>
### :material-alert-octagon: Dangerous Commands
Blocks `rm -rf /`, `DROP TABLE`, fork bombs, pipe-to-shell, and force pushes before they execute.
</div>

<div class="feature-card" markdown>
### :material-text-search: Content Moderation
80+ local detectors for toxicity, prompt injection, jailbreaks, and topic restrictions. No external API calls.
</div>

<div class="feature-card" markdown>
### :material-currency-usd: Cost Governance
Track token usage, enforce budgets with hard blocks and alerts, extract costs from OpenAI, Anthropic, and Google responses.
</div>

<div class="feature-card" markdown>
### :material-swap-horizontal: Multi-Provider Routing
4 routing strategies (priority, cost, latency, round-robin) with circuit-breaker failover across providers.
</div>

<div class="feature-card" markdown>
### :material-puzzle: Skills System
Install GDPR, HIPAA, PCI-DSS, prompt injection shields, and more from the registry. One command, full compliance.
</div>

<div class="feature-card" markdown>
### :material-bell-ring: Alerting & Observability
File, webhook, Slack, email, PagerDuty, and Opsgenie channels. Prometheus metrics. Real-time WebSocket streaming.
</div>

</div>

---

<div class="section-header" markdown>
<p class="section-kicker">Architecture</p>
<h2>How SafeAI Works</h2>
</div>

```text
  Users / Apps / Agents
            │
            ▼
  ┌──────────────────────┐
  │   Input Boundary     │  scan_input · scan_structured_input · scan_file_input
  │   Detect + classify  │  secrets, PII, policy tags, nested payloads, files
  └──────────┬───────────┘
             │
             ▼
  ┌──────────────────────┐
  │   Core Policy Plane  │  deterministic rules, hot reload, boundary-specific matching
  └───────┬───────┬──────┘
          │       │
          │       └──────────────┐
          ▼                      ▼
  ┌──────────────────────┐  ┌──────────────────────┐
  │  Action Boundary     │  │  Output Boundary     │
  │  intercept tool/API  │  │  guard_output        │
  │  contracts, identity │  │  redact / block /    │
  │  approvals, secrets  │  │  fallback response   │
  └──────────┬───────────┘  └──────────┬───────────┘
             │                         │
             ▼                         ▼
   Tools / APIs / Agents        Users / Apps / Agents

  Deployment: SDK · CLI · HTTP proxy · MCP server · dashboard
```

### Design Guarantees

- **Deterministic enforcement.** AI does not make security decisions — deterministic policy rules do.
- **Policy-as-data.** Versioned YAML, not hidden logic in application code.
- **Framework-agnostic.** Thin adapters around a single enforcement core.
- **Full auditability.** Every boundary crossing is logged and queryable.
- **Human approval.** High-risk operations require human sign-off without exposing protected data to AI.

[Full architecture documentation :material-arrow-right:](project/architecture.md){ .architecture-link }

---

<div class="section-header" markdown>
<p class="section-kicker">In Action</p>
<h2>See It Work</h2>
</div>

!!! example "Securing OpenClaw with SafeAI"
    A complete walkthrough running SafeAI as a sidecar alongside [OpenClaw](https://openclaw.ai/) — an open-source personal AI assistant with shell access, file system permissions, and cross-platform messaging.

    Covers: secret detection, PII protection, tool contracts, dangerous command blocking, structured payload scanning, audit logging, and proxy deployment — **all without modifying OpenClaw's source code.**

    **[Read the full use case :material-arrow-right:](examples/openclaw.md)**

!!! example "SDK Quick Start Examples"
    Progressive examples: input scanning, output guarding, structured payloads, file scanning, memory operations, API tiers, typed results, and content moderation.

    **[Try the SDK examples :material-arrow-right:](examples/sdk-quickstart.md)**

!!! example "Proxy & API Deployment"
    Deploy SafeAI as an HTTP proxy — health checks, scanning endpoints, approval workflows, dashboard, WebSocket streaming, and OpenAPI documentation.

    **[Deploy the proxy :material-arrow-right:](examples/proxy-deployment.md)**

---

## Works With Everything

<div class="compat-table" markdown>

| AI Providers | Agent Frameworks | Coding Agents | Deployment |
|:---|:---|:---|:---|
| OpenAI | LangChain | Claude Code | Python SDK |
| Google Gemini | CrewAI | Cursor | REST API (sidecar) |
| Anthropic Claude | AutoGen | Copilot | Gateway proxy |
| Ollama | Google ADK | Any MCP client | MCP server |
| Any HTTP API | Claude ADK | | CLI hooks |

</div>

---

## Install SafeAI

=== "pip"

    ```bash
    pip install safeai-sdk
    ```

=== "uv (fast)"

    ```bash
    uv pip install safeai-sdk
    ```

With extras:

=== "pip"

    ```bash
    pip install "safeai-sdk[vault]"    # HashiCorp Vault backend
    pip install "safeai-sdk[aws]"      # AWS Secrets Manager backend
    pip install "safeai-sdk[mcp]"      # MCP server for coding agents
    pip install "safeai-sdk[all]"      # Everything
    ```

=== "uv (fast)"

    ```bash
    uv pip install "safeai-sdk[vault]"    # HashiCorp Vault backend
    uv pip install "safeai-sdk[aws]"      # AWS Secrets Manager backend
    uv pip install "safeai-sdk[mcp]"      # MCP server for coding agents
    uv pip install "safeai-sdk[all]"      # Everything
    ```

<div class="cta" markdown>

[Get Started :material-arrow-right:](getting-started/installation.md){ .md-button .md-button--primary }
[Read the Guides](guides/secret-detection.md){ .md-button }

</div>
