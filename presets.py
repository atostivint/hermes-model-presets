"""Pure policy logic for hermes-model-presets.

The state file lives in the plugin's own data root, never in the install tree.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any
from uuid import uuid4

STATE_FILE = "presets.json"
PRESET_ACTION = "preset.activate"
MAX_GRANT_MINUTES = 1440
FALLBACK_DEFAULT_PRESET = "opencode"

logger = logging.getLogger(__name__)

DEFAULT_PRESETS: dict[str, dict[str, Any]] = {
    "gratuit": {
        "description": "Toujours actif : tous les modèles gratuits OpenCode GoFree, y compris les nouveaux (joker *-free)",
        "default": "opencode-go/hy4-flash-free",
        "allow": ["opencode/*-free", "opencode-go/*-free"],
        "instructions": [
            "Modèles OpenCodeGo gratuits utilisés tous les jours : hy4-flash et deepseek-v4.1-flash.",
            "Si une tâche personnelle doit rester locale, demande à l'utilisateur d'activer le preset local.",
        ],
        "deny_reason": "Preset gratuit (toujours actif) : seuls les modèles gratuits (ids se terminant par -free) sont autorisés.",
    },
    "opencode": {
        "description": "HY4 Flash et DeepSeek 4.1 Flash payants sur OpenCodeGo — modèles quotidiens",
        "default": "opencode-go/hy4-flash",
        "allow": ["opencode-go/hy4-flash", "opencode-go/deepseek-v4.1-flash"],
        "instructions": [
            "Modèles OpenCodeGo payants utilisés tous les jours : hy4-flash et deepseek-v4.1-flash.",
            "Pour une tâche personnelle qui doit rester locale, demande l'activation du preset local.",
        ],
        "deny_reason": "Preset opencode : seuls HY4 Flash et DeepSeek 4.1 Flash (OpenCodeGo) sont autorisés.",
    },
    "pro": {
        "description": "Tous les modèles OpenCodeGo Pro/expérimentaux, à activer temporairement",
        "default": "opencode-go/glm-5.3-flash",
        "allow": [
            "opencode-go/deepseek-v4-pro", "opencode-go/deepseek-v4.1-flash",
            "opencode-go/gemini-4-argon", "opencode-go/glm-5.3", "opencode-go/glm-5.3-flash",
            "opencode-go/glm-5.4", "opencode-go/gpt-5.6-luna", "opencode-go/gpt-6-luna",
            "opencode-go/hy3", "opencode-go/hy4", "opencode-go/hy4-flash", "opencode-go/hy4-preview",
            "opencode-go/kimi-k3", "opencode-go/kimi-k3.1-pro", "opencode-go/longcat-2.5",
            "opencode-go/mimo-v2.6-flash", "opencode-go/mimo-v2.6-pro", "opencode-go/minimax-m3",
            "opencode-go/minimax-m3.1-flash", "opencode-go/minimax-m4", "opencode-go/qwen3.7-plus",
            "opencode-go/qwen3.8-flash", "opencode-go/qwen3.8-max", "opencode-go/step-5",
            "opencode-go/claude-haiku-5-5", "openai/gpt-5.5-pro",
        ],
        "instructions": ["Professional models are only allowed when the user activates this preset."],
        "deny_reason": "Ce modèle ne fait pas partie des presets actifs.",
    },
    "pro-opencode": {
        "description": "Modèles Pro payants d'OpenCodeGo, à activer temporairement",
        "default": "opencode-go/deepseek-v4-pro",
        "allow": [
            "opencode-go/deepseek-v4-pro", "opencode-go/kimi-k3.1-pro",
            "opencode-go/mimo-v2.6-pro", "opencode-go/glm-5.3-flash",
        ],
        "instructions": [
            "Modèles Pro OpenCodeGo, plus chers : ne les utilise que pendant la fenêtre d'activation temporaire.",
            "L'agent en cours peut terminer après expiration ; aucun nouvel agent avec ces modèles.",
        ],
        "deny_reason": "Preset pro-opencode : activation temporaire requise pour utiliser ces modèles payants.",
    },
    "pro-mistral": {
        "description": "Modèles Pro via ACP, à activer temporairement",
        "default": "acp-vibe/mistral-large-4-0",
        "allow": ["acp-vibe/mistral-large-4-0", "acp-vibe/zai-glm-5-3"],
        "instructions": [
            "Mistral Large et GLM 5.3 via ACP uniquement, pas l'API Mistral directe.",
            "Ne lance pas de nouvel agent Pro après l'expiration de l'activation temporaire.",
        ],
        "deny_reason": "Preset pro-mistral : activation temporaire requise pour utiliser ces modèles ACP Pro.",
    },
    "local": {
        "description": "Modèles locaux uniquement, aucun modèle distant ; un seul modèle à la fois",
        "default": "bazzite/gpt-oss-20b-MXFP4",
        "allow": [
            "bazzite/gpt-oss-20b-MXFP4", "bazzite/OpenAI-20B-NEOPlus-Uncensored-IQ4_NL",
            "bazzite/Nanbeige4.2-3B-Q4_K_M", "bazzite/TwIL-8B-Q4_K_M-balanced",
            "bazzite/Inkling-2-Mini-UD-Q3_K_XL", "ollama/qwen3-coder:30b",
        ],
        "instructions": [
            "Aucun modèle distant : les données restent sur la machine.",
            "Un seul modèle local à la fois : ne lance pas deux inférences en parallèle.",
        ],
        "deny_reason": "Le preset local n'autorise aucun modèle distant.",
    },
    "mistral": {
        "description": "Modèles Mistral et compagnie via ACP uniquement, pas l'API Mistral",
        "default": "acp-vibe/deepseek-v4-1-flash-1017",
        "allow": [
            "acp-vibe/deepseek-v4-1-flash-1017", "acp-vibe/mistral-large-4-0",
            "acp-vibe/zai-glm-5-3", "acp-vibe/zai-glm-5-3-flash",
        ],
        "instructions": [
            "Utilise les modèles via ACP (acp-vibe), pas l'API Mistral directe.",
            "DeepSeek 4.1 Flash ACP est le modèle par défaut de ce preset.",
        ],
        "deny_reason": "Preset mistral : seuls les modèles ACP (acp-vibe) sont autorisés.",
    },
}


def default_state() -> dict[str, Any]:
    return {
        "default_preset": "opencode",
        "presets": {name: dict(value) for name, value in DEFAULT_PRESETS.items()},
        "sessions": {},
        "projects": {},
        "requests": {},
    }


def load_state(data_dir: Path | str) -> dict[str, Any]:
    path = Path(data_dir) / STATE_FILE
    if not path.exists():
        state = default_state()
        save_state(data_dir, state)
        return state
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default_state()
    state = default_state()
    if isinstance(data.get("presets"), dict):
        # Merge persisted presets over the shipped defaults: new built-in
        # presets appear on upgrades, while persisted customisations and
        # custom presets are kept as-is.
        for name, preset in data["presets"].items():
            state["presets"][name] = preset
    if isinstance(data.get("default_preset"), str):
        state["default_preset"] = data["default_preset"]
    if isinstance(data.get("sessions"), dict):
        state["sessions"] = data["sessions"]
    if isinstance(data.get("projects"), dict):
        state["projects"] = data["projects"]
    if isinstance(data.get("requests"), dict):
        state["requests"] = data["requests"]
    if state["default_preset"] not in state["presets"]:
        missing = state["default_preset"]
        fallback = (
            FALLBACK_DEFAULT_PRESET
            if FALLBACK_DEFAULT_PRESET in state["presets"]
            else next(iter(state["presets"]), "")
        )
        logger.warning(
            "default_preset %r is missing from presets; falling back to %r",
            missing,
            fallback,
        )
        state["default_preset"] = fallback
    return state


def save_state(data_dir: Path | str, state: dict[str, Any]) -> None:
    path = Path(data_dir) / STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_expiry(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (TypeError, ValueError):
        return None


def _temporary_names(state: dict[str, Any], override: dict[str, Any] | None, now: datetime) -> list[str]:
    if not override:
        return []
    names = []
    for name, raw_expiry in (override.get("temporary") or {}).items():
        expiry = _parse_expiry(raw_expiry)
        if name in state["presets"] and expiry is not None and expiry > now:
            names.append(name)
    return names


def grant(data_dir: Path | str, scope: str, key: str, name: str, minutes: int) -> dict[str, Any]:
    """Time-limited grant for one preset (Oracle's original mechanism)."""
    minutes = int(minutes)
    if minutes <= 0 or minutes > MAX_GRANT_MINUTES:
        raise ValueError("Grant duration must be between 1 and 1440 minutes")
    state = load_state(data_dir)
    if name not in state["presets"]:
        raise ValueError("Unknown preset: " + name)
    bucket = state["sessions"] if scope == "session" else state["projects"]
    override = dict(bucket.get(key) or {})
    if not override.get("presets"):
        override["presets"] = [state.get("default_preset", "opencode")]
    override["enabled"] = True
    temporary = dict(override.get("temporary") or {})
    temporary[name] = (_now() + timedelta(minutes=minutes)).isoformat()
    override["temporary"] = temporary
    bucket[key] = override
    save_state(data_dir, state)
    return resolve(data_dir, key if scope == "session" else "", key if scope == "project" else "")


def revoke(data_dir: Path | str, scope: str, key: str, name: str | None = None) -> dict[str, Any]:
    state = load_state(data_dir)
    bucket = state["sessions"] if scope == "session" else state["projects"]
    override = bucket.get(key)
    if override is None:
        return resolve(data_dir, key if scope == "session" else "", key if scope == "project" else "")
    temporary = dict(override.get("temporary") or {})
    if name is None:
        temporary.clear()
    else:
        temporary.pop(name, None)
    if temporary:
        override["temporary"] = temporary
    else:
        override.pop("temporary", None)
    bucket[key] = override
    save_state(data_dir, state)
    return resolve(data_dir, key if scope == "session" else "", key if scope == "project" else "")


def model_key(model: str) -> str:
    text = str(model or "").strip().lower()
    for sep in ("/", ":"):
        if sep in text:
            text = text.split(sep)[-1]
    return text


def matches(pattern: str, model: str) -> bool:
    """`*` and `?` are wildcards; a short name still matches the model's suffix."""
    wanted = str(model or "").strip()
    rule = str(pattern or "").strip()
    if not wanted or not rule:
        return False
    return fnmatchcase(wanted, rule) or fnmatchcase(model_key(wanted), model_key(rule))


def is_model_allowed(state: dict[str, Any], names: list[str], model: str) -> bool:
    if not names or not model:
        return True
    for name in names:
        preset = state["presets"].get(name)
        if not preset:
            continue
        for allowed in preset.get("allow", []):
            if matches(allowed, model):
                return True
    return False


def is_expired(override: dict[str, Any] | None, now: float | None = None) -> bool:
    if not override:
        return False
    expires = override.get("expires_at")
    return isinstance(expires, (int, float)) and (now if now is not None else time.time() * 1000) >= expires


def active_names(state: dict[str, Any], override: dict[str, Any] | None, now: float | None = None) -> list[str]:
    if is_expired(override, now):
        override = None
    if override is not None:
        if override.get("enabled") is False:
            return []
        names = list(override.get("presets") or []) + _temporary_names(
            state, override, datetime.fromtimestamp((now if now is not None else time.time() * 1000) / 1000, timezone.utc)
        )
        if not names and override.get("temporary"):
            names = [state.get("default_preset", "opencode")]
    else:
        names = [state.get("default_preset", "opencode")]
    presets = state["presets"]
    seen: list[str] = []
    for name in names or []:
        if name in presets and name not in seen:
            seen.append(name)
    return seen


def resolve(data_dir: Path | str, session_id: str = "", directory: str = "", now: float | None = None) -> dict[str, Any]:
    state = load_state(data_dir)
    moment = now if now is not None else time.time() * 1000
    override = None
    source = "default"
    session_override = state["sessions"].get(session_id) if session_id else None
    if session_override is not None and not is_expired(session_override, moment):
        override = session_override
        source = "session"
    elif directory and directory in state["projects"]:
        override = state["projects"][directory]
        source = "project"
    names = active_names(state, override, moment)
    temporary: dict[str, str] = {}
    if override:
        moment_dt = datetime.fromtimestamp(moment / 1000, timezone.utc)
        for name, raw_expiry in (override.get("temporary") or {}).items():
            expiry = _parse_expiry(raw_expiry)
            if expiry is not None and expiry > moment_dt:
                temporary[name] = expiry.isoformat()
    presets = [state["presets"][name] for name in names]
    instructions: list[str] = []
    for preset in presets:
        for line in preset.get("instructions", []):
            if line not in instructions:
                instructions.append(line)
    allowed: list[str] = []
    for preset in presets:
        for model in preset.get("allow", []):
            if model not in allowed:
                allowed.append(model)
    return {
        "names": names,
        "source": source,
        "enabled": bool(names),
        "allowed": allowed,
        "instructions": instructions,
        "presets": {name: state["presets"][name] for name in names},
        "state": state,
        "expires_at": override.get("expires_at") if override else None,
        "temporary": temporary,
        "requests": pending_requests(state, session_id),
    }


def set_active(data_dir: Path | str, scope: str, key: str, names: list[str], enabled: bool = True) -> dict[str, Any]:
    state = load_state(data_dir)
    bucket = state["sessions"] if scope == "session" else state["projects"]
    previous = bucket.get(key) or {}
    bucket[key] = {
        "presets": list(dict.fromkeys(names)),
        "enabled": enabled,
        "expires_at": None,
        "temporary": previous.get("temporary", {}),
    }
    save_state(data_dir, state)
    return resolve(data_dir, key if scope == "session" else "", key if scope == "project" else "")


def set_temporary(data_dir: Path | str, scope: str, key: str, name: str, minutes: int = 5) -> dict[str, Any]:
    """Approve a preset for the current session only, until `expires_at`."""
    state = load_state(data_dir)
    if name not in state["presets"]:
        raise ValueError("Unknown preset: " + name)
    bucket = state["sessions"] if scope == "session" else state["projects"]
    current = active_names(state, bucket.get(key))
    names = list(dict.fromkeys(current + [name]))
    duration = int(minutes) if int(minutes) > 0 else 5
    previous = bucket.get(key) or {}
    bucket[key] = {
        "presets": names,
        "enabled": True,
        "expires_at": time.time() * 1000 + duration * 60_000,
        "temporary": previous.get("temporary", {}),
    }
    save_state(data_dir, state)
    return resolve(data_dir, key if scope == "session" else "", key if scope == "project" else "")


def create_request(data_dir: Path | str, session_key: str, preset: str, minutes: int = 5) -> dict[str, Any]:
    """Create a pending temporary-approval request shared by CLI and Desktop."""
    state = load_state(data_dir)
    if preset not in state["presets"]:
        raise ValueError("Unknown preset: " + preset)
    duration = int(minutes) if int(minutes) > 0 else 5
    request_id = "req_" + uuid4().hex[:12]
    state["requests"][request_id] = {
        "id": request_id,
        "preset": preset,
        "minutes": duration,
        "session": str(session_key or ""),
        "created_at": time.time() * 1000,
        "status": "pending",
    }
    save_state(data_dir, state)
    return state["requests"][request_id]


def pending_requests(state: dict[str, Any], session_key: str = "") -> list[dict[str, Any]]:
    requests = state.get("requests", {})
    found = []
    for request in requests.values():
        if request.get("status") != "pending":
            continue
        if session_key and request.get("session") not in ("", session_key):
            continue
        found.append(dict(request))
    return sorted(found, key=lambda item: item.get("created_at", 0))


def reply_request(data_dir: Path | str, request_id: str, decision: str) -> dict[str, Any]:
    """Approve or refuse a pending request. Approval is temporary and session-scoped."""
    state = load_state(data_dir)
    request = state.get("requests", {}).get(request_id)
    if not request or request.get("status") != "pending":
        raise ValueError("Unknown or already answered request: " + request_id)
    if str(decision).lower() in ("approve", "approve_once", "once", "yes"):
        request["status"] = "approved"
        key = str(request.get("session") or "local")
        current = active_names(state, state["sessions"].get(key))
        names = list(dict.fromkeys(current + [request["preset"]]))
        previous = state["sessions"].get(key) or {}
        state["sessions"][key] = {
            "presets": names,
            "enabled": True,
            "expires_at": time.time() * 1000 + int(request.get("minutes", 5)) * 60_000,
            "temporary": previous.get("temporary", {}),
        }
    else:
        request["status"] = "rejected"
    save_state(data_dir, state)
    return request


def toggle(data_dir: Path | str, scope: str, key: str, name: str) -> dict[str, Any]:
    state = load_state(data_dir)
    if name not in state["presets"]:
        raise ValueError("Unknown preset: " + name)
    current = active_names(state, (state["sessions"] if scope == "session" else state["projects"]).get(key))
    names = [item for item in current if item != name] if name in current else current + [name]
    return set_active(data_dir, scope, key, names, bool(names))


def inherit(data_dir: Path | str, session_id: str) -> None:
    state = load_state(data_dir)
    state["sessions"].pop(session_id, None)
    save_state(data_dir, state)


def refusal_text(policy: dict[str, Any], model: str) -> str:
    reasons = []
    for preset in policy["presets"].values():
        reason = preset.get("deny_reason")
        if reason and reason not in reasons:
            reasons.append(reason)
    tail = " ".join(reasons) if reasons else "Les presets actifs n'autorisent pas ce modèle."
    return (
        "Refusé par la politique des presets actifs ("
        + ", ".join(policy["names"])
        + ") : " + model + " n'est pas autorisé. " + tail
    )


def request_text(request: dict[str, Any]) -> str:
    preset = str(request.get("preset", ""))
    status = request.get("status", "pending")
    if status == "approved":
        return (
            "Approbation temporaire accordée pour le preset " + preset + " ("
            + str(request.get("minutes", 5)) + " min). L'agent en cours peut terminer ; "
            "aucun nouvel agent n'utilisera ce preset après expiration."
        )
    if status == "rejected":
        return "Approbation temporaire refusée pour le preset " + preset + "."
    return (
        "Approbation temporaire pour le preset " + preset + " ("
        + str(request.get("minutes", 5)) + " min). L'agent en cours peut terminer ; "
        "aucun nouvel agent n'utilisera ce preset après expiration."
        + " /preset approve " + str(request.get("id", ""))
        + " ou /preset refuse " + str(request.get("id", "")) + "."
    )


def instruction_text(policy: dict[str, Any]) -> str:
    if not policy["enabled"]:
        return "Aucun preset de modèles actif pour cette conversation : aucune restriction."
    lines = [
        "Politique de modèles (portée : " + policy["source"] + ").",
        "Presets actifs : " + ", ".join(policy["names"]) + ".",
    ]
    if policy["instructions"]:
        lines.append("Préceptes des presets actifs :")
        lines.extend("- " + line for line in policy["instructions"])
    lines.append("Modèles autorisés : " + (", ".join(policy["allowed"]) or "(aucun)") + ".")
    if any("*" in model or "?" in model for model in policy["allowed"]):
        lines.append(
            "Les motifs avec * ou ? sont des jokers : tous les modèles correspondants sont autorisés, y compris les nouveaux."
        )
    if policy.get("expires_at"):
        lines.append(
            "Activation temporaire jusqu'au "
            + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(policy["expires_at"] / 1000))
            + " : l'agent en cours peut terminer ; aucun nouvel agent n'utilisera ces modèles après expiration."
        )
    if policy.get("temporary"):
        lines.append(
            "Approbation temporaire : "
            + ", ".join(name + " jusqu'au " + expiry for name, expiry in policy["temporary"].items())
            + ". L'agent en cours peut terminer ; aucun nouvel agent après expiration."
        )
    lines.append("Utilise /preset pour changer de preset ou demander une activation temporaire.")
    return "\n".join(lines)
