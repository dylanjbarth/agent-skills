#!/usr/bin/env python3
"""
Probe plan usage headroom for Cursor, Codex, and Claude Code.

Read-only: loads local OAuth/session material and calls vendor usage endpoints.
Inspired by aistat (MIT) and cursor-usage (MIT); see references/sources.md.

Stdout: normalized JSON. Diagnostics go to stderr.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VERSION = "1.1.0"
CLAUDE_UA = "claude-code/1.0.0"
CURSOR_UA = "load-balance-usage/%s" % VERSION
TIMEOUT = 30

LimitEntry = Dict[str, Any]


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _http_json(
    url: str,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    body: Optional[dict] = None,
    cookie: Optional[str] = None,
) -> Tuple[Optional[dict], Optional[str]]:
    hdrs = {"Accept": "application/json", "User-Agent": CURSOR_UA}
    if headers:
        hdrs.update(headers)
    if cookie:
        hdrs["Cookie"] = cookie
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        snippet = exc.read().decode("utf-8", "ignore")[:300]
        return None, "HTTP %s: %s" % (exc.code, snippet)
    except urllib.error.URLError as exc:
        return None, str(exc.reason)
    except Exception as exc:  # noqa: BLE001 — surface probe failures as agent errors
        return None, str(exc)
    if not raw:
        return {}, None
    try:
        return json.loads(raw), None
    except json.JSONDecodeError as exc:
        return None, "invalid JSON: %s" % exc


def _jwt_claims(token: str) -> dict:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        return {}


def _cookie_id(claims: dict) -> Optional[str]:
    sub = claims.get("sub")
    if not sub:
        return None
    return str(sub).split("|")[-1]


def _parse_reset_iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            ts = int(value)
            if ts > 1_000_000_000_000:
                ts //= 1000
            return datetime.fromtimestamp(ts, tz=timezone.utc).replace(microsecond=0).isoformat()
        except (TypeError, ValueError, OSError):
            return None
    s = str(value).strip()
    if not s:
        return None
    if s.isdigit():
        return _parse_reset_iso(int(s))
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).replace(
            microsecond=0
        ).isoformat()
    except (TypeError, ValueError):
        return None


def _optional_float(d: dict, key: str) -> Optional[float]:
    if key not in d:
        return None
    try:
        v = d[key]
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _scoped_window_key(display_name: str) -> str:
    slug: List[str] = []
    pending_sep = False
    for ch in display_name.lower():
        if ("a" <= ch <= "z") or ("0" <= ch <= "9"):
            if pending_sep and slug:
                slug.append("_")
            slug.append(ch)
            pending_sep = False
        else:
            pending_sep = True
    if not slug:
        return ""
    return "seven_day_" + "".join(slug)


def _codex_window_label(seconds: int) -> str:
    buckets = [(18000, "five_hour"), (604800, "seven_day"), (2592000, "thirty_day")]
    for center, label in buckets:
        lo = center - center // 20
        hi = center + center // 20
        if lo <= seconds <= hi:
            return label
    return "window_%ds" % seconds


def _limit_entry(
    key: str,
    label: str,
    used_percent: float,
    resets_at: Optional[str],
    **extra: Any,
) -> LimitEntry:
    entry: LimitEntry = {
        "key": key,
        "label": label,
        "used_percent": used_percent,
        "resets_at": resets_at,
    }
    for k, v in extra.items():
        if v is not None:
            entry[k] = v
    return entry


def _windows_from_limits(limits: List[LimitEntry]) -> Dict[str, Dict[str, Any]]:
    windows: Dict[str, Dict[str, Any]] = {}
    for item in limits:
        win: Dict[str, Any] = {"used_percent": item["used_percent"]}
        if item.get("resets_at"):
            win["resets_at"] = item["resets_at"]
        if item.get("label"):
            win["label"] = item["label"]
        for field in ("kind", "group", "severity", "active", "model", "source"):
            if item.get(field) is not None:
                win[field] = item[field]
        windows[item["key"]] = win
    return windows


def _finalize_agent(agent: dict, limits: List[LimitEntry], primary_key: Optional[str]) -> dict:
    if not limits:
        return agent
    agent["limits"] = limits
    agent["windows"] = _windows_from_limits(limits)
    agent["status"] = "ok"
    agent["error"] = None
    if primary_key and any(item["key"] == primary_key for item in limits):
        primary = next(item for item in limits if item["key"] == primary_key)
    else:
        primary = limits[0]
    agent["primary_window"] = primary["key"]
    agent["used_percent"] = primary["used_percent"]
    agent["resets_at"] = primary.get("resets_at")
    return agent


def _ranking_used(agent: dict) -> Optional[float]:
    if agent.get("status") != "ok":
        return None
    values: List[float] = []
    for item in agent.get("limits") or []:
        if item.get("used_percent") is not None:
            values.append(float(item["used_percent"]))
    if not values:
        windows = agent.get("windows") or {}
        for win in windows.values():
            if isinstance(win, dict) and win.get("used_percent") is not None:
                values.append(float(win["used_percent"]))
    return min(values) if values else None


# --- Claude -----------------------------------------------------------------

def _read_claude_credential() -> Tuple[Optional[str], Optional[str]]:
    home = Path.home()
    cred_path = home / ".claude" / ".credentials.json"
    if cred_path.is_file():
        try:
            data = json.loads(cred_path.read_text(encoding="utf-8"))
            token = (data.get("claudeAiOauth") or {}).get("accessToken")
            if token:
                return token, None
        except (OSError, json.JSONDecodeError) as exc:
            return None, "claude credentials unreadable: %s" % exc

    if sys.platform == "darwin":
        try:
            out = subprocess.run(
                ["security", "find-generic-password", "-s", "Claude Code-credentials", "-w"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if out.returncode == 0 and out.stdout.strip():
                data = json.loads(out.stdout.strip())
                token = (data.get("claudeAiOauth") or {}).get("accessToken")
                if token:
                    return token, None
            if out.returncode == 44:
                return None, "not logged in — run `claude /login`"
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            return None, "claude keychain read failed: %s" % exc

    return None, "not logged in — run `claude /login`"


def _claude_top_level_label(key: str) -> str:
    labels = {
        "five_hour": "5-hour",
        "seven_day": "7-day all models",
        "seven_day_sonnet": "7-day Sonnet",
        "seven_day_opus": "7-day Opus",
        "seven_day_cowork": "7-day Cowork",
        "seven_day_omelette": "7-day Omelette",
        "seven_day_oauth_apps": "7-day OAuth apps",
    }
    if key in labels:
        return labels[key]
    if key.startswith("seven_day_"):
        return "7-day %s" % key.replace("seven_day_", "").replace("_", " ")
    return key.replace("_", " ")


def _parse_claude_limits(payload: dict) -> List[LimitEntry]:
    limits: List[LimitEntry] = []
    seen: set[str] = set()

    for key, win in payload.items():
        if not isinstance(win, dict):
            continue
        used = _optional_float(win, "utilization")
        if used is None:
            continue
        reset = _parse_reset_iso(win.get("resets_at"))
        if not reset:
            continue
        limits.append(
            _limit_entry(
                key,
                _claude_top_level_label(key),
                used,
                reset,
                kind="top_level",
                source="oauth_usage",
            )
        )
        seen.add(key)

    for raw in payload.get("limits") or []:
        if not isinstance(raw, dict):
            continue
        used = _optional_float(raw, "percent")
        if used is None:
            continue
        reset = _parse_reset_iso(raw.get("resets_at"))
        if not reset:
            continue
        kind = raw.get("kind") or "limit"
        group = raw.get("group")
        severity = raw.get("severity")
        active = raw.get("is_active")

        key: Optional[str] = None
        label: Optional[str] = None
        model_name: Optional[str] = None

        if kind == "weekly_scoped":
            scope = raw.get("scope") or {}
            model = scope.get("model") if isinstance(scope, dict) else None
            display = model.get("display_name") if isinstance(model, dict) else None
            if display:
                model_name = display
                slug = _scoped_window_key(display)
                if slug:
                    key = slug
                    label = "7-day %s" % display
        elif kind == "session":
            key = "session"
            label = "Session (5h)"
        elif kind == "weekly_all":
            key = "weekly_all"
            label = "7-day all models"
        else:
            key = re.sub(r"[^a-z0-9]+", "_", str(kind).lower()).strip("_") or "limit"
            label = str(kind).replace("_", " ")

        if not key or key in seen:
            continue

        if kind == "session" and "five_hour" in seen:
            continue
        if kind == "weekly_all" and "seven_day" in seen:
            continue

        limits.append(
            _limit_entry(
                key,
                label or key,
                used,
                reset,
                kind=kind,
                group=group,
                severity=severity,
                active=active,
                model=model_name,
                source="limits_array",
            )
        )
        seen.add(key)

    order = {
        "five_hour": 0,
        "session": 1,
        "seven_day": 2,
        "weekly_all": 3,
    }
    limits.sort(key=lambda item: (order.get(item["key"], 50), item["key"]))
    return limits


def _probe_claude() -> dict:
    agent = {
        "name": "claude",
        "auth": "missing",
        "primary_window": None,
        "used_percent": None,
        "resets_at": None,
        "status": "unknown",
        "error": None,
        "limits": [],
        "windows": {},
    }
    token, err = _read_claude_credential()
    if not token:
        agent["error"] = err
        return agent
    agent["auth"] = "ok"
    headers = {
        "Authorization": "Bearer %s" % token,
        "Anthropic-Beta": "oauth-2025-04-20",
        "User-Agent": CLAUDE_UA,
    }
    payload, err = _http_json(
        "https://api.anthropic.com/api/oauth/usage",
        headers=headers,
    )
    if err:
        agent["error"] = err
        return agent

    limits = _parse_claude_limits(payload or {})
    if not limits:
        agent["error"] = "usage response missing recognizable limit windows"
        return agent

    primary = "five_hour" if any(item["key"] == "five_hour" for item in limits) else None
    return _finalize_agent(agent, limits, primary)


# --- Codex ------------------------------------------------------------------

def _read_codex_token() -> Tuple[Optional[str], Optional[str]]:
    path = Path.home() / ".codex" / "auth.json"
    if not path.is_file():
        return None, "not logged in — run `codex login`"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        token = (data.get("tokens") or {}).get("access_token")
        if token:
            return token, None
        return None, "codex auth.json missing access_token"
    except (OSError, json.JSONDecodeError) as exc:
        return None, "codex auth.json unreadable: %s" % exc


def _codex_window_label_human(label: str) -> str:
    return {
        "five_hour": "5-hour",
        "seven_day": "7-day",
        "thirty_day": "30-day",
    }.get(label, label.replace("_", " "))


def _parse_codex_window_obj(
    win: dict,
    key_prefix: str,
    source: str,
) -> Optional[LimitEntry]:
    used = _optional_float(win, "used_percent")
    reset_at = win.get("reset_at")
    if used is None or not reset_at:
        return None
    window_seconds = int(win.get("limit_window_seconds") or 0)
    window_key = _codex_window_label(window_seconds)
    key = "%s_%s" % (key_prefix, window_key) if key_prefix else window_key
    label = "%s %s" % (key_prefix.replace("_", " "), _codex_window_label_human(window_key))
    if not key_prefix:
        label = _codex_window_label_human(window_key)
    elif key_prefix == "code_review":
        label = "Code review %s" % _codex_window_label_human(window_key)
    return _limit_entry(
        key,
        label.strip(),
        used,
        _parse_reset_iso(reset_at),
        kind="rate_limit",
        source=source,
        window_seconds=window_seconds,
    )


def _parse_codex_limits(payload: dict) -> List[LimitEntry]:
    limits: List[LimitEntry] = []
    seen: set[str] = set()

    rate = payload.get("rate_limit")
    if isinstance(rate, dict):
        for slot, prefix in (("primary_window", ""), ("secondary_window", "")):
            win = rate.get(slot)
            if not isinstance(win, dict):
                continue
            entry = _parse_codex_window_obj(win, prefix, "rate_limit.%s" % slot)
            if entry and entry["key"] not in seen:
                limits.append(entry)
                seen.add(entry["key"])

    review = payload.get("code_review_rate_limit")
    if isinstance(review, dict):
        entry = _parse_codex_window_obj(review, "code_review", "code_review_rate_limit")
        if entry and entry["key"] not in seen:
            limits.append(entry)
            seen.add(entry["key"])

    additional = payload.get("additional_rate_limits")
    if isinstance(additional, list):
        for idx, item in enumerate(additional):
            if not isinstance(item, dict):
                continue
            name = str(item.get("limit_name") or item.get("limit_id") or "extra_%d" % idx)
            slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "extra_%d" % idx
            for slot in ("primary_window", "secondary_window"):
                win = item.get(slot)
                if not isinstance(win, dict):
                    continue
                entry = _parse_codex_window_obj(win, slug, "additional_rate_limits")
                if entry and entry["key"] not in seen:
                    entry["label"] = "%s (%s)" % (name, entry["label"])
                    limits.append(entry)
                    seen.add(entry["key"])

    order = {"five_hour": 0, "seven_day": 1, "thirty_day": 2}
    limits.sort(
        key=lambda item: (
            0 if item["key"].startswith("code_review") else 1,
            order.get(item["key"].split("_")[-1] if "_" in item["key"] else item["key"], 50),
            item["key"],
        )
    )
    return limits


def _probe_codex() -> dict:
    agent = {
        "name": "codex",
        "auth": "missing",
        "primary_window": None,
        "used_percent": None,
        "resets_at": None,
        "status": "unknown",
        "error": None,
        "limits": [],
        "windows": {},
    }
    token, err = _read_codex_token()
    if not token:
        agent["error"] = err
        return agent
    agent["auth"] = "ok"
    payload, err = _http_json(
        "https://chatgpt.com/backend-api/wham/usage",
        headers={"Authorization": "Bearer %s" % token},
    )
    if err:
        agent["error"] = err
        return agent

    limits = _parse_codex_limits(payload or {})
    if not limits:
        agent["error"] = "codex usage windows empty or inactive"
        return agent

    primary = None
    for item in limits:
        if item["key"] == "five_hour" or item["key"].endswith("_five_hour"):
            primary = item["key"]
            break
    if primary is None:
        primary = limits[0]["key"]
    return _finalize_agent(agent, limits, primary)


# --- Cursor -----------------------------------------------------------------

def _cursor_state_db_paths() -> List[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    elif sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
    paths: List[Path] = []
    for app in ("Cursor", "Cursor Nightly"):
        paths.append(base / app / "User" / "globalStorage" / "state.vscdb")
    return paths


def _from_cursor_state_db() -> Optional[str]:
    for path in _cursor_state_db_paths():
        if not path.is_file():
            continue
        try:
            con = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
            try:
                row = con.execute(
                    "SELECT value FROM ItemTable WHERE key = ?",
                    ("cursorAuth/accessToken",),
                ).fetchone()
            finally:
                con.close()
            if not row or not row[0]:
                continue
            value = row[0]
            if isinstance(value, bytes):
                value = value.decode("utf-8", "ignore")
            return value.strip().strip('"')
        except sqlite3.Error:
            continue
    return None


def _from_macos_keychain_cursor() -> Optional[str]:
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-s", "cursor-access-token", "-w"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None


def _resolve_cursor_cookie() -> Tuple[Optional[str], Optional[str]]:
    env = os.environ.get("CURSOR_SESSION_TOKEN")
    if env:
        env = env.strip().replace("%3A%3A", "::")
        if "::" in env:
            return env, None
        cid = _cookie_id(_jwt_claims(env))
        if cid:
            return "%s::%s" % (cid, env), None

    for token in (_from_macos_keychain_cursor(), _from_cursor_state_db()):
        if not token:
            continue
        token = token.strip().replace("%3A%3A", "::")
        if "::" in token:
            return token, None
        claims = _jwt_claims(token)
        if claims.get("type") == "api_key_token":
            continue
        cid = _cookie_id(claims)
        if cid:
            return "%s::%s" % (cid, token), None

    return None, (
        "no web session — sign in to Cursor app or set CURSOR_SESSION_TOKEN "
        "(Agent API keys cannot read usage)"
    )


def _parse_cursor_limits(payload: dict) -> Tuple[List[LimitEntry], Optional[str]]:
    if not payload or not isinstance(payload, dict):
        return [], None

    plan = payload.get("planUsage") or (payload.get("individualUsage") or {}).get("plan") or {}
    if not isinstance(plan, dict):
        plan = {}

    resets_at = _parse_reset_iso(payload.get("billingCycleEnd"))
    limits: List[LimitEntry] = []

    auto_pct = _optional_float(plan, "autoPercentUsed")
    if auto_pct is not None:
        limits.append(
            _limit_entry(
                "composer_auto",
                "Composer / Auto",
                auto_pct,
                resets_at,
                kind="cycle_bucket",
                source="planUsage",
            )
        )

    api_pct = _optional_float(plan, "apiPercentUsed")
    if api_pct is not None:
        limits.append(
            _limit_entry(
                "other_models",
                "Other models",
                api_pct,
                resets_at,
                kind="cycle_bucket",
                source="planUsage",
            )
        )

    included_used = _optional_float(plan, "used") or _optional_float(plan, "totalSpend")
    included_limit = _optional_float(plan, "limit")
    if included_limit is not None and included_used is not None and included_limit > 0:
        limits.append(
            _limit_entry(
                "included_spend",
                "Included spend",
                min(100.0, (included_used / included_limit) * 100.0),
                resets_at,
                kind="included_spend",
                source="planUsage",
            )
        )

    primary_key: Optional[str] = None
    if limits:
        tightest = max(limits, key=lambda item: item["used_percent"])
        primary_key = tightest["key"]

    return limits, primary_key


def _probe_cursor() -> dict:
    agent = {
        "name": "cursor",
        "auth": "missing",
        "primary_window": None,
        "used_percent": None,
        "resets_at": None,
        "status": "unknown",
        "error": None,
        "limits": [],
        "windows": {},
    }
    cookie_value, err = _resolve_cursor_cookie()
    if not cookie_value:
        agent["error"] = err
        return agent
    agent["auth"] = "ok"
    cookie = "WorkosCursorSessionToken=" + cookie_value.replace("::", "%3A%3A")
    headers = {"Origin": "https://cursor.com", "User-Agent": CURSOR_UA}
    payload, err = _http_json(
        "https://cursor.com/api/dashboard/get-current-period-usage",
        method="POST",
        headers=headers,
        body={},
        cookie=cookie,
    )
    if err:
        payload, err2 = _http_json(
            "https://cursor.com/api/usage-summary",
            headers=headers,
            cookie=cookie,
        )
        if err2:
            agent["error"] = err
            return agent

    limits, primary_key = _parse_cursor_limits(payload or {})
    if not limits:
        agent["error"] = "cursor usage response missing cycle limit percentages"
        return agent

    return _finalize_agent(agent, limits, primary_key)


# --- Aggregate ---------------------------------------------------------------

def _pick_recommended(agents: List[dict]) -> Optional[str]:
    ranked: List[Tuple[str, float]] = []
    for agent in agents:
        score = _ranking_used(agent)
        if score is not None:
            ranked.append((agent["name"], score))
    if not ranked:
        return None
    ranked.sort(key=lambda item: item[1])
    return ranked[0][0]


def probe_all() -> dict:
    agents = [_probe_cursor(), _probe_codex(), _probe_claude()]
    return {
        "checked_at": _now_iso(),
        "agents": agents,
        "recommended": _pick_recommended(agents),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Probe Cursor/Codex/Claude usage headroom")
    parser.add_argument("--json", action="store_true", help="Print JSON (default)")
    parser.add_argument("--agent", choices=["cursor", "codex", "claude"], help="Probe one agent")
    args = parser.parse_args(argv)

    if args.agent:
        probes = {
            "cursor": _probe_cursor,
            "codex": _probe_codex,
            "claude": _probe_claude,
        }
        result = {
            "checked_at": _now_iso(),
            "agents": [probes[args.agent]()],
            "recommended": None,
        }
        score = _ranking_used(result["agents"][0])
        if score is not None:
            result["recommended"] = args.agent
    else:
        result = probe_all()

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
