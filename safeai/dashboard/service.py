# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 SafeAI Contributors
"""Phase 5 dashboard and enterprise service layer."""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

import yaml  # type: ignore[import-untyped]
from fastapi import HTTPException

from safeai.api import SafeAI
from safeai.config.models import DashboardConfig, DashboardUserConfig
from safeai.core.approval import ApprovalRequest
from safeai.core.cost import CostTracker

_ROLE_PERMISSIONS: dict[str, set[str]] = {
    "viewer": {
        "dashboard:view",
        "audit:read",
        "incident:read",
        "approval:read",
        "compliance:report",
        "tenant:read",
        "alert:read",
    },
    "approver": {
        "dashboard:view",
        "audit:read",
        "incident:read",
        "approval:read",
        "approval:decide",
        "compliance:report",
        "tenant:read",
        "alert:read",
    },
    "auditor": {
        "dashboard:view",
        "audit:read",
        "incident:read",
        "approval:read",
        "compliance:report",
        "tenant:read",
        "alert:read",
    },
    "admin": {"*"},
}


@dataclass(frozen=True)
class DashboardPrincipal:
    user_id: str
    role: str
    tenant_scope: tuple[str, ...]


@dataclass(frozen=True)
class TenantPolicySet:
    tenant_id: str
    name: str
    policy_files: tuple[str, ...]
    agents: tuple[str, ...]


@dataclass(frozen=True)
class AlertRule:
    rule_id: str
    name: str
    threshold: int
    window: str
    filters: dict[str, Any]
    channels: tuple[str, ...]


class TenantPolicySetManager:
    """File-backed tenant policy set registry."""

    def __init__(self, *, file_path: Path | None, default_tenant_id: str = "default") -> None:
        self.file_path = file_path
        self.default_tenant_id = _token(default_tenant_id) or "default"
        self._sets: dict[str, TenantPolicySet] = {}
        self._load()
        if not self._sets:
            self.upsert(
                TenantPolicySet(
                    tenant_id=self.default_tenant_id,
                    name="Default Tenant",
                    policy_files=("policies/default.yaml",),
                    agents=("default-agent",),
                )
            )

    def list_sets(self) -> list[TenantPolicySet]:
        return sorted(self._sets.values(), key=lambda item: item.tenant_id)

    def get(self, tenant_id: str) -> TenantPolicySet | None:
        token = _token(tenant_id)
        if not token:
            return None
        return self._sets.get(token)

    def upsert(self, policy_set: TenantPolicySet) -> None:
        self._sets[policy_set.tenant_id] = policy_set
        self._persist()

    def resolve_agent_tenant(self, agent_id: str | None) -> str:
        token = _token(agent_id)
        if not token:
            return self.default_tenant_id
        for row in self._sets.values():
            if token in row.agents:
                return row.tenant_id
        return self.default_tenant_id

    def _load(self) -> None:
        if self.file_path is None:
            return
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            return
        raw = yaml.safe_load(self.file_path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            return
        rows = raw.get("tenants", [])
        if not isinstance(rows, list):
            return
        loaded: dict[str, TenantPolicySet] = {}
        for item in rows:
            if not isinstance(item, dict):
                continue
            tenant_id = _token(item.get("tenant_id"))
            if not tenant_id:
                continue
            name = _token(item.get("name")) or tenant_id
            policy_files = _normalize_tokens(item.get("policy_files", []))
            agents = _normalize_tokens(item.get("agents", []))
            loaded[tenant_id] = TenantPolicySet(
                tenant_id=tenant_id,
                name=name,
                policy_files=policy_files,
                agents=agents,
            )
        self._sets = loaded

    def _persist(self) -> None:
        if self.file_path is None:
            return
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": "v1alpha1",
            "tenants": [
                {
                    "tenant_id": row.tenant_id,
                    "name": row.name,
                    "policy_files": list(row.policy_files),
                    "agents": list(row.agents),
                }
                for row in self.list_sets()
            ],
        }
        self.file_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


class AlertRuleManager:
    """File-backed alert rules and alert event sink."""

    def __init__(
        self,
        *,
        rules_file: Path | None,
        alert_log_file: Path | None,
        cooldown_seconds: int = 60,
    ) -> None:
        self.rules_file = rules_file
        self.alert_log_file = alert_log_file
        self.cooldown_seconds = max(cooldown_seconds, 0)
        self._rules: dict[str, AlertRule] = {}
        self._sliding_windows: dict[str, deque[datetime]] = {}
        self._last_alert_time: dict[str, datetime] = {}
        self._alert_channels: list[Any] = []
        self._load()

    def list_rules(self) -> list[AlertRule]:
        return sorted(self._rules.values(), key=lambda row: row.rule_id)

    def upsert(self, rule: AlertRule) -> None:
        self._rules[rule.rule_id] = rule
        self._persist_rules()

    def recent_alerts(self, *, limit: int = 20) -> list[dict[str, Any]]:
        if self.alert_log_file is None or not self.alert_log_file.exists():
            return []
        rows: list[dict[str, Any]] = []
        for line in self.alert_log_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except Exception:
                continue
            if isinstance(payload, dict):
                rows.append(payload)
        rows.sort(key=lambda item: str(item.get("timestamp", "")), reverse=True)
        if limit <= 0:
            return rows
        return rows[:limit]

    def set_alert_channels(self, channels: list[Any]) -> None:
        """Set external alert channels for multi-channel dispatch."""
        self._alert_channels = list(channels)

    def evaluate_single_event(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        """Push-based alert evaluation for a single incoming event."""
        now = datetime.now(timezone.utc)
        triggered: list[dict[str, Any]] = []
        for rule in self.list_rules():
            if not _matches_rule(event, rule):
                continue
            window_duration = _parse_duration(rule.window)
            window = self._sliding_windows.setdefault(rule.rule_id, deque())
            window.append(now)
            cutoff = now - window_duration
            while window and window[0] < cutoff:
                window.popleft()
            if len(window) < rule.threshold:
                continue
            last_fired = self._last_alert_time.get(rule.rule_id)
            if last_fired and self.cooldown_seconds > 0:
                if (now - last_fired).total_seconds() < self.cooldown_seconds:
                    continue
            self._last_alert_time[rule.rule_id] = now
            alert = {
                "alert_id": f"alr_{now.strftime('%Y%m%d%H%M%S')}_{rule.rule_id}",
                "rule_id": rule.rule_id,
                "rule_name": rule.name,
                "threshold": rule.threshold,
                "window": rule.window,
                "count": len(window),
                "channels": list(rule.channels),
                "sample_event_ids": [str(event.get("event_id", ""))],
                "timestamp": now.isoformat(),
            }
            self._dispatch_to_channels(alert)
            self._notify(alert)
            triggered.append(alert)
        return triggered

    def _dispatch_to_channels(self, alert: dict[str, Any]) -> None:
        """Dispatch an alert to registered external channels."""
        if not self._alert_channels:
            return
        try:
            from safeai.alerting.channels import dispatch_alert

            dispatch_alert(alert, self._alert_channels)
        except Exception:
            pass

    def evaluate(self, *, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc)
        triggered: list[dict[str, Any]] = []
        for rule in self.list_rules():
            cutoff = now - _parse_duration(rule.window)
            matched = [event for event in events if _event_within(event, cutoff) and _matches_rule(event, rule)]
            if len(matched) < rule.threshold:
                continue
            tenant_ids = list(_normalize_tokens(_tenant_from_event_metadata(item) for item in matched))
            alert = {
                "alert_id": f"alr_{now.strftime('%Y%m%d%H%M%S')}_{rule.rule_id}",
                "rule_id": rule.rule_id,
                "rule_name": rule.name,
                "threshold": rule.threshold,
                "window": rule.window,
                "count": len(matched),
                "channels": list(rule.channels),
                "tenant_ids": [tenant for tenant in tenant_ids if tenant],
                "sample_event_ids": [str(item.get("event_id", "")) for item in matched[:20]],
                "timestamp": now.isoformat(),
            }
            self._notify(alert)
            triggered.append(alert)
        return triggered

    def _load(self) -> None:
        if self.rules_file is None:
            return
        self.rules_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.rules_file.exists():
            return
        raw = yaml.safe_load(self.rules_file.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            return
        rows = raw.get("alert_rules", [])
        if not isinstance(rows, list):
            return
        loaded: dict[str, AlertRule] = {}
        for item in rows:
            if not isinstance(item, dict):
                continue
            parsed = _parse_alert_rule(item)
            if parsed is None:
                continue
            loaded[parsed.rule_id] = parsed
        self._rules = loaded

    def _persist_rules(self) -> None:
        if self.rules_file is None:
            return
        self.rules_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": "v1alpha1",
            "alert_rules": [
                {
                    "rule_id": rule.rule_id,
                    "name": rule.name,
                    "threshold": rule.threshold,
                    "window": rule.window,
                    "filters": dict(rule.filters),
                    "channels": list(rule.channels),
                }
                for rule in self.list_rules()
            ],
        }
        self.rules_file.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")

    def _notify(self, alert: dict[str, Any]) -> None:
        channels = {str(item).strip().lower() for item in alert.get("channels", []) if str(item).strip()}
        if "file" not in channels or self.alert_log_file is None:
            return
        self.alert_log_file.parent.mkdir(parents=True, exist_ok=True)
        with self.alert_log_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(alert, separators=(",", ":"), ensure_ascii=True) + "\n")


