# Changelog

## Unreleased

### Added

- `VISION.md` at repo root with project scope, decision framework, and core philosophy.
- `SUPPORT.md` with support channels, response times, and triage guidance.
- `.github/labels.yml` with 23 standardized labels (type, contributor, status, priority, area).
- 3 `good first issue` tagged issues (#9, #10, #11) for new contributors.
- Sponsor and project links section in README with Discussions, Support, Vision, and Governance links.

### Changed

- `SECURITY.md` enhanced with 90-day embargo policy, escalation email, severity-based fix timelines, and supported versions table.
- `ROADMAP.md` version updated from v0.8.1 to v0.9.1.
- `.github/FUNDING.yml` expanded with placeholder tiers for additional platforms.
- `.gitignore` cleaned up: removed malformed entries, fixed typo, added IDE exclusions (`.vscode/`, `.idea/`, `*.swp`).

## 0.9.1 - 2026-03-15

### Fixed

- Minimal `safeai init` now scaffolds `schemas/memory.yaml` so `safeai validate` succeeds out of the box.
- `safeai validate` no longer hard-fails when optional resources (contracts, identities) are absent in minimal mode.
- Add `uvicorn[standard]` to the `[all]` extras so WebSocket support (`/v1/ws/events`) works without a separate install.
- E2E test plan Phase 12.2 now uses `from_config()` with the full scaffold for memory tests (quickstart has no memory).

## 0.9.0

### Added

- Skills system with 8 pre-built skill packages: `safeai`, `safeai-deploy`, `langchain-adapter`, `prompt-injection-shield`, `secrets-detector`, `finance-policies`, `gdpr-policies`, `healthcare-policies`.
- Skills CLI (`safeai skills add|remove|list|search`) and Node.js installer (`npx safeai add <skill>`).
- Skills registry (`skills-registry.json`) and lock file support.
- JSON schema files for `v1alpha1` resources: policy, tool-contract, agent-identity, memory.
- SPDX license headers and REUSE 3.3 compliance (`REUSE.toml`, `LICENSES/`).
- Documentation UI overhaul: dark mode fixes (`color-scheme: dark`), focus-visible states, `prefers-reduced-motion` support, safe-area insets, smooth scrolling, custom scrollbars, Title Case headings, badge image dimensions, font preconnect, MkDocs template overrides.
- Breakout logo in header (overflow-visible pattern).
- Deploy script for SafeAI skill (`skills/safeai-deploy/scripts/deploy_safeai.py`).
- Extended secrets detector skill with plugin-based pattern matching.

### Changed

- Open source readiness improvements across 5 areas.
- Repository housekeeping: removed generated configs, release notes, unused assets, tracked tooling files.
- CI governance gate now tracks `v1alpha1` schema files.

## 0.8.2 - 2026-03-14

### Fixed

- Align release-facing documentation and badges with the current package version.
- Modernize package metadata to use SPDX license syntax and remove deprecated license classifier usage during builds.
- Publish a user-first end-to-end test plan for fresh-machine validation of the SDK, CLI, proxy, integrations, and release install flow.

## 0.8.1 - 2026-03-13

### Fixed

- Use absolute URL for banner image so it renders on PyPI and GitHub.
- Add schema examples to auto-config prompt for correct YAML generation.

### Added

- Default configurations for agents, alerts, contracts, and policies scaffold.
- Clack-style interactive CLI for `safeai init`.

## 0.8.0 - 2026-02-20

### Added

- Alert push evaluation and alert channels (file, webhook, Slack) with `safeai alerts` CLI.
- Observability module with agent timeline, session trace, and `safeai observe agents|sessions` CLI.
- Template marketplace with community index, search, install/uninstall, SHA-256 integrity verification.
- Agent profiles for coding agent policy enforcement (hook adapter).
- Published to PyPI as `safeai-sdk`.
- CI workflows: CodeQL analysis, dependency review, secret scanning, vulnerability scanning, governance gate, docs deployment.
- `.gitleaks.toml` for pre-commit secret scanning configuration.

### Changed

- Package version moved to `0.8.0`.
- Package name changed to `safeai-sdk` for PyPI publishing.

## 0.7.0 - 2026-02-20

### Added

- Intelligence layer with 5 AI advisory agents: auto-config, policy recommender, incident explainer, compliance mapper, integration generator.
- BYOM (Bring Your Own Model) backend abstraction supporting Ollama and OpenAI-compatible providers.
- Metadata sanitizer ensuring AI advisory agents never receive raw protected data.
- `safeai intelligence auto-config|recommend|explain|compliance|integrate` CLI subcommands.
- Proxy intelligence endpoints (`/v1/intelligence/status`, `/v1/intelligence/explain`, `/v1/intelligence/recommend`, `/v1/intelligence/compliance`).
- Dashboard intelligence panel.
- Human approval workflow via staging directory for AI-generated configurations.
- Interactive intelligence setup in `safeai init` with provider selection (Ollama, OpenAI, Anthropic, Gemini, Mistral, Groq, DeepSeek).
- MkDocs Material documentation site with 55 pages.
- 11 interactive Jupyter notebooks for use-case walkthroughs.
- Comprehensive OpenClaw and coding agents tutorial examples.

### Changed

- Package version moved to `0.7.0`.
- Documentation promoted intelligence layer as primary feature across all guides.

## 0.6.0 - 2026-02-20

### Added

- Plugin loading system for custom detectors, adapters, and policy templates from local plugin files (`safeai/plugins/manager.py`, `safeai/config/defaults/plugins/example.py`).
- Additional framework adapters for CrewAI and AutoGen with request/response interception parity (`safeai/middleware/crewai.py`, `safeai/middleware/autogen.py`).
- Structured payload and file-content scanning APIs in SDK and proxy routes (`scan_structured_input`, `scan_file_input`, `/v1/scan/structured`, `/v1/scan/file`).
- Policy template catalog with built-in template packs for `finance`, `healthcare`, and `support`, plus plugin template integration (`safeai/templates/catalog.py`, `safeai/config/defaults/policies/templates/*.yaml`).
- New CLI commands for policy templates (`safeai templates list`, `safeai templates show`).
- Contributor onboarding playbook for ecosystem extension workflows (`docs/18-contributor-onboarding-playbook.md`).

### Changed

- `safeai init` now scaffolds a plugin starter file at `plugins/example.py`.
- Proxy API surface now exposes plugin discovery and policy template discovery endpoints (`/v1/plugins`, `/v1/policies/templates`, `/v1/policies/templates/{template_name}`).
- Package version moved to `0.6.0`.
- Proxy app and health metadata moved to `0.6.0`.

## 0.5.0 - 2026-02-20

### Added

- Phase 5 dashboard backend APIs for overview, incident query, approval queue decisions, compliance reports, tenant policy sets, and alert rule evaluation (`safeai/dashboard/routes.py`, `safeai/dashboard/service.py`).
- Browser dashboard UI at `/dashboard` for security operations visibility and approvals workflow execution.
- RBAC and tenant-isolation controls for dashboard endpoints with scoped users and tenant filtering.
- Multi-tenant policy-set storage scaffold and management defaults (`safeai/config/defaults/tenants/policy-sets.yaml`).
- Alert-rule configuration and alert event log sink with default alert scaffolding (`safeai/config/defaults/alerts/default.yaml`).
- Phase 5 integration coverage for dashboard flows, approvals UI, compliance reports, tenant isolation, and alerting (`tests/test_dashboard_phase5.py`).

### Changed

- `safeai init` now scaffolds dashboard enterprise defaults (`tenants/policy-sets.yaml`, `alerts/default.yaml`).
- `safeai.yaml` schema defaults now include dashboard RBAC/user settings and alert/tenant file locations.
- Proxy runtime now wires dashboard services and routes into sidecar/gateway app startup.
- Package version moved to `0.5.0`.
- Proxy app and health metadata moved to `0.5.0`.

## 0.4.0 - 2026-02-20

### Added

- Full proxy HTTP boundary API surface: input scan, output guard, tool interception, agent-message interception, memory APIs, audit query, and policy reload endpoints (`safeai/proxy/routes.py`).
- Proxy upstream forwarding mode (`/v1/proxy/forward`) with input pre-scan and output guard filtering before returning upstream responses.
- Gateway mode runtime checks requiring source/destination agent context for multi-agent enforcement paths.
- In-process Prometheus-style request counters, decision counters, and latency histograms exposed at `/v1/metrics` (`safeai/proxy/metrics.py`).
- Phase 4 proxy integration and regression benchmark suites (`tests/test_proxy_api.py`, `tests/test_proxy_benchmark.py`).

### Changed

- `safeai serve` now supports explicit proxy mode, config path, and upstream base URL options (`safeai/cli/serve.py`).
- SDK now exposes agent-to-agent action enforcement path for gateway/proxy execution (`safeai/api.py`).
- Package version moved to `0.4.0`.
- Proxy app and health metadata moved to `0.4.0`.

## 0.3.0 - 2026-02-20

### Added

- Approval workflow manager with persistent request state, approval/denial decisions, and validation bindings (`safeai/core/approval.py`).
- Runtime approval gate integration for policy `require_approval` outcomes at the action boundary (`safeai/core/interceptor.py`).
- CLI approval operations: `safeai approvals list|approve|deny` (`safeai/cli/approvals.py`).
- Secret-resolution audit events (without secret payload exposure) and SDK secret backend management APIs (`safeai/api.py`).
- Encrypted memory handle storage with per-agent handle resolution and policy-gated resolve path (`safeai/core/memory.py`, `safeai/api.py`).
- Memory retention purge automation hooks with memory-boundary audit events (`safeai/api.py`).
- Production Claude ADK and Google ADK adapters with request/response interception parity (`safeai/middleware/claude_adk.py`, `safeai/middleware/google_adk.py`).
- Phase 3 security and integration coverage for approvals, handles, secrets, and new adapters (`tests/test_approval_workflow.py`, `tests/test_memory_security.py`, `tests/test_phase3_security_e2e.py`, `tests/test_claude_adk_adapter.py`, `tests/test_google_adk_adapter.py`).
- Optional dependency groups for Vault/AWS secret backends (`pyproject.toml` extras: `vault`, `aws`, `all`).

### Changed

- Package version moved to `0.3.0`.
- Default scaffold now includes approval and memory runtime sections in `safeai.yaml`.
- Proxy app version metadata moved to `0.3.0`.

## 0.2.0 - 2026-02-20

### Added

- Tool contract registry and schema-backed loading/validation.
- Action-boundary request contract checks and response field filtering.
- Agent identity registry with tool binding and clearance-tag enforcement.
- Full action-boundary audit payloads (`event_id`, `context_hash`, session/source/destination IDs, phase metadata).
- Advanced `safeai logs` querying (`data_tag`, `phase`, `session`, event detail view, metadata filters, time range controls).
- Production-ready LangChain adapter (`SafeAILangChainAdapter`, `SafeAICallback`, `SafeAIBlockedError`).
- End-to-end tool-control test coverage and adapter integration tests.
- Agent identity schema (`schemas/v1alpha1/agent-identity.schema.json`) and default `agents/default.yaml` scaffold.

### Changed

- Starter policies now include default allow rules for `action` and `output` after restrictive policies.
- `safeai validate` now reports agent identity document counts.
- `safeai init` now scaffolds agent identity defaults.

## 0.1.0rc1 - 2026-02-20

### Added

- Policy schema validation and hot reload support.
- Hierarchical data-tag policy matching (`personal` matches `personal.pii`, etc.).
- Output fallback templates for `block` and `redact` actions.
- Schema-bound memory controller with type checks, retention, and expiry purge.
- Audit query interface with CLI filters (`boundary`, `action`, `policy`, `agent`, `tool`, `since`, `last`).
- Unit, integration, and performance gate tests.
- Quickstart documentation and SDK end-to-end example.
- Architecture review record and CI quality workflow.

### Changed

- Release candidate version bumped to `0.1.0rc1`.
- Validation command now checks memory schemas in addition to policies.
