#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 SafeAI Contributors
"""Bootstrap and manage the SafeAI Discord server from declarative YAML.

Discord bots cannot create a brand-new guild in the normal community-server
setup flow. This script manages an existing guild after you create it manually
in the Discord client and install your bot with the required permissions.

Supported workflows:
  - `invite-url`: print the OAuth URL for installing the bot
  - `export`: dump current guild/role/channel state to YAML
  - `plan`: show the changes required to reach the desired configuration
  - `apply`: create and update guild metadata, roles, categories, and channels

Environment variables:
  - DISCORD_BOT_TOKEN: bot token
  - DISCORD_GUILD_ID: target guild/server ID

Example:
  python scripts/manage_safeai_discord.py plan --config scripts/safeai_discord_server.yaml
  python scripts/manage_safeai_discord.py apply --config scripts/safeai_discord_server.yaml
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
import yaml

API_BASE = "https://discord.com/api/v10"

CHANNEL_TYPES: dict[str, int] = {
    "text": 0,
    "voice": 2,
    "category": 4,
    "announcement": 5,
    "stage": 13,
    "forum": 15,
    "media": 16,
}

CHANNEL_TYPE_NAMES = {value: key for key, value in CHANNEL_TYPES.items()}

PERMISSIONS: dict[str, int] = {
    "create_instant_invite": 1 << 0,
    "kick_members": 1 << 1,
    "ban_members": 1 << 2,
    "administrator": 1 << 3,
    "manage_channels": 1 << 4,
    "manage_guild": 1 << 5,
    "add_reactions": 1 << 6,
    "view_audit_log": 1 << 7,
    "priority_speaker": 1 << 8,
    "stream": 1 << 9,
    "view_channel": 1 << 10,
    "send_messages": 1 << 11,
    "send_tts_messages": 1 << 12,
    "manage_messages": 1 << 13,
    "embed_links": 1 << 14,
    "attach_files": 1 << 15,
    "read_message_history": 1 << 16,
    "mention_everyone": 1 << 17,
    "use_external_emojis": 1 << 18,
    "view_guild_insights": 1 << 19,
    "connect": 1 << 20,
    "speak": 1 << 21,
    "mute_members": 1 << 22,
    "deafen_members": 1 << 23,
    "move_members": 1 << 24,
    "use_vad": 1 << 25,
    "change_nickname": 1 << 26,
    "manage_nicknames": 1 << 27,
    "manage_roles": 1 << 28,
    "manage_webhooks": 1 << 29,
    "manage_emojis_and_stickers": 1 << 30,
    "use_application_commands": 1 << 31,
    "request_to_speak": 1 << 32,
    "manage_events": 1 << 33,
    "manage_threads": 1 << 34,
    "create_public_threads": 1 << 35,
    "create_private_threads": 1 << 36,
    "use_external_stickers": 1 << 37,
    "send_messages_in_threads": 1 << 38,
    "use_embedded_activities": 1 << 39,
    "moderate_members": 1 << 40,
    "view_creator_monetization_analytics": 1 << 41,
    "use_soundboard": 1 << 42,
    "create_guild_expressions": 1 << 43,
    "create_events": 1 << 44,
    "use_external_sounds": 1 << 45,
    "send_voice_messages": 1 << 46,
    "send_polls": 1 << 49,
    "use_external_apps": 1 << 50,
}

GUILD_FIELDS = {
    "name",
    "description",
    "verification_level",
    "default_message_notifications",
    "explicit_content_filter",
    "system_channel_id",
    "rules_channel_id",
    "public_updates_channel_id",
    "preferred_locale",
}


@dataclass
class PlannedChange:
    scope: str
    action: str
    name: str
    details: str


class DiscordAPIError(RuntimeError):
    pass


class DiscordAPI:
    def __init__(self, token: str, guild_id: str) -> None:
        self.guild_id = guild_id
        self._client = httpx.Client(
            base_url=API_BASE,
            headers={
                "Authorization": f"Bot {token}",
                "Content-Type": "application/json",
                "User-Agent": "SafeAI Discord Manager/1.0",
            },
            timeout=30.0,
        )

    def close(self) -> None:
        self._client.close()

    def _request(self, method: str, path: str, *, json_body: Any | None = None) -> Any:
        response = self._client.request(method, path, json=json_body)
        if response.status_code >= 400:
            detail = response.text.strip()
            raise DiscordAPIError(f"{method} {path} failed: {response.status_code} {detail}")
        if not response.content:
            return None
        return response.json()

    def get_guild(self) -> dict[str, Any]:
        return self._request("GET", f"/guilds/{self.guild_id}")

    def patch_guild(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/guilds/{self.guild_id}", json_body=payload)

    def list_roles(self) -> list[dict[str, Any]]:
        return self._request("GET", f"/guilds/{self.guild_id}/roles")

    def create_role(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/guilds/{self.guild_id}/roles", json_body=payload)

    def patch_role(self, role_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/guilds/{self.guild_id}/roles/{role_id}", json_body=payload)

    def reorder_roles(self, payload: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return self._request("PATCH", f"/guilds/{self.guild_id}/roles", json_body=payload)

    def list_channels(self) -> list[dict[str, Any]]:
        return self._request("GET", f"/guilds/{self.guild_id}/channels")

    def create_channel(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/guilds/{self.guild_id}/channels", json_body=payload)

    def patch_channel(self, channel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/channels/{channel_id}", json_body=payload)


def load_yaml(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Config at {path} must be a YAML mapping.")
    return raw


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Manage the SafeAI Discord guild.")
    parser.add_argument(
        "command",
        choices=["invite-url", "export", "plan", "apply"],
        help="Operation to perform.",
    )
    parser.add_argument("--config", type=Path, default=Path("scripts/safeai_discord_server.yaml"))
    parser.add_argument("--out", type=Path, default=Path("safeai-discord-export.yaml"))
    parser.add_argument("--guild-id", default=os.environ.get("DISCORD_GUILD_ID"))
    parser.add_argument("--token", default=os.environ.get("DISCORD_BOT_TOKEN"))
    parser.add_argument("--client-id", default=os.environ.get("DISCORD_CLIENT_ID"))
    parser.add_argument(
        "--permissions",
        default="manage_guild,manage_roles,manage_channels,view_channel,send_messages,read_message_history,manage_messages,moderate_members",
        help="Comma-separated bot permissions for invite-url.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Alias of plan semantics for apply.")
    return parser.parse_args()


def encode_permissions(raw: Any) -> str:
    if raw is None:
        return "0"
    if isinstance(raw, int):
        return str(raw)
    if isinstance(raw, str):
        token = raw.strip()
        if token.isdigit():
            return token
        names = [item.strip() for item in token.split(",") if item.strip()]
        return str(sum(PERMISSIONS[name] for name in names))
    if isinstance(raw, list):
        return str(sum(PERMISSIONS[str(item)] for item in raw))
    raise ValueError(f"Unsupported permissions value: {raw!r}")


def decode_permissions(raw: str | int) -> list[str]:
    value = int(raw)
    return [name for name, bit in PERMISSIONS.items() if value & bit]


def normalize_role_payload(role: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": role["name"],
        "permissions": encode_permissions(role.get("permissions", [])),
        "color": int(role.get("color", 0)),
        "hoist": bool(role.get("hoist", False)),
        "mentionable": bool(role.get("mentionable", False)),
    }
    icon = role.get("unicode_emoji")
    if icon:
        payload["unicode_emoji"] = str(icon)
    return payload


def normalize_channel_type(raw: Any) -> int:
    if isinstance(raw, int):
        return raw
    token = str(raw).strip().lower()
    if token not in CHANNEL_TYPES:
        raise ValueError(f"Unsupported channel type '{raw}'.")
    return CHANNEL_TYPES[token]


def build_role_lookup(guild_id: str, roles: list[dict[str, Any]]) -> dict[str, str]:
    lookup = {"@everyone": guild_id}
    for role in roles:
        lookup[str(role["name"])] = str(role["id"])
    return lookup


def normalize_overwrites(
    overwrites: list[dict[str, Any]] | None,
    *,
    role_lookup: dict[str, str],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for row in overwrites or []:
        target_name = str(row["target"])
        target_type = int(row.get("target_type", 0))
        target_id = row.get("target_id")
        if not target_id:
            if target_type != 0:
                raise ValueError(f"Member overwrite '{target_name}' requires target_id.")
            if target_name not in role_lookup:
                raise ValueError(f"Unknown role in permission overwrite: '{target_name}'.")
            target_id = role_lookup[target_name]
        normalized.append(
            {
                "id": str(target_id),
                "type": target_type,
                "allow": encode_permissions(row.get("allow", [])),
                "deny": encode_permissions(row.get("deny", [])),
            }
        )
    return normalized


def normalize_channel_payload(
    channel: dict[str, Any],
    *,
    category_lookup: dict[str, str],
    role_lookup: dict[str, str],
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": channel["name"],
        "type": normalize_channel_type(channel["type"]),
    }
    for field in ("topic", "nsfw", "rate_limit_per_user", "bitrate", "user_limit", "position"):
        if field in channel:
            payload[field] = channel[field]
    parent_name = channel.get("category")
    if parent_name:
        if parent_name not in category_lookup:
            raise ValueError(f"Unknown category '{parent_name}' for channel '{channel['name']}'.")
        payload["parent_id"] = category_lookup[parent_name]
    overwrites = normalize_overwrites(channel.get("permission_overwrites"), role_lookup=role_lookup)
    if overwrites:
        payload["permission_overwrites"] = overwrites
    if payload["type"] == CHANNEL_TYPES["forum"] and "available_tags" in channel:
        payload["available_tags"] = [
            {
                "name": str(tag["name"]),
                "moderated": bool(tag.get("moderated", False)),
                "emoji_name": tag.get("emoji_name"),
                "emoji_id": tag.get("emoji_id"),
            }
            for tag in channel["available_tags"]
        ]
    return payload


def summarize_guild(guild: dict[str, Any]) -> dict[str, Any]:
    return {field: guild.get(field) for field in sorted(GUILD_FIELDS)}


def export_state(api: DiscordAPI) -> dict[str, Any]:
    guild = api.get_guild()
    roles = [
        {
            "name": role["name"],
            "color": role.get("color", 0),
            "permissions": decode_permissions(role.get("permissions", "0")),
            "hoist": role.get("hoist", False),
            "mentionable": role.get("mentionable", False),
            "managed": role.get("managed", False),
        }
        for role in api.list_roles()
    ]
    channels = []
    categories: list[dict[str, Any]] = []
    by_id = {str(item["id"]): item for item in api.list_channels()}
    for channel in sorted(by_id.values(), key=lambda item: (item.get("position", 0), item["name"])):
        row = {
            "name": channel["name"],
            "type": CHANNEL_TYPE_NAMES.get(channel["type"], channel["type"]),
            "position": channel.get("position", 0),
        }
        if channel["type"] == CHANNEL_TYPES["category"]:
            categories.append(row)
            continue
        parent_id = channel.get("parent_id")
        if parent_id and parent_id in by_id:
            row["category"] = by_id[parent_id]["name"]
        if channel.get("topic"):
            row["topic"] = channel["topic"]
        if channel.get("nsfw"):
            row["nsfw"] = True
        if channel.get("rate_limit_per_user"):
            row["rate_limit_per_user"] = channel["rate_limit_per_user"]
        channels.append(row)
    return {
        "guild": summarize_guild(guild),
        "roles": roles,
        "categories": categories,
        "channels": channels,
    }


def plan_changes(api: DiscordAPI, desired: dict[str, Any]) -> list[PlannedChange]:
    guild = api.get_guild()
    roles = api.list_roles()
    channels = api.list_channels()
    role_by_name = {str(item["name"]): item for item in roles}
    category_by_name = {
        str(item["name"]): item for item in channels if int(item["type"]) == CHANNEL_TYPES["category"]
    }
    channel_by_key = {(str(item["name"]), int(item["type"])): item for item in channels}

    planned: list[PlannedChange] = []

    desired_guild = desired.get("guild", {})
    if desired_guild:
        delta = {}
        for key in GUILD_FIELDS:
            if key in desired_guild and guild.get(key) != desired_guild[key]:
                delta[key] = (guild.get(key), desired_guild[key])
        if delta:
            planned.append("guild" and PlannedChange("guild", "update", guild["name"], json.dumps(delta)))

    for role in desired.get("roles", []):
        existing = role_by_name.get(str(role["name"]))
        payload = normalize_role_payload(role)
        if existing is None:
            planned.append(PlannedChange("role", "create", role["name"], json.dumps(payload)))
            continue
        current = normalize_role_payload(existing)
        if current != payload:
            planned.append(PlannedChange("role", "update", role["name"], json.dumps({"from": current, "to": payload})))

    desired_categories = desired.get("categories", [])
    for category in desired_categories:
        existing = category_by_name.get(str(category["name"]))
        payload = {
            "name": category["name"],
            "type": CHANNEL_TYPES["category"],
            "position": int(category.get("position", 0)),
        }
        if existing is None:
            planned.append(PlannedChange("category", "create", category["name"], json.dumps(payload)))
            continue
        current = {
            "name": existing["name"],
            "type": int(existing["type"]),
            "position": int(existing.get("position", 0)),
        }
        if current != payload:
            planned.append(
                PlannedChange("category", "update", category["name"], json.dumps({"from": current, "to": payload}))
            )

    role_lookup = build_role_lookup(api.guild_id, roles)
    for role in desired.get("roles", []):
        role_lookup.setdefault(str(role["name"]), f"planned:{role['name']}")
    category_lookup = {
        str(item["name"]): str(item["id"])
        for item in channels
        if int(item["type"]) == CHANNEL_TYPES["category"]
    }
    for category in desired_categories:
        category_lookup.setdefault(str(category["name"]), f"planned:{category['name']}")
    for channel in desired.get("channels", []):
        key = (str(channel["name"]), normalize_channel_type(channel["type"]))
        existing = channel_by_key.get(key)
        payload = normalize_channel_payload(channel, category_lookup=category_lookup, role_lookup=role_lookup)
        if existing is None:
            planned.append(PlannedChange("channel", "create", channel["name"], json.dumps(payload)))
            continue
        current = {
            "name": existing["name"],
            "type": int(existing["type"]),
            "topic": existing.get("topic"),
            "nsfw": existing.get("nsfw", False),
            "rate_limit_per_user": existing.get("rate_limit_per_user", 0),
            "parent_id": existing.get("parent_id"),
            "position": existing.get("position", 0),
        }
        expected = {
            "name": payload["name"],
            "type": payload["type"],
            "topic": payload.get("topic"),
            "nsfw": payload.get("nsfw", False),
            "rate_limit_per_user": payload.get("rate_limit_per_user", 0),
            "parent_id": payload.get("parent_id"),
            "position": payload.get("position", existing.get("position", 0)),
        }
        if current != expected:
            planned.append(
                PlannedChange("channel", "update", channel["name"], json.dumps({"from": current, "to": expected}))
            )

    return planned


def apply_changes(api: DiscordAPI, desired: dict[str, Any]) -> list[PlannedChange]:
    changes: list[PlannedChange] = []

    desired_guild = desired.get("guild", {})
    if desired_guild:
        payload = {key: desired_guild[key] for key in GUILD_FIELDS if key in desired_guild}
        if payload:
            api.patch_guild(payload)
            changes.append(PlannedChange("guild", "update", desired_guild.get("name", api.guild_id), json.dumps(payload)))

    roles = api.list_roles()
    role_by_name = {str(item["name"]): item for item in roles}
    for role in desired.get("roles", []):
        payload = normalize_role_payload(role)
        existing = role_by_name.get(str(role["name"]))
        if existing is None:
            created = api.create_role(payload)
            role_by_name[str(created["name"])] = created
            changes.append(PlannedChange("role", "create", role["name"], json.dumps(payload)))
        else:
            api.patch_role(str(existing["id"]), payload)
            changes.append(PlannedChange("role", "update", role["name"], json.dumps(payload)))

    roles = api.list_roles()
    role_lookup = build_role_lookup(api.guild_id, roles)

    channels = api.list_channels()
    category_by_name = {
        str(item["name"]): item for item in channels if int(item["type"]) == CHANNEL_TYPES["category"]
    }
    for category in desired.get("categories", []):
        payload = {
            "name": category["name"],
            "type": CHANNEL_TYPES["category"],
            "position": int(category.get("position", 0)),
        }
        existing = category_by_name.get(str(category["name"]))
        if existing is None:
            created = api.create_channel(payload)
            category_by_name[str(created["name"])] = created
            changes.append(PlannedChange("category", "create", category["name"], json.dumps(payload)))
        else:
            api.patch_channel(str(existing["id"]), payload)
            changes.append(PlannedChange("category", "update", category["name"], json.dumps(payload)))

    channels = api.list_channels()
    category_lookup = {
        str(item["name"]): str(item["id"])
        for item in channels
        if int(item["type"]) == CHANNEL_TYPES["category"]
    }
    channel_by_key = {(str(item["name"]), int(item["type"])): item for item in channels}
    for channel in desired.get("channels", []):
        payload = normalize_channel_payload(channel, category_lookup=category_lookup, role_lookup=role_lookup)
        key = (str(channel["name"]), payload["type"])
        existing = channel_by_key.get(key)
        if existing is None:
            created = api.create_channel(payload)
            channel_by_key[(str(created["name"]), int(created["type"]))] = created
            changes.append(PlannedChange("channel", "create", channel["name"], json.dumps(payload)))
        else:
            api.patch_channel(str(existing["id"]), payload)
            changes.append(PlannedChange("channel", "update", channel["name"], json.dumps(payload)))

    return changes


def print_changes(changes: list[PlannedChange]) -> None:
    if not changes:
        print("No changes required.")
        return
    for change in changes:
        print(f"[{change.scope}] {change.action}: {change.name}")
        if change.details:
            print(f"  {change.details}")


def build_invite_url(client_id: str, permissions: str) -> str:
    query = urlencode(
        {
            "client_id": client_id,
            "permissions": encode_permissions(permissions),
            "scope": "bot applications.commands",
        }
    )
    return f"https://discord.com/oauth2/authorize?{query}"


def require_runtime_args(args: argparse.Namespace) -> tuple[str, str]:
    if not args.token:
        raise SystemExit("Missing bot token. Set DISCORD_BOT_TOKEN or pass --token.")
    if not args.guild_id:
        raise SystemExit("Missing guild ID. Set DISCORD_GUILD_ID or pass --guild-id.")
    return args.token, args.guild_id


def main() -> int:
    args = parse_args()

    if args.command == "invite-url":
        if not args.client_id:
            raise SystemExit("Missing client ID. Set DISCORD_CLIENT_ID or pass --client-id.")
        print(build_invite_url(args.client_id, args.permissions))
        return 0

    token, guild_id = require_runtime_args(args)
    api = DiscordAPI(token=token, guild_id=guild_id)
    try:
        if args.command == "export":
            state = export_state(api)
            args.out.write_text(yaml.safe_dump(state, sort_keys=False), encoding="utf-8")
            print(f"Wrote {args.out}")
            return 0

        desired = load_yaml(args.config)

        if args.command == "plan" or args.dry_run:
            print_changes(plan_changes(api, desired))
            return 0

        if args.command == "apply":
            changes = apply_changes(api, desired)
            print_changes(changes)
            return 0

        raise SystemExit(f"Unsupported command: {args.command}")
    finally:
        api.close()


if __name__ == "__main__":
    sys.exit(main())