class DashboardService:
    """Security operations dashboard and enterprise controls."""

    def __init__(self, *, sdk: SafeAI, config_path: str | Path, config: DashboardConfig) -> None:
        self.sdk = sdk
        self.config = config
        path = Path(config_path).expanduser().resolve()
        users: dict[str, DashboardUserConfig] = {}
        for row in config.users:
            token = _token(row.user_id)
            if token:
                users[token] = row
        self._users = users
        self._tenant_sets = TenantPolicySetManager(
            file_path=_resolve_optional_path(path, config.tenant_policy_file),
            default_tenant_id="default",
        )
        self._alerts = AlertRuleManager(
            rules_file=_resolve_optional_path(path, config.alert_rules_file),
            alert_log_file=_resolve_optional_path(path, config.alert_log_file),
        )
        self._cost_tracker: CostTracker | None = None

    def authorize_request(self, headers: Mapping[str, str], *, permission: str) -> DashboardPrincipal:
        if not self.config.enabled:
            raise HTTPException(status_code=404, detail="dashboard is disabled")
        principal = self._authenticate(headers)
        self._authorize(principal, permission=permission)
        return principal

    def render_dashboard_page(self) -> str:
        return _DASHBOARD_HTML

    def overview(self, principal: DashboardPrincipal, *, last: str = "24h") -> dict[str, Any]:
        events = self.query_events(principal, filters={"last": last, "limit": 5000, "newest_first": True})
        approvals = self.list_approvals(principal, status="pending", limit=200, newest_first=True)
        incidents = self.list_incidents(principal, last=last, limit=20)
        recent_alerts = self._alerts.recent_alerts(limit=20)
        visible_tenants = self.list_tenant_policy_sets(principal)
        return {
            "window": last,
            "events_total": len(events),
            "action_counts": _count_by(events, key="action"),
            "boundary_counts": _count_by(events, key="boundary"),
            "pending_approvals": len(approvals),
            "recent_incidents": incidents[:8],
            "recent_alerts": recent_alerts[:8],
            "tenants": visible_tenants,
        }

    def query_events(self, principal: DashboardPrincipal, *, filters: dict[str, Any]) -> list[dict[str, Any]]:
        rows = self.sdk.query_audit(**filters)
        return self._filter_events_by_tenant(rows, principal)

    def list_incidents(self, principal: DashboardPrincipal, *, last: str = "24h", limit: int = 100) -> list[dict[str, Any]]:
        rows = self.query_events(principal, filters={"last": last, "limit": max(limit * 5, 200), "newest_first": True})
        incident_rows = [row for row in rows if str(row.get("action")) in {"block", "redact", "require_approval"}]
        return incident_rows[: max(limit, 1)]

    def list_approvals(
        self,
        principal: DashboardPrincipal,
        *,
        status: str | None = None,
        limit: int = 100,
        newest_first: bool = True,
    ) -> list[dict[str, Any]]:
        rows = self.sdk.list_approval_requests(
            status=status,
            newest_first=newest_first,
            limit=max(limit * 5, 500),
        )
        visible = [row for row in rows if self._is_tenant_allowed(self._approval_tenant(row), principal)]
        visible.sort(key=lambda item: item.requested_at, reverse=newest_first)
        if limit > 0:
            visible = visible[:limit]
        return [self._approval_to_dict(item) for item in visible]

    def decide_approval(
        self,
        principal: DashboardPrincipal,
        *,
        request_id: str,
        decision: str,
        note: str | None = None,
    ) -> dict[str, Any]:
        row = self.sdk.approvals.get(request_id)
        if row is None:
            raise HTTPException(status_code=404, detail="approval request not found")
        if not self._is_tenant_allowed(self._approval_tenant(row), principal):
            raise HTTPException(status_code=404, detail="approval request not found")
        token = str(decision).strip().lower()
        if token == "approve":
            ok = self.sdk.approve_request(request_id, approver_id=principal.user_id, note=note)
        elif token == "deny":
            ok = self.sdk.deny_request(request_id, approver_id=principal.user_id, note=note)
        else:
            raise HTTPException(status_code=400, detail="decision must be 'approve' or 'deny'")
        if not ok:
            raise HTTPException(status_code=409, detail="approval request can no longer be decided")
        updated = self.sdk.approvals.get(request_id)
        if updated is None:
            raise HTTPException(status_code=500, detail="approval request disappeared after decision")
        return self._approval_to_dict(updated)

    def compliance_report(
        self,
        principal: DashboardPrincipal,
        *,
        since: str | None = None,
        until: str | None = None,
        last: str | None = "24h",
        limit: int = 20000,
    ) -> dict[str, Any]:
        events = self.query_events(
            principal,
            filters={"since": since, "until": until, "last": last, "limit": max(limit, 1), "newest_first": False},
        )
        approvals = self.sdk.list_approval_requests(limit=100000, newest_first=False)
        visible_approvals = [row for row in approvals if self._is_tenant_allowed(self._approval_tenant(row), principal)]
        if since or until or last:
            start_at, end_at = _window_bounds(since=since, until=until, last=last)
            visible_approvals = [
                row
                for row in visible_approvals
                if _approval_within_window(row, start_at=start_at, end_at=end_at)
            ]
        action_counts = _count_by(events, key="action")
        boundary_counts = _count_by(events, key="boundary")
        policy_counts = _count_by(events, key="policy_name")
        agent_counts = _count_by(events, key="agent_id")
        approval_counts = _count_by_approval_status(visible_approvals)
        memory_retention_events = [
            row
            for row in events
            if str(row.get("boundary")) == "memory" and str(_metadata(row).get("phase")) == "retention_purge"
        ]
        violation_count = sum(action_counts.get(key, 0) for key in ("block", "redact", "require_approval"))
        approval_latencies = [
            (row.decided_at - row.requested_at).total_seconds()
            for row in visible_approvals
            if row.decided_at is not None
        ]
        avg_latency = sum(approval_latencies) / len(approval_latencies) if approval_latencies else 0.0
        anomaly_flags: list[str] = []
        total_events = len(events)
        blocked = action_counts.get("block", 0)
        if total_events and blocked / total_events >= 0.1:
            anomaly_flags.append("blocked-rate>=10%")
        if approval_counts.get("pending", 0) >= 10:
            anomaly_flags.append("pending-approvals>=10")
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "window": {"since": since, "until": until, "last": last},
            "summary": {
                "total_events": total_events,
                "boundary_counts": boundary_counts,
                "action_counts": action_counts,
                "policy_violation_count": violation_count,
                "top_policies": sorted(policy_counts.items(), key=lambda item: item[1], reverse=True)[:10],
                "data_access_by_agent": sorted(agent_counts.items(), key=lambda item: item[1], reverse=True)[:10],
                "approval_stats": {
                    "counts": approval_counts,
                    "average_latency_seconds": round(avg_latency, 3),
                },
                "memory_retention_events": len(memory_retention_events),
                "anomaly_flags": anomaly_flags,
            },
            "evidence": {
                "sample_event_ids": [str(row.get("event_id", "")) for row in events[:20]],
                "sample_approval_ids": [row.request_id for row in visible_approvals[:20]],
            },
        }

    def list_tenant_policy_sets(self, principal: DashboardPrincipal) -> list[dict[str, Any]]:
        rows = self._tenant_sets.list_sets()
        if "*" not in principal.tenant_scope:
            rows = [row for row in rows if row.tenant_id in principal.tenant_scope]
        return [self._tenant_policy_to_dict(row) for row in rows]

    def get_tenant_policy_set(self, principal: DashboardPrincipal, tenant_id: str) -> dict[str, Any]:
        token = _token(tenant_id)
        if not token:
            raise HTTPException(status_code=400, detail="tenant_id is required")
        if "*" not in principal.tenant_scope and token not in principal.tenant_scope:
            raise HTTPException(status_code=403, detail="tenant not in scope")
        row = self._tenant_sets.get(token)
        if row is None:
            raise HTTPException(status_code=404, detail="tenant policy set not found")
        return self._tenant_policy_to_dict(row)

    def update_tenant_policy_set(
        self,
        principal: DashboardPrincipal,
        *,
        tenant_id: str,
        name: str | None = None,
        policy_files: list[str] | None = None,
        agents: list[str] | None = None,
    ) -> dict[str, Any]:
        token = _token(tenant_id)
        if not token:
            raise HTTPException(status_code=400, detail="tenant_id is required")
        if "*" not in principal.tenant_scope and token not in principal.tenant_scope:
            raise HTTPException(status_code=403, detail="tenant not in scope")
        current = self._tenant_sets.get(token)
        resolved_name = _token(name) or (current.name if current else token)
        resolved_files = _normalize_tokens(policy_files or (current.policy_files if current else []))
        resolved_agents = _normalize_tokens(agents or (current.agents if current else []))
        updated = TenantPolicySet(
            tenant_id=token,
            name=resolved_name,
            policy_files=resolved_files,
            agents=resolved_agents,
        )
        self._tenant_sets.upsert(updated)
        return self._tenant_policy_to_dict(updated)

    def agent_timeline(
        self,
        principal: DashboardPrincipal,
        *,
        agent_id: str | None = None,
        last: str = "24h",
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Query views over existing audit log grouped by agent."""
        filters: dict[str, Any] = {"last": last, "limit": max(limit * 5, 500), "newest_first": True}
        if agent_id:
            filters["agent_id"] = agent_id
        events = self.query_events(principal, filters=filters)
        agents: dict[str, dict[str, Any]] = {}
        for event in events:
            aid = str(event.get("agent_id", "unknown"))
            if aid not in agents:
                agents[aid] = {"agent_id": aid, "event_count": 0, "events": [], "last_seen": None}
            agents[aid]["event_count"] += 1
            if agents[aid]["last_seen"] is None:
                agents[aid]["last_seen"] = event.get("timestamp")
            if len(agents[aid]["events"]) < limit:
                agents[aid]["events"].append(event)
        return sorted(agents.values(), key=lambda x: x.get("last_seen") or "", reverse=True)

    def session_trace(
        self,
        principal: DashboardPrincipal,
        *,
        session_id: str,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Return chronological event trace for a given session."""
        events = self.query_events(
            principal, filters={"session_id": session_id, "limit": max(limit, 1), "newest_first": False}
        )
        return events[:limit]

    def list_alert_rules(self) -> list[dict[str, Any]]:
        return [self._alert_rule_to_dict(row) for row in self._alerts.list_rules()]

    def upsert_alert_rule(
        self,
        *,
        rule_id: str,
        name: str,
        threshold: int,
        window: str,
        filters: dict[str, Any] | None = None,
        channels: list[str] | None = None,
    ) -> dict[str, Any]:
        parsed = _parse_alert_rule(
            {
                "rule_id": rule_id,
                "name": name,
                "threshold": threshold,
                "window": window,
                "filters": filters or {},
                "channels": channels or ["file"],
            }
        )
        if parsed is None:
            raise HTTPException(status_code=400, detail="invalid alert rule payload")
        self._alerts.upsert(parsed)
        return self._alert_rule_to_dict(parsed)

    def set_cost_tracker(self, tracker: CostTracker) -> None:
        """Attach an external CostTracker for the cost dashboard."""
        self._cost_tracker = tracker

    def cost_summary(self, principal: DashboardPrincipal) -> dict[str, Any]:
        """Return aggregated cost data with budget status."""
        tracker = self._cost_tracker
        if tracker is None:
            return {
                "total_cost": 0.0,
                "total_input_tokens": 0,
                "total_output_tokens": 0,
                "record_count": 0,
                "by_model": {},
                "by_provider": {},
                "by_agent": {},
                "budgets": [],
            }
        summary = tracker.summary()
        budgets = tracker.check_budget()
        return {
            "total_cost": summary.total_cost,
            "total_input_tokens": summary.total_input_tokens,
            "total_output_tokens": summary.total_output_tokens,
            "record_count": summary.record_count,
            "by_model": summary.by_model,
            "by_provider": summary.by_provider,
            "by_agent": summary.by_agent,
            "budgets": [
                {
                    "scope": b.scope,
                    "scope_id": b.scope_id,
                    "spent": b.spent,
                    "limit": b.limit,
                    "utilization_pct": b.utilization_pct,
                    "action": b.action,
                    "exceeded": b.exceeded,
                }
                for b in budgets
            ],
        }

    def evaluate_alerts(self, principal: DashboardPrincipal, *, last: str = "15m") -> dict[str, Any]:
        rows = self.query_events(principal, filters={"last": last, "limit": 20000, "newest_first": True})
        triggered = self._alerts.evaluate(events=rows)
        if "*" not in principal.tenant_scope:
            allowed = set(principal.tenant_scope)
            triggered = [
                row
                for row in triggered
                if not row.get("tenant_ids") or bool(allowed.intersection(set(row.get("tenant_ids", []))))
            ]
        return {"window": last, "triggered_count": len(triggered), "alerts": triggered}

    def _authenticate(self, headers: Mapping[str, str]) -> DashboardPrincipal:
        if not self.config.rbac_enabled:
            return DashboardPrincipal(user_id="rbac-disabled", role="admin", tenant_scope=("*",))
        user_id = _header_value(headers, self.config.user_header)
        if not user_id:
            raise HTTPException(status_code=401, detail=f"missing '{self.config.user_header}' header")
        user = self._users.get(user_id)
        if user is None:
            raise HTTPException(status_code=403, detail="dashboard user is not registered")
        tenant_scope = tuple(user.tenants or [self._tenant_sets.default_tenant_id])
        selected_tenant = _header_value(headers, self.config.tenant_header)
        if selected_tenant:
            if "*" not in tenant_scope and selected_tenant not in tenant_scope:
                raise HTTPException(status_code=403, detail="requested tenant is outside user scope")
            tenant_scope = (selected_tenant,)
        return DashboardPrincipal(
            user_id=_token(user.user_id) or "unknown",
            role=_token(user.role) or "viewer",
            tenant_scope=tuple(tenant_scope),
        )

    def _authorize(self, principal: DashboardPrincipal, *, permission: str) -> None:
        allowed = _ROLE_PERMISSIONS.get(principal.role, set())
        if "*" in allowed or permission in allowed:
            return
        raise HTTPException(status_code=403, detail=f"role '{principal.role}' lacks '{permission}' permission")

    def _filter_events_by_tenant(
        self, rows: list[dict[str, Any]], principal: DashboardPrincipal
    ) -> list[dict[str, Any]]:
        if "*" in principal.tenant_scope:
            return rows
        allowed = set(principal.tenant_scope)
        return [row for row in rows if self._event_tenant(row) in allowed]

    def _event_tenant(self, event: dict[str, Any]) -> str:
        metadata = _metadata(event)
        direct = _token(metadata.get("tenant_id"))
        if direct:
            return direct
        for key in ("agent_id", "source_agent_id", "destination_agent_id"):
            agent = _token(event.get(key))
            if agent:
                return self._tenant_sets.resolve_agent_tenant(agent)
        return self._tenant_sets.default_tenant_id

    def _approval_tenant(self, row: ApprovalRequest) -> str:
        metadata = row.metadata if isinstance(row.metadata, dict) else {}
        direct = _token(metadata.get("tenant_id"))
        if direct:
            return direct
        return self._tenant_sets.resolve_agent_tenant(row.agent_id)

    @staticmethod
    def _is_tenant_allowed(tenant_id: str, principal: DashboardPrincipal) -> bool:
        return "*" in principal.tenant_scope or tenant_id in principal.tenant_scope

    @staticmethod
    def _approval_to_dict(row: ApprovalRequest) -> dict[str, Any]:
        return {
            "request_id": row.request_id,
            "status": row.status,
            "reason": row.reason,
            "policy_name": row.policy_name,
            "agent_id": row.agent_id,
            "tool_name": row.tool_name,
            "session_id": row.session_id,
            "action_type": row.action_type,
            "data_tags": list(row.data_tags),
            "requested_at": row.requested_at.isoformat(),
            "expires_at": row.expires_at.isoformat(),
            "decided_at": row.decided_at.isoformat() if row.decided_at else None,
            "approver_id": row.approver_id,
            "decision_note": row.decision_note,
            "metadata": dict(row.metadata or {}),
        }

    @staticmethod
    def _tenant_policy_to_dict(row: TenantPolicySet) -> dict[str, Any]:
        return {
            "tenant_id": row.tenant_id,
            "name": row.name,
            "policy_files": list(row.policy_files),
            "agents": list(row.agents),
        }

    @staticmethod
    def _alert_rule_to_dict(row: AlertRule) -> dict[str, Any]:
        return {
            "rule_id": row.rule_id,
            "name": row.name,
            "threshold": row.threshold,
            "window": row.window,
            "filters": dict(row.filters),
            "channels": list(row.channels),
        }


def _count_by(rows: list[dict[str, Any]], *, key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        token = _token(row.get(key)) or "unknown"
        counts[token] = counts.get(token, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _count_by_approval_status(rows: list[ApprovalRequest]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        token = _token(row.status) or "unknown"
        counts[token] = counts.get(token, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _metadata(event: dict[str, Any]) -> dict[str, Any]:
    metadata = event.get("metadata", {})
    return metadata if isinstance(metadata, dict) else {}


def _header_value(headers: Mapping[str, str], key: str) -> str | None:
    target = _token(key)
    if not target:
        return None
    for raw_key, raw_value in headers.items():
        if _token(raw_key) == target:
            value = _token(raw_value)
            return value
    return None


def _token(value: Any) -> str | None:
    if value is None:
        return None
    token = str(value).strip().lower()
    return token or None


def _normalize_tokens(values: Any) -> tuple[str, ...]:
    rows: set[str] = set()
    iterable: Iterable[Any]
    if isinstance(values, (list, tuple, set, frozenset)):
        iterable = values
    elif isinstance(values, (str, bytes)):
        iterable = [values]
    elif isinstance(values, Iterable):
        iterable = values
    else:
        iterable = [values]
    for item in iterable:
        token = _token(item)
        if token:
            rows.add(token)
    return tuple(sorted(rows))


def _parse_duration(value: str) -> timedelta:
    token = str(value).strip().lower()
    if len(token) < 2 or token[-1] not in {"s", "m", "h", "d"}:
        raise ValueError(f"Invalid duration '{value}'. Use 30s, 15m, 2h, 7d.")
    amount = int(token[:-1])
    if token[-1] == "s":
        return timedelta(seconds=amount)
    if token[-1] == "m":
        return timedelta(minutes=amount)
    if token[-1] == "h":
        return timedelta(hours=amount)
    return timedelta(days=amount)


def _window_bounds(*, since: str | None, until: str | None, last: str | None) -> tuple[datetime | None, datetime | None]:
    end_at = _parse_timestamp(until) if until else None
    start_at = _parse_timestamp(since) if since else None
    if last:
        end = datetime.now(timezone.utc)
        return end - _parse_duration(last), end
    return start_at, end_at


def _approval_within_window(
    row: ApprovalRequest, *, start_at: datetime | None, end_at: datetime | None
) -> bool:
    when = row.requested_at
    if start_at and when < start_at:
        return False
    if end_at and when > end_at:
        return False
    return True


def _parse_timestamp(value: str | None) -> datetime | None:
    token = _token(value)
    if not token:
        return None
    parsed = datetime.fromisoformat(token.replace("z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _event_within(event: dict[str, Any], cutoff: datetime) -> bool:
    token = _token(event.get("timestamp"))
    if not token:
        return False
    try:
        parsed = datetime.fromisoformat(token.replace("z", "+00:00"))
    except ValueError:
        return False
    when = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return when >= cutoff


def _matches_rule(event: dict[str, Any], rule: AlertRule) -> bool:
    filters = rule.filters or {}
    boundaries = {_token(item) for item in filters.get("boundaries", []) if _token(item)}
    actions = {_token(item) for item in filters.get("actions", []) if _token(item)}
    policies = {_token(item) for item in filters.get("policies", []) if _token(item)}
    agents = {_token(item) for item in filters.get("agents", []) if _token(item)}
    tags = {_token(item) for item in filters.get("tags", []) if _token(item)}
    if boundaries and _token(event.get("boundary")) not in boundaries:
        return False
    if actions and _token(event.get("action")) not in actions:
        return False
    if policies and _token(event.get("policy_name")) not in policies:
        return False
    if agents and _token(event.get("agent_id")) not in agents:
        return False
    if tags:
        row_tags = set(_normalize_tokens(event.get("data_tags", [])))
        if not row_tags.intersection(tags):
            return False
    return True


def _parse_alert_rule(payload: dict[str, Any]) -> AlertRule | None:
    rule_id = _token(payload.get("rule_id"))
    name = str(payload.get("name", "")).strip()
    if not rule_id or not name:
        return None
    threshold = int(payload.get("threshold", 1))
    window = str(payload.get("window", "15m")).strip() or "15m"
    channels = _normalize_tokens(payload.get("channels", ["file"]))
    if not channels:
        channels = ("file",)
    filters = payload.get("filters", {})
    if not isinstance(filters, dict):
        filters = {}
    return AlertRule(
        rule_id=rule_id,
        name=name,
        threshold=max(threshold, 1),
        window=window,
        filters=dict(filters),
        channels=channels,
    )


def _tenant_from_event_metadata(event: dict[str, Any]) -> str | None:
    metadata = _metadata(event)
    return _token(metadata.get("tenant_id"))


def _resolve_optional_path(config_path: Path, value: str | None) -> Path | None:
    token = str(value).strip() if value is not None else ""
    if not token:
        return None
    raw = Path(token).expanduser()
    if raw.is_absolute():
        return raw.resolve()
    return (config_path.parent / raw).resolve()


_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>SafeAI Security Dashboard</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js"></script>
  <style>
    :root{
      --bg:#0c0e14;--bg-card:#161926;--bg-card-hover:#1c2133;
      --border:#252a3a;--border-light:#2f364a;
      --text:#e2e8f0;--text-sec:#8896ab;--text-dim:#5a6478;
      --green:#10b981;--red:#ef4444;--amber:#f59e0b;--indigo:#6366f1;--sky:#38bdf8;--pink:#ec4899;
      --green-bg:rgba(16,185,129,.12);--red-bg:rgba(239,68,68,.12);
      --amber-bg:rgba(245,158,11,.12);--indigo-bg:rgba(99,102,241,.12);
      --sky-bg:rgba(56,189,248,.12);--pink-bg:rgba(236,72,153,.12);
      --radius:12px;--radius-sm:8px;--radius-pill:999px;
      --font:"Inter","IBM Plex Sans","Segoe UI",system-ui,sans-serif;
      --mono:"JetBrains Mono","SFMono-Regular","Cascadia Code",monospace;
    }
    *{box-sizing:border-box;margin:0;padding:0;}
    body{font-family:var(--font);background:var(--bg);color:var(--text);font-size:14px;line-height:1.5;}
    a{color:var(--sky);text-decoration:none;}a:hover{text-decoration:underline;}
    /* Top chrome */
    .topbar{display:flex;align-items:center;gap:12px;padding:10px 20px;border-bottom:1px solid var(--border);background:#0e1019;position:sticky;top:0;z-index:100;}
    .topbar .logo{font-weight:700;font-size:1rem;color:var(--text);white-space:nowrap;}
    .topbar .logo span{color:var(--green);}
    nav{display:flex;gap:2px;margin-left:16px;}
    nav a{padding:6px 14px;border-radius:var(--radius-sm);color:var(--text-sec);font-size:.85rem;font-weight:500;transition:background .15s,color .15s;}
    nav a:hover{background:var(--bg-card);color:var(--text);text-decoration:none;}
    nav a.active{background:var(--bg-card);color:var(--text);}
    .spacer{flex:1;}
    .toolbar{display:flex;align-items:center;gap:8px;}
    .toolbar input,.toolbar select{background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius-sm);padding:6px 10px;color:var(--text);font:inherit;font-size:.85rem;}
    .toolbar input::placeholder{color:var(--text-dim);}
    .toolbar select option{background:var(--bg-card);}
    .btn{display:inline-flex;align-items:center;gap:6px;padding:6px 14px;border:none;border-radius:var(--radius-sm);font:inherit;font-size:.85rem;font-weight:500;cursor:pointer;transition:background .15s,opacity .15s;}
    .btn-primary{background:var(--green);color:#fff;}.btn-primary:hover{opacity:.85;}
    .btn-secondary{background:var(--bg-card);color:var(--text);border:1px solid var(--border);}.btn-secondary:hover{background:var(--bg-card-hover);}
    .btn-danger{background:var(--red);color:#fff;}.btn-danger:hover{opacity:.85;}
    .btn-warn{background:var(--amber);color:#111;}.btn-warn:hover{opacity:.85;}
    .btn-sm{padding:4px 10px;font-size:.8rem;}
    /* Layout */
    .wrap{max-width:1360px;margin:0 auto;padding:20px;}
    .page{display:none;}.page.active{display:block;}
    .grid{display:grid;gap:16px;}
    .grid-3{grid-template-columns:repeat(3,1fr);}
    .grid-2{grid-template-columns:1fr 1fr;}
    .grid-12{grid-template-columns:repeat(12,1fr);}
    .span-4{grid-column:span 4;}.span-6{grid-column:span 6;}.span-8{grid-column:span 8;}.span-12{grid-column:span 12;}
    /* Cards */
    .card{background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius);padding:16px;overflow:hidden;}
    .card h3{font-size:.8rem;font-weight:600;color:var(--text-sec);text-transform:uppercase;letter-spacing:.04em;margin-bottom:12px;}
    .card-clickable{cursor:pointer;transition:border-color .15s;}.card-clickable:hover{border-color:var(--text-dim);}
    .kpi-val{font-size:1.8rem;font-weight:700;line-height:1.2;}
    .kpi-sub{font-size:.8rem;color:var(--text-sec);margin-top:4px;}
    /* Pills */
    .pill{display:inline-block;padding:2px 10px;border-radius:var(--radius-pill);font-size:.75rem;font-weight:600;white-space:nowrap;}
    .pill-allow{background:var(--green-bg);color:var(--green);}.pill-block{background:var(--red-bg);color:var(--red);}
    .pill-redact{background:var(--amber-bg);color:var(--amber);}.pill-pending{background:var(--indigo-bg);color:var(--indigo);}
    .pill-info{background:var(--sky-bg);color:var(--sky);}.pill-default{background:rgba(255,255,255,.06);color:var(--text-sec);}
    .pill-pink{background:var(--pink-bg);color:var(--pink);}
    /* Tables */
    table{width:100%;border-collapse:collapse;font-size:.85rem;}
    th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--border);}
    th{color:var(--text-sec);font-weight:600;font-size:.78rem;text-transform:uppercase;letter-spacing:.03em;}
    tr:hover td{background:rgba(255,255,255,.02);}
    .mono{font-family:var(--mono);font-size:.8rem;}
    .truncate{max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
    /* Status bar */
    #status{min-height:20px;font-size:.85rem;color:var(--text-sec);padding:0 20px 0;}
    #status.err{color:var(--red);}
    /* JSON viewer */
    pre.json{margin:0;font-family:var(--mono);font-size:.8rem;background:#0a0c12;color:#93c5fd;border-radius:var(--radius-sm);padding:14px;max-height:400px;overflow:auto;border:1px solid var(--border);white-space:pre-wrap;word-break:break-all;}
    /* Tabs */
    .tabs{display:flex;gap:2px;margin-bottom:12px;border-bottom:1px solid var(--border);padding-bottom:0;}
    .tab{padding:8px 16px;font-size:.85rem;color:var(--text-sec);cursor:pointer;border-bottom:2px solid transparent;transition:color .15s,border-color .15s;margin-bottom:-1px;}
    .tab:hover{color:var(--text);}.tab.active{color:var(--text);border-bottom-color:var(--green);}
    .tab-content{display:none;}.tab-content.active{display:block;}
    /* Split pane */
    .split{display:grid;grid-template-columns:1fr 1fr;gap:16px;min-height:500px;}
    .split-left{border-right:1px solid var(--border);padding-right:16px;}
    /* Tree */
    .tree-node{padding:6px 8px;border-radius:var(--radius-sm);cursor:pointer;display:flex;align-items:center;gap:8px;font-size:.85rem;transition:background .12s;}
    .tree-node:hover{background:rgba(255,255,255,.04);}
    .tree-node.selected{background:var(--indigo-bg);border:1px solid rgba(99,102,241,.3);}
    .tree-children{margin-left:20px;border-left:1px solid var(--border);padding-left:8px;}
    .tree-icon{width:18px;height:18px;border-radius:4px;display:inline-flex;align-items:center;justify-content:center;font-size:.7rem;font-weight:700;flex-shrink:0;}
    .tree-icon.input{background:var(--sky-bg);color:var(--sky);}.tree-icon.action{background:var(--indigo-bg);color:var(--indigo);}
    .tree-icon.output{background:var(--green-bg);color:var(--green);}.tree-icon.memory{background:var(--pink-bg);color:var(--pink);}
    /* Gantt */
    .gantt-bar{height:20px;border-radius:4px;min-width:4px;position:relative;display:flex;align-items:center;padding:0 6px;font-size:.7rem;color:#fff;white-space:nowrap;overflow:hidden;}
    .gantt-row{display:flex;align-items:center;gap:8px;margin-bottom:4px;}
    .gantt-label{width:120px;font-size:.78rem;color:var(--text-sec);text-align:right;flex-shrink:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
    .gantt-track{flex:1;background:rgba(255,255,255,.03);border-radius:4px;height:22px;position:relative;}
    /* Detail panel header */
    .detail-header{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:16px;padding-bottom:12px;border-bottom:1px solid var(--border);}
    .detail-header .event-name{font-size:1rem;font-weight:600;}
    /* DAG */
    .dag-node{display:inline-flex;align-items:center;gap:6px;background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius-sm);padding:6px 12px;font-size:.82rem;}
    .dag-arrow{color:var(--text-dim);font-size:1.2rem;margin:0 4px;}
    .dag-wrap{display:flex;align-items:center;flex-wrap:wrap;gap:4px;padding:12px 0;}
    /* Empty state */
    .empty{text-align:center;padding:40px 20px;color:var(--text-dim);}
    .empty h4{font-size:1rem;margin-bottom:8px;color:var(--text-sec);}
    /* Chart container */
    .chart-wrap{position:relative;height:220px;}
    /* Responsive */
    @media(max-width:1000px){
      .grid-3,.grid-2{grid-template-columns:1fr;}
      .grid-12 .span-4,.grid-12 .span-6,.grid-12 .span-8{grid-column:span 12;}
      .split{grid-template-columns:1fr;}.split-left{border-right:none;padding-right:0;border-bottom:1px solid var(--border);padding-bottom:16px;}
      nav{flex-wrap:wrap;}
      .toolbar{flex-wrap:wrap;}
      .gantt-label{width:80px;}
    }
  </style>
</head>
<body>
  <!-- Top bar -->
  <div class="topbar">
    <div class="logo"><span>&#9679;</span> SafeAI</div>
    <nav id="main-nav">
      <a href="#/dashboard" data-page="dashboard">Dashboard</a>
      <a href="#/traces" data-page="traces">Traces</a>
      <a href="#/agents" data-page="agents">Agents</a>
      <a href="#/approvals" data-page="approvals">Approvals</a>
      <a href="#/alerts" data-page="alerts">Alerts</a>
      <a href="#/compliance" data-page="compliance">Compliance</a>
    </nav>
    <div class="spacer"></div>
    <div class="toolbar">
      <input id="user" placeholder="x-safeai-user" value="security-admin"/>
      <input id="tenant" placeholder="tenant (optional)"/>
      <select id="window">
        <option value="15m">15m</option>
        <option value="1h">1h</option>
        <option value="24h" selected>24h</option>
        <option value="7d">7d</option>
      </select>
      <button class="btn btn-primary" id="refresh">Refresh</button>
    </div>
  </div>
  <div id="status"></div>

  <!-- ==================== DASHBOARD PAGE ==================== -->
  <div class="wrap">
  <div id="page-dashboard" class="page">
    <div class="grid grid-3" style="margin-bottom:16px;">
      <div class="card">
        <h3>Events</h3>
        <div class="kpi-val" id="kpi-events">-</div>
        <div class="kpi-sub" id="kpi-events-sub"></div>
        <div id="kpi-events-bars" style="margin-top:10px;"></div>
      </div>
      <div class="card">
        <h3>Model Costs</h3>
        <div class="kpi-val" id="kpi-cost">-</div>
        <div class="kpi-sub" id="kpi-cost-sub"></div>
        <div id="kpi-cost-detail" style="margin-top:10px;font-size:.82rem;"></div>
      </div>
      <div class="card">
        <h3>Policy Scores</h3>
        <div class="kpi-val" id="kpi-scores">-</div>
        <div class="kpi-sub" id="kpi-scores-sub"></div>
        <div id="kpi-scores-detail" style="margin-top:10px;"></div>
      </div>
    </div>
    <div class="grid grid-2" style="margin-bottom:16px;">
      <div class="card"><h3>Events Over Time</h3><div class="chart-wrap"><canvas id="chart-events"></canvas></div></div>
      <div class="card"><h3>Cost Over Time</h3><div class="chart-wrap"><canvas id="chart-cost"></canvas></div></div>
    </div>
    <div class="card" style="margin-bottom:16px;">
      <h3>Recent Incidents</h3>
      <table><thead><tr><th>Time</th><th>Boundary</th><th>Agent</th><th>Action</th><th>Policy</th><th>Reason</th></tr></thead>
      <tbody id="incidents-body"></tbody></table>
    </div>
    <div class="grid grid-2">
      <div class="card">
        <h3>Tenant Policy Sets</h3>
        <div id="tenant-list" style="font-size:.85rem;color:var(--text-sec);">No data</div>
      </div>
      <div class="card">
        <h3>Recent Alerts</h3>
        <div id="dashboard-alerts" style="font-size:.85rem;color:var(--text-sec);">No alerts</div>
      </div>
    </div>
  </div>

  <!-- ==================== TRACES PAGE ==================== -->
  <div id="page-traces" class="page">
    <div class="card" style="margin-bottom:16px;">
      <h3>Traces</h3>
      <div style="display:flex;gap:8px;margin-bottom:12px;">
        <input id="trace-search" placeholder="Search by event ID, agent, tool..." style="flex:1;background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-sm);padding:8px 12px;color:var(--text);font:inherit;font-size:.85rem;"/>
        <button class="btn btn-secondary" id="trace-search-btn">Search</button>
      </div>
      <table><thead><tr><th>Event ID</th><th>Time</th><th>Boundary</th><th>Agent</th><th>Tool</th><th>Action</th><th>Cost</th></tr></thead>
      <tbody id="traces-body"></tbody></table>
    </div>
  </div>

  <!-- ==================== TRACE DETAIL PAGE ==================== -->
  <div id="page-trace-detail" class="page">
    <div style="margin-bottom:12px;">
      <a href="#/traces" style="font-size:.85rem;">&larr; Back to Traces</a>
    </div>
    <div class="split">
      <div class="split-left">
        <div class="tabs" id="trace-view-tabs">
          <div class="tab active" data-tab="tree">Tree</div>
          <div class="tab" data-tab="timeline">Timeline</div>
          <div class="tab" data-tab="dag">Graph</div>
        </div>
        <div id="trace-tree" class="tab-content active"></div>
        <div id="trace-timeline" class="tab-content"></div>
        <div id="trace-dag" class="tab-content"></div>
      </div>
      <div>
        <div class="detail-header" id="detail-header"></div>
        <div class="tabs" id="detail-tabs">
          <div class="tab active" data-tab="preview">Preview</div>
          <div class="tab" data-tab="json">JSON</div>
        </div>
        <div id="detail-preview" class="tab-content active"></div>
        <div id="detail-json" class="tab-content"></div>
        <div class="card" style="margin-top:16px;">
          <h3>Metadata</h3>
          <pre class="json" id="detail-metadata">{}</pre>
        </div>
      </div>
    </div>
  </div>

  <!-- ==================== AGENTS PAGE ==================== -->
  <div id="page-agents" class="page">
    <div class="card" style="margin-bottom:16px;">
      <h3>Agents</h3>
      <table><thead><tr><th>Agent ID</th><th>Events</th><th>Last Seen</th><th>Actions</th></tr></thead>
      <tbody id="agents-body"></tbody></table>
    </div>
  </div>

  <!-- ==================== AGENT DETAIL PAGE ==================== -->
  <div id="page-agent-detail" class="page">
    <div style="margin-bottom:12px;">
      <a href="#/agents" style="font-size:.85rem;">&larr; Back to Agents</a>
    </div>
    <div class="card" style="margin-bottom:16px;">
      <h3 id="agent-detail-title">Agent</h3>
      <div id="agent-detail-stats" style="margin-bottom:12px;"></div>
      <table><thead><tr><th>Event ID</th><th>Time</th><th>Boundary</th><th>Tool</th><th>Action</th><th>Reason</th></tr></thead>
      <tbody id="agent-detail-body"></tbody></table>
    </div>
  </div>

  <!-- ==================== APPROVALS PAGE ==================== -->
  <div id="page-approvals" class="page">
    <div class="card">
      <h3>Approval Queue</h3>
      <div style="display:flex;gap:8px;margin-bottom:12px;">
        <button class="btn btn-secondary btn-sm approval-filter active" data-status="pending">Pending</button>
        <button class="btn btn-secondary btn-sm approval-filter" data-status="">All</button>
      </div>
      <table><thead><tr><th>Request ID</th><th>Agent</th><th>Tool</th><th>Reason</th><th>Status</th><th>Actions</th></tr></thead>
      <tbody id="approvals-body"></tbody></table>
    </div>
  </div>

  <!-- ==================== ALERTS PAGE ==================== -->
  <div id="page-alerts" class="page">
    <div class="grid grid-2" style="margin-bottom:16px;">
      <div class="card">
        <h3>Alert Rules</h3>
        <table><thead><tr><th>Rule</th><th>Name</th><th>Threshold</th><th>Window</th><th>Channels</th></tr></thead>
        <tbody id="alert-rules-body"></tbody></table>
      </div>
      <div class="card">
        <h3>Alert History</h3>
        <div style="margin-bottom:10px;">
          <button class="btn btn-warn btn-sm" id="evaluate-alerts-btn">Evaluate Now</button>
        </div>
        <div id="alert-history"></div>
      </div>
    </div>
    <div class="card">
      <h3>Evaluation Result</h3>
      <pre class="json" id="alert-eval-json">{}</pre>
    </div>
  </div>

  <!-- ==================== COMPLIANCE PAGE ==================== -->
  <div id="page-compliance" class="page">
    <div class="card">
      <h3>Compliance Report</h3>
      <div style="display:flex;gap:8px;margin-bottom:14px;">
        <button class="btn btn-primary btn-sm" id="gen-report-btn">Generate Report</button>
      </div>
      <pre class="json" id="compliance-json">{}</pre>
    </div>
  </div>
  </div><!-- /wrap -->

  <script>
  /* ============================================================
     SafeAI Security Dashboard — Observability UI
     ============================================================ */
  (function(){
    "use strict";

    /* -- Helpers -- */
    const $=s=>document.getElementById(s);
    const $$=s=>document.querySelectorAll(s);
    const userIn=$("user"), tenantIn=$("tenant"), windowIn=$("window");

    function authHeaders(){
      const h={"x-safeai-user":userIn.value.trim()};
      const t=tenantIn.value.trim(); if(t) h["x-safeai-tenant"]=t;
      return h;
    }
    function setStatus(msg,bad){
      const el=$("status"); el.textContent=msg; el.className=bad?"err":"";
    }
    async function api(path,opts={}){
      const headers=Object.assign({},authHeaders(),opts.headers||{});
      if(opts.body&&!headers["content-type"]) headers["content-type"]="application/json";
      const res=await fetch(path,Object.assign({},opts,{headers}));
      if(!res.ok){const t=await res.text();throw new Error(res.status+" "+res.statusText+": "+t);}
      return res.json();
    }
    function pillClass(action){
      if(action==="block")return"pill-block";if(action==="redact")return"pill-redact";
      if(action==="pending"||action==="require_approval")return"pill-pending";
      if(action==="allow"||action==="approve")return"pill-allow";
      if(action==="deny")return"pill-block";return"pill-default";
    }
    function pill(text){return '<span class="pill '+pillClass(text)+'">'+esc(text)+'</span>';}
    function esc(s){if(!s)return"-";const d=document.createElement("div");d.textContent=String(s);return d.innerHTML;}
    function shortTime(ts){if(!ts)return"-";try{const d=new Date(ts);return d.toLocaleTimeString([],{hour:"2-digit",minute:"2-digit",second:"2-digit"});}catch(e){return ts;}}
    function shortId(id){if(!id)return"-";return id.length>16?id.slice(0,16)+"…":id;}
    function usd(v){if(v==null||v===0)return"$0.00";return"$"+Number(v).toFixed(4);}
    function pct(n,total){if(!total)return"0%";return Math.round(n/total*100)+"%";}

    /* -- Chart instances -- */
    let chartEvents=null, chartCost=null;
    const chartColors=["#10b981","#6366f1","#f59e0b","#ec4899","#38bdf8","#ef4444","#a78bfa","#fb923c"];
    function makeChartOpts(type){
      return{
        responsive:true,maintainAspectRatio:false,
        plugins:{legend:{labels:{color:"#8896ab",font:{size:11}}}},
        scales:{
          x:{ticks:{color:"#5a6478",font:{size:10}},grid:{color:"#252a3a"}},
          y:{ticks:{color:"#5a6478",font:{size:10}},grid:{color:"#252a3a"},beginAtZero:true}
        }
      };
    }

    /* -- Router -- */
    const pages=["dashboard","traces","trace-detail","agents","agent-detail","approvals","alerts","compliance"];
    let currentPage="dashboard";

    function navigate(hash){
      if(!hash||hash==="#/"||hash==="#")hash="#/dashboard";
      const parts=hash.replace("#/","").split("/");
      let page=parts[0];
      const param=parts.slice(1).join("/");
      if(page==="trace"&&param)page="trace-detail";
      if(page==="agent"&&param)page="agent-detail";
      if(!pages.includes(page))page="dashboard";
      pages.forEach(p=>{const el=$("page-"+p);if(el)el.classList.toggle("active",p===page);});
      $$("nav a").forEach(a=>{a.classList.toggle("active",a.dataset.page===page||(page==="trace-detail"&&a.dataset.page==="traces")||(page==="agent-detail"&&a.dataset.page==="agents"));});
      currentPage=page;
      if(page==="dashboard")loadDashboard();
      else if(page==="traces")loadTraces();
      else if(page==="trace-detail")loadTraceDetail(param);
      else if(page==="agents")loadAgents();
      else if(page==="agent-detail")loadAgentDetail(param);
      else if(page==="approvals")loadApprovals();
      else if(page==="alerts")loadAlerts();
      else if(page==="compliance"){/* on demand */}
    }

    window.addEventListener("hashchange",()=>navigate(location.hash));

    /* ============================================================
       DASHBOARD PAGE
       ============================================================ */
    let _overviewCache=null, _costCache=null, _eventsCache=[];

    async function loadDashboard(){
      try{
        const last=windowIn.value;
        const [overview, cost, eventsResp]=await Promise.all([
          api("/v1/dashboard/overview?last="+encodeURIComponent(last)),
          api("/v1/dashboard/cost/summary").catch(()=>null),
          api("/v1/dashboard/events/query",{method:"POST",body:JSON.stringify({last:last,limit:500,newest_first:true})}).catch(()=>({events:[]}))
        ]);
        _overviewCache=overview;_costCache=cost;_eventsCache=eventsResp.events||[];

        /* KPI: Events */
        $("kpi-events").textContent=overview.events_total||0;
        const bc=overview.boundary_counts||{};
        $("kpi-events-sub").textContent=Object.entries(bc).map(([k,v])=>k+": "+v).join(" · ")||"";
        const agentCounts={};(_eventsCache).forEach(e=>{const a=e.agent_id||"unknown";agentCounts[a]=(agentCounts[a]||0)+1;});
        const totalEvt=overview.events_total||1;
        let barsHtml="";
        Object.entries(agentCounts).sort((a,b)=>b[1]-a[1]).slice(0,5).forEach(([a,c],i)=>{
          const w=Math.max(Math.round(c/totalEvt*100),2);
          barsHtml+='<div style="display:flex;align-items:center;gap:8px;margin-top:4px;font-size:.78rem;"><span style="color:var(--text-sec);width:90px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">'+esc(a)+'</span><div style="flex:1;background:rgba(255,255,255,.05);border-radius:3px;height:14px;"><div style="width:'+w+'%;height:100%;border-radius:3px;background:'+chartColors[i%chartColors.length]+';"></div></div><span style="color:var(--text-dim);min-width:30px;text-align:right;">'+c+'</span></div>';
        });
        $("kpi-events-bars").innerHTML=barsHtml;

        /* KPI: Cost */
        if(cost){
          $("kpi-cost").textContent=usd(cost.total_cost);
          $("kpi-cost-sub").textContent=(cost.total_input_tokens||0).toLocaleString()+" in / "+(cost.total_output_tokens||0).toLocaleString()+" out tokens";
          let costHtml='<table style="width:100%;font-size:.78rem;"><tr><th style="padding:2px 6px;">Model</th><th style="padding:2px 6px;">Cost</th></tr>';
          Object.entries(cost.by_model||{}).forEach(([m,c])=>{costHtml+="<tr><td style='padding:2px 6px;'><span class='pill pill-info'>"+esc(m)+"</span></td><td style='padding:2px 6px;'>"+usd(c)+"</td></tr>";});
          costHtml+="</table>";
          $("kpi-cost-detail").innerHTML=costHtml;
        }else{$("kpi-cost").textContent="$0.00";$("kpi-cost-sub").textContent="No cost data";$("kpi-cost-detail").innerHTML="";}

        /* KPI: Scores (action counts) */
        const ac=overview.action_counts||{};
        const totalAc=Object.values(ac).reduce((s,v)=>s+v,0);
        $("kpi-scores").textContent=totalAc;
        $("kpi-scores-sub").textContent="policy evaluations";
        let scoresHtml="";
        ["allow","block","redact","require_approval","approve","deny"].forEach(a=>{
          if(ac[a]){scoresHtml+='<span style="margin-right:8px;">'+pill(a)+' '+ac[a]+' ('+pct(ac[a],totalAc)+')</span>';}
        });
        $("kpi-scores-detail").innerHTML=scoresHtml||'<span style="color:var(--text-dim);">No evaluations</span>';

        /* Charts */
        renderEventsChart(_eventsCache);
        renderCostChart(cost);

        /* Incidents */
        const incidents=overview.recent_incidents||[];
        const ib=$("incidents-body");ib.innerHTML="";
        if(!incidents.length){ib.innerHTML='<tr><td colspan="6" style="color:var(--text-dim);text-align:center;">No incidents</td></tr>';}
        incidents.slice(0,15).forEach(r=>{
          const tr=document.createElement("tr");tr.style.cursor="pointer";
          tr.innerHTML='<td class="mono">'+esc(shortTime(r.timestamp))+'</td><td>'+pill(r.boundary||"")+'</td><td>'+esc(r.agent_id)+'</td><td>'+pill(r.action||"")+'</td><td>'+esc(r.policy_name)+'</td><td class="truncate">'+esc(r.reason)+'</td>';
          tr.addEventListener("click",()=>{_selectedEvent=r;location.hash="#/trace/"+(r.session_id||r.event_id);});
          ib.appendChild(tr);
        });

        /* Tenants */
        const tenants=overview.tenants||[];
        $("tenant-list").innerHTML=tenants.length?tenants.map(t=>'<div style="margin-bottom:4px;"><span class="pill pill-info">'+esc(t.tenant_id)+'</span> '+((t.policy_files||[]).length)+' policies · '+((t.agents||[]).length)+' agents</div>').join(""):'<span style="color:var(--text-dim);">No tenants</span>';

        /* Alerts summary */
        const alerts=overview.recent_alerts||[];
        $("dashboard-alerts").innerHTML=alerts.length?alerts.slice(0,5).map(a=>'<div style="margin-bottom:4px;">'+pill("block")+' '+esc(a.rule_name||a.rule_id||"alert")+' <span style="color:var(--text-dim);">'+esc(a.fired_at||"")+'</span></div>').join(""):'<span style="color:var(--text-dim);">No recent alerts</span>';

        setStatus("Dashboard loaded · window "+last);
      }catch(err){setStatus(String(err),true);}
    }

    function renderEventsChart(events){
      const buckets={};const boundarySet=new Set();
      events.forEach(e=>{
        const ts=e.timestamp;if(!ts)return;
        const d=ts.slice(0,13)+":00:00";
        const b=e.boundary||"unknown";
        boundarySet.add(b);
        if(!buckets[d])buckets[d]={};
        buckets[d][b]=(buckets[d][b]||0)+1;
      });
      const labels=Object.keys(buckets).sort();
      const boundaries=Array.from(boundarySet);
      const datasets=boundaries.map((b,i)=>({
        label:b,data:labels.map(l=>(buckets[l]||{})[b]||0),
        borderColor:chartColors[i%chartColors.length],backgroundColor:chartColors[i%chartColors.length]+"33",
        tension:.3,fill:true,pointRadius:2
      }));
      const ctx=$("chart-events");if(!ctx)return;
      if(chartEvents){chartEvents.destroy();}
      chartEvents=new Chart(ctx,{type:"line",data:{labels:labels.map(l=>l.slice(5,16)),datasets},options:makeChartOpts()});
    }

    function renderCostChart(cost){
      const ctx=$("chart-cost");if(!ctx)return;
      if(chartCost){chartCost.destroy();}
      const models=Object.keys((cost&&cost.by_model)||{});
      if(!models.length){
        chartCost=new Chart(ctx,{type:"line",data:{labels:["No data"],datasets:[{label:"Cost",data:[0],borderColor:chartColors[0]}]},options:makeChartOpts()});
        return;
      }
      const datasets=models.map((m,i)=>({label:m,data:[cost.by_model[m]],borderColor:chartColors[i%chartColors.length],backgroundColor:chartColors[i%chartColors.length]+"33",tension:.3,fill:true,pointRadius:3}));
      chartCost=new Chart(ctx,{type:"bar",data:{labels:["Total"],datasets},options:makeChartOpts()});
    }

    /* ============================================================
       TRACES PAGE
       ============================================================ */
    async function loadTraces(){
      try{
        const last=windowIn.value;
        const data=await api("/v1/dashboard/events/query",{method:"POST",body:JSON.stringify({last:last,limit:200,newest_first:true})});
        const events=data.events||[];
        renderTracesTable(events);
        setStatus("Loaded "+events.length+" events");
      }catch(err){setStatus(String(err),true);}
    }

    function renderTracesTable(events){
      const body=$("traces-body");body.innerHTML="";
      if(!events.length){body.innerHTML='<tr><td colspan="7" class="empty"><h4>No events found</h4></td></tr>';return;}
      events.forEach(e=>{
        const tr=document.createElement("tr");tr.style.cursor="pointer";
        tr.innerHTML='<td class="mono" style="max-width:120px;overflow:hidden;text-overflow:ellipsis;">'+esc(shortId(e.event_id))+'</td><td class="mono">'+esc(shortTime(e.timestamp))+'</td><td>'+pill(e.boundary||"")+'</td><td>'+esc(e.agent_id)+'</td><td>'+esc(e.tool_name)+'</td><td>'+pill(e.action||"")+'</td><td>'+usd(e.estimated_cost)+'</td>';
        tr.addEventListener("click",()=>{_selectedEvent=e;location.hash="#/trace/"+(e.session_id||e.event_id);});
        body.appendChild(tr);
      });
    }

    /* Search */
    $("trace-search-btn").addEventListener("click",async()=>{
      const q=$("trace-search").value.trim().toLowerCase();
      if(!q){loadTraces();return;}
      try{
        const data=await api("/v1/dashboard/events/query",{method:"POST",body:JSON.stringify({last:windowIn.value,limit:500,newest_first:true})});
        const filtered=(data.events||[]).filter(e=>{
          return[e.event_id,e.agent_id,e.tool_name,e.boundary,e.action,e.policy_name,e.reason,e.session_id].some(v=>v&&String(v).toLowerCase().includes(q));
        });
        renderTracesTable(filtered);
        setStatus("Found "+filtered.length+" matching events");
      }catch(err){setStatus(String(err),true);}
    });
    $("trace-search").addEventListener("keydown",e=>{if(e.key==="Enter")$("trace-search-btn").click();});

    /* ============================================================
       TRACE DETAIL PAGE
       ============================================================ */
    let _selectedEvent=null;

    async function loadTraceDetail(id){
      try{
        let events=[];
        /* Try session trace first, fall back to single event query */
        if(id){
          try{
            const sessData=await api("/v1/dashboard/observe/sessions/"+encodeURIComponent(id)+"?limit=200");
            events=sessData.events||[];
          }catch(e){}
          if(!events.length){
            try{
              const qData=await api("/v1/dashboard/events/query",{method:"POST",body:JSON.stringify({event_id:id,limit:50,newest_first:false})});
              events=qData.events||[];
            }catch(e){}
          }
        }
        if(!events.length&&_selectedEvent){events=[_selectedEvent];}
        if(!events.length){
          $("trace-tree").innerHTML='<div class="empty"><h4>No trace data found</h4><p>Session or event ID: '+esc(id)+'</p></div>';
          return;
        }

        renderTree(events);
        renderGantt(events);
        renderDag(events);

        /* Select first event by default */
        selectEvent(events[0]);
        setStatus("Trace loaded · "+events.length+" events");
      }catch(err){setStatus(String(err),true);}
    }

    function renderTree(events){
      const container=$("trace-tree");container.innerHTML="";
      /* Group by agent */
      const agents={};
      events.forEach(e=>{
        const a=e.agent_id||"unknown";
        if(!agents[a])agents[a]=[];
        agents[a].push(e);
      });
      Object.entries(agents).forEach(([agentId,evts])=>{
        const agentDiv=document.createElement("div");
        agentDiv.innerHTML='<div class="tree-node" style="font-weight:600;"><span class="tree-icon action">A</span> '+esc(agentId)+' <span style="color:var(--text-dim);font-weight:400;font-size:.78rem;">'+evts.length+' events</span></div>';
        const children=document.createElement("div");children.className="tree-children";
        evts.forEach(e=>{
          const node=document.createElement("div");node.className="tree-node";
          const iconCls=e.boundary||"action";
          const iconLetter=(e.boundary||"a")[0].toUpperCase();
          const costStr=e.estimated_cost?' <span style="color:var(--text-dim);">'+usd(e.estimated_cost)+'</span>':"";
          node.innerHTML='<span class="tree-icon '+esc(iconCls)+'">'+iconLetter+'</span> <span>'+esc(e.tool_name||e.boundary||e.action||"event")+'</span> '+pill(e.action||"")+costStr;
          node.addEventListener("click",()=>{
            $$(".tree-node.selected").forEach(n=>n.classList.remove("selected"));
            node.classList.add("selected");
            selectEvent(e);
          });
          children.appendChild(node);
        });
        agentDiv.appendChild(children);
        container.appendChild(agentDiv);
      });
    }

    function renderGantt(events){
      const container=$("trace-timeline");container.innerHTML="";
      if(!events.length)return;
      const times=events.map(e=>e.timestamp?new Date(e.timestamp).getTime():0).filter(t=>t>0);
      if(!times.length)return;
      const minT=Math.min(...times), maxT=Math.max(...times);
      const range=Math.max(maxT-minT,1);
      events.forEach((e,i)=>{
        const t=e.timestamp?new Date(e.timestamp).getTime():0;
        if(!t)return;
        const left=((t-minT)/range*100);
        const width=Math.max(2,100/events.length);
        const color=chartColors[i%chartColors.length];
        const row=document.createElement("div");row.className="gantt-row";
        row.innerHTML='<div class="gantt-label">'+esc(e.tool_name||e.boundary||"evt")+'</div><div class="gantt-track"><div class="gantt-bar" style="position:absolute;left:'+left+'%;width:'+width+'%;background:'+color+';">'+esc(shortTime(e.timestamp))+'</div></div>';
        row.style.cursor="pointer";
        row.addEventListener("click",()=>selectEvent(e));
        container.appendChild(row);
      });
    }

    function renderDag(events){
      const container=$("trace-dag");container.innerHTML="";
      const links=events.filter(e=>e.source_agent_id&&e.destination_agent_id);
      if(!links.length){container.innerHTML='<div style="color:var(--text-dim);padding:12px;font-size:.85rem;">No multi-agent routing data in this trace.</div>';return;}
      const seen=new Set();const nodes=[];
      links.forEach(e=>{
        if(!seen.has(e.source_agent_id)){seen.add(e.source_agent_id);nodes.push(e.source_agent_id);}
        if(!seen.has(e.destination_agent_id)){seen.add(e.destination_agent_id);nodes.push(e.destination_agent_id);}
      });
      const wrap=document.createElement("div");wrap.className="dag-wrap";
      nodes.forEach((n,i)=>{
        if(i>0){const arrow=document.createElement("span");arrow.className="dag-arrow";arrow.textContent="→";wrap.appendChild(arrow);}
        const node=document.createElement("span");node.className="dag-node";
        node.innerHTML='<span class="tree-icon action">'+n[0].toUpperCase()+'</span> '+esc(n);
        wrap.appendChild(node);
      });
      container.appendChild(wrap);
    }

    function selectEvent(e){
      if(!e)return;
      /* Header */
      const hdr=$("detail-header");
      const btype=e.boundary||"action";
      const tokensIn=e.tokens_in||0,tokensOut=e.tokens_out||0;
      hdr.innerHTML='<span class="tree-icon '+esc(btype)+'" style="width:24px;height:24px;font-size:.85rem;">'+btype[0].toUpperCase()+'</span>'
        +'<span class="event-name">'+esc(e.tool_name||e.boundary||"Event")+'</span>'
        +pill(e.action||"")
        +(e.cost_model?'<span class="pill pill-info">'+esc(e.cost_model)+'</span>':"")
        +'<span class="pill pill-default">'+tokensIn+' → '+tokensOut+' tokens</span>'
        +(e.estimated_cost?'<span class="pill pill-default">'+usd(e.estimated_cost)+'</span>':"")
        +'<span style="color:var(--text-dim);font-size:.78rem;margin-left:auto;">'+esc(e.timestamp)+'</span>';

      /* Preview tab */
      const prev=$("detail-preview");
      let html='<div style="margin-bottom:12px;"><strong>Reason:</strong> '+esc(e.reason)+'</div>';
      html+='<div style="margin-bottom:8px;"><strong>Policy:</strong> '+esc(e.policy_name||"none")+'</div>';
      html+='<div style="margin-bottom:8px;"><strong>Action:</strong> '+pill(e.action||"")+'</div>';
      html+='<div style="margin-bottom:8px;"><strong>Boundary:</strong> '+pill(e.boundary||"")+'</div>';
      if(e.data_tags&&e.data_tags.length){
        html+='<div style="margin-bottom:8px;"><strong>Data Tags:</strong> '+e.data_tags.map(t=>'<span class="pill pill-pink">'+esc(t)+'</span>').join(" ")+'</div>';
      }
      if(e.tool_name)html+='<div style="margin-bottom:8px;"><strong>Tool:</strong> <span class="pill pill-info">'+esc(e.tool_name)+'</span></div>';
      if(e.agent_id)html+='<div style="margin-bottom:8px;"><strong>Agent:</strong> '+esc(e.agent_id)+'</div>';
      if(e.session_id)html+='<div style="margin-bottom:8px;"><strong>Session:</strong> <span class="mono">'+esc(e.session_id)+'</span></div>';
      if(e.source_agent_id)html+='<div style="margin-bottom:8px;"><strong>Source Agent:</strong> '+esc(e.source_agent_id)+'</div>';
      if(e.destination_agent_id)html+='<div style="margin-bottom:8px;"><strong>Destination Agent:</strong> '+esc(e.destination_agent_id)+'</div>';
      prev.innerHTML=html;

      /* JSON tab */
      $("detail-json").innerHTML='<div style="margin-bottom:8px;display:flex;gap:8px;"><button class="btn btn-secondary btn-sm" id="detail-copy-btn">Copy</button></div><pre class="json">'+esc(JSON.stringify(e,null,2))+'</pre>';
      const copyBtn=$("detail-copy-btn");
      if(copyBtn){
        copyBtn.addEventListener("click",()=>{
          const jsonPre=$("detail-json").querySelector("pre");
          if(!jsonPre)return;
          navigator.clipboard.writeText(jsonPre.textContent).then(()=>{
            copyBtn.textContent="Copied!";
          }).catch(()=>{});
        });
      }

      /* Metadata */
      $("detail-metadata").textContent=JSON.stringify(e.metadata||{},null,2);
    }

    /* Trace view tabs */
    $("trace-view-tabs").addEventListener("click",e=>{
      const tab=e.target.closest(".tab");if(!tab)return;
      const t=tab.dataset.tab;
      $$("#trace-view-tabs .tab").forEach(x=>x.classList.toggle("active",x===tab));
      ["trace-tree","trace-timeline","trace-dag"].forEach(id=>{
        const el=$(id);if(el)el.classList.toggle("active",id==="trace-"+t);
      });
    });
    /* Detail tabs */
    $("detail-tabs").addEventListener("click",e=>{
      const tab=e.target.closest(".tab");if(!tab)return;
      const t=tab.dataset.tab;
      $$("#detail-tabs .tab").forEach(x=>x.classList.toggle("active",x===tab));
      ["detail-preview","detail-json"].forEach(id=>{
        const el=$(id);if(el)el.classList.toggle("active",id==="detail-"+t);
      });
    });

    /* ============================================================
       AGENTS PAGE
       ============================================================ */
    async function loadAgents(){
      try{
        const last=windowIn.value;
        const data=await api("/v1/dashboard/observe/agents?last="+encodeURIComponent(last));
        const agents=data.agents||[];
        const body=$("agents-body");body.innerHTML="";
        if(!agents.length){body.innerHTML='<tr><td colspan="4" class="empty"><h4>No agents observed</h4></td></tr>';return;}
        agents.forEach(a=>{
          const tr=document.createElement("tr");tr.style.cursor="pointer";
          tr.innerHTML='<td class="mono">'+esc(a.agent_id)+'</td><td>'+esc(a.event_count)+'</td><td class="mono">'+esc(shortTime(a.last_seen))+'</td><td><button class="btn btn-secondary btn-sm">Details →</button></td>';
          tr.addEventListener("click",()=>{location.hash="#/agent/"+encodeURIComponent(a.agent_id);});
          body.appendChild(tr);
        });
        setStatus("Loaded "+agents.length+" agents");
      }catch(err){setStatus(String(err),true);}
    }

    /* ============================================================
       AGENT DETAIL PAGE
       ============================================================ */
    async function loadAgentDetail(agentId){
      try{
        const last=windowIn.value;
        const data=await api("/v1/dashboard/observe/agents/"+encodeURIComponent(agentId)+"?last="+encodeURIComponent(last)+"&limit=100");
        $("agent-detail-title").textContent="Agent: "+agentId;
        const events=data.events||[];
        $("agent-detail-stats").innerHTML='<span class="pill pill-info">'+events.length+' events</span> <span class="pill pill-default">Last seen: '+(data.last_seen?shortTime(data.last_seen):"-")+'</span>';
        const body=$("agent-detail-body");body.innerHTML="";
        events.forEach(e=>{
          const tr=document.createElement("tr");tr.style.cursor="pointer";
          tr.innerHTML='<td class="mono">'+esc(shortId(e.event_id))+'</td><td class="mono">'+esc(shortTime(e.timestamp))+'</td><td>'+pill(e.boundary||"")+'</td><td>'+esc(e.tool_name)+'</td><td>'+pill(e.action||"")+'</td><td class="truncate">'+esc(e.reason)+'</td>';
          tr.addEventListener("click",()=>{_selectedEvent=e;location.hash="#/trace/"+(e.session_id||e.event_id);});
          body.appendChild(tr);
        });
        setStatus("Agent "+agentId+" · "+events.length+" events");
      }catch(err){setStatus(String(err),true);}
    }

    /* ============================================================
       APPROVALS PAGE
       ============================================================ */
    let _approvalStatus="pending";

    async function loadApprovals(status){
      if(status!==undefined)_approvalStatus=status;
      try{
        let url="/v1/dashboard/approvals?limit=50&newest_first=true";
        if(_approvalStatus)url+="&status="+encodeURIComponent(_approvalStatus);
        const rows=await api(url);
        const body=$("approvals-body");body.innerHTML="";
        if(!rows.length){body.innerHTML='<tr><td colspan="6" class="empty"><h4>No approvals</h4></td></tr>';return;}
        rows.forEach(row=>{
          const tr=document.createElement("tr");
          const isPending=row.status==="pending";
          tr.innerHTML='<td class="mono">'+esc(shortId(row.request_id))+'</td><td>'+esc(row.agent_id)+'</td><td>'+esc(row.tool_name)+'</td><td class="truncate">'+esc(row.reason)+'</td><td>'+pill(row.status||"pending")+'</td>'
            +'<td>'+(isPending?'<button class="btn btn-primary btn-sm" data-act="approve" data-id="'+esc(row.request_id)+'">Approve</button> <button class="btn btn-danger btn-sm" data-act="deny" data-id="'+esc(row.request_id)+'">Deny</button>':"-")+'</td>';
          body.appendChild(tr);
        });
        body.querySelectorAll("button[data-act]").forEach(btn=>btn.addEventListener("click",async(ev)=>{
          ev.stopPropagation();
          const reqId=btn.dataset.id,decision=btn.dataset.act;
          try{
            await api("/v1/dashboard/approvals/"+encodeURIComponent(reqId)+"/"+decision,{method:"POST",body:JSON.stringify({note:"dashboard-"+decision})});
            setStatus("Request "+reqId+" "+decision+"d");
            loadApprovals();
          }catch(err){setStatus(String(err),true);}
        }));
        setStatus("Loaded "+rows.length+" approvals");
      }catch(err){setStatus(String(err),true);}
    }

    $$(".approval-filter").forEach(btn=>btn.addEventListener("click",()=>{
      $$(".approval-filter").forEach(b=>b.classList.remove("active"));
      btn.classList.add("active");
      loadApprovals(btn.dataset.status);
    }));

    /* ============================================================
       ALERTS PAGE
       ============================================================ */
    async function loadAlerts(){
      try{
        const [rules, history]=await Promise.all([
          api("/v1/dashboard/alerts/rules"),
          api("/v1/dashboard/alerts/history?limit=30").catch(()=>({alerts:[]}))
        ]);
        const rb=$("alert-rules-body");rb.innerHTML="";
        (rules||[]).forEach(r=>{
          rb.innerHTML+='<tr><td class="mono">'+esc(r.rule_id)+'</td><td>'+esc(r.name)+'</td><td>'+esc(r.threshold)+'</td><td>'+esc(r.window)+'</td><td>'+(r.channels||[]).map(c=>'<span class="pill pill-default">'+esc(c)+'</span>').join(" ")+'</td></tr>';
        });
        if(!(rules||[]).length)rb.innerHTML='<tr><td colspan="5" style="color:var(--text-dim);">No alert rules</td></tr>';
        const alerts=(history&&history.alerts)||[];
        $("alert-history").innerHTML=alerts.length?alerts.map(a=>'<div style="margin-bottom:6px;font-size:.85rem;">'+pill("block")+' <strong>'+esc(a.rule_name||a.rule_id||"")+'</strong> <span class="mono" style="color:var(--text-dim);">'+esc(a.fired_at||a.timestamp||"")+'</span></div>').join(""):'<div style="color:var(--text-dim);">No alert history</div>';
        setStatus("Alerts loaded");
      }catch(err){setStatus(String(err),true);}
    }

    $("evaluate-alerts-btn").addEventListener("click",async()=>{
      try{
        const result=await api("/v1/dashboard/alerts/evaluate",{method:"POST",body:JSON.stringify({last:windowIn.value})});
        $("alert-eval-json").textContent=JSON.stringify(result,null,2);
        setStatus("Alert evaluation complete ("+result.triggered_count+" triggered)");
      }catch(err){setStatus(String(err),true);}
    });

    /* ============================================================
       COMPLIANCE PAGE
       ============================================================ */
    $("gen-report-btn").addEventListener("click",async()=>{
      try{
        const report=await api("/v1/dashboard/compliance/report",{method:"POST",body:JSON.stringify({last:windowIn.value})});
        $("compliance-json").textContent=JSON.stringify(report,null,2);
        setStatus("Compliance report generated");
      }catch(err){setStatus(String(err),true);}
    });

    /* ============================================================
       GLOBAL: Refresh + Init
       ============================================================ */
    $("refresh").addEventListener("click",()=>navigate(location.hash));

    /* Boot */
    if(!location.hash||location.hash==="#"||location.hash==="#/")location.hash="#/dashboard";
    navigate(location.hash);
  })();
  </script>
</body>
</html>
"""
