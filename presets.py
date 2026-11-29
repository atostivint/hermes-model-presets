"""Pure policy logic for hermes-model-presets.

The state file lives in the plugin's own data root, never in the install tree.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

STATE_FILE = "presets.json"

DEFAULT_PRESETS: dict[str, dict[str, Any]] = {
    "gratuit": {
        "description": "Default: free models",
        "default": "opencode-go/hy4-flash-free",
        "allow": ["opencode-go/hy4-flash-free", "opencode-go/deepseek-v4.1-flash"],
        "instructions": [
            "Some free models may be used for training: do not send personal or confidential data in a request.",
            "For personal work prefer the local preset or ask the user to activate a non-training preset.",
        ],
        "deny_reason": "Only the free preset is active; ask the user to activate another preset with /preset.",
    },
    "pro": {
        "description": "Professional models, when the user allows them",
        "default": "anthropic/claude-sonnet-4.6",
        "allow": ["anthropic/claude-sonnet-4.6", "openai/gpt-5.5-pro"],
        "instructions": ["Professional models are only allowed when the user activates this preset."],
        "deny_reason": "This model is not part of the active presets.",
    },
    "local": {
        "description": "Local models only, no remote calls",
        "default": "ollama/qwen3-coder:30b",
        "allow": ["ollama/qwen3-coder:30b"],
        "instructions": ["No remote models: data stays on this machine."],
        "deny_reason": "The local preset allows no remote model.",
    },
    "mistral": {
        "description": "Mistral Vibe quota, enabled on demand",
        "default": "mistral/mistral-large-latest",
        "allow": ["mistral/mistral-large-latest", "mistral/codestral-latest"],
        "instructions": [
            "Mistral Vibe quota is available on demand; use it for tasks that deserve it.",
            "Avoid personal data if the provider may retain requests.",
        ],
        "deny_reason": "This model is not part of the mistral preset.",
    },
}


def default_state() -> dict[str, Any]:
    return {
        "default_preset": "gratuit",
        "presets": {name: dict(value) for name, value in DEFAULT_PRESETS.items()},
        "sessions": {},
        "projects": {},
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
        state["presets"] = data["presets"]
    if isinstance(data.get("default_preset"), str):
        state["default_preset"] = data["default_preset"]
    if isinstance(data.get("sessions"), dict):
        state["sessions"] = data["sessions"]
    if isinstance(data.get("projects"), dict):
        state["projects"] = data["projects"]
    return state


def save_state(data_dir: Path | str, state: dict[str, Any]) -> None:
    path = Path(data_dir) / STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def model_key(model: str) -> str:
    text = str(model or "").strip().lower()
    for sep in ("/", ":"):
        if sep in text:
            text = text.split(sep)[-1]
    return text


def is_model_allowed(state: dict[str, Any], names: list[str], model: str) -> bool:
    if not names or not model:
        return True
    wanted = str(model).strip()
    key = model_key(wanted)
    for name in names:
        preset = state["presets"].get(name)
        if not preset:
            continue
        for allowed in preset.get("allow", []):
            if allowed == wanted or model_key(allowed) == key:
                return True
    return False


def active_names(state: dict[str, Any], override: dict[str, Any] | None) -> list[str]:
    if override is not None:
        if override.get("enabled") is False:
            return []
        names = override.get("presets", [])
    else:
        names = [state.get("default_preset", "gratuit")]
    presets = state["presets"]
    seen: list[str] = []
    for name in names or []:
        if name in presets and name not in seen:
            seen.append(name)
    return seen


def resolve(data_dir: Path | str, session_id: str = "", directory: str = "") -> dict[str, Any]:
    state = load_state(data_dir)
    override = None
    source = "default"
    if session_id and session_id in state["sessions"]:
        override = state["sessions"][session_id]
        source = "session"
    elif directory and directory in state["projects"]:
        override = state["projects"][directory]
        source = "project"
    names = active_names(state, override)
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
    }


def set_active(data_dir: Path | str, scope: str, key: str, names: list[str], enabled: bool = True) -> dict[str, Any]:
    state = load_state(data_dir)
    bucket = state["sessions"] if scope == "session" else state["projects"]
    bucket[key] = {"presets": list(dict.fromkeys(names)), "enabled": enabled}
    save_state(data_dir, state)
    return resolve(data_dir, key if scope == "session" else "", key if scope == "project" else "")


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
    tail = " ".join(reasons) if reasons else "The active presets do not allow this model."
    return (
        "Refused by model presets ("
        + ", ".join(policy["names"])
        + "): "
        + model
        + " is not allowed. "
        + tail
    )


def instruction_text(policy: dict[str, Any]) -> str:
    if not policy["enabled"]:
        return "No model preset active for this conversation: no restriction."
    lines = [
        "Model presets policy (scope: " + policy["source"] + ").",
        "Active presets: " + ", ".join(policy["names"]) + ".",
    ]
    if policy["instructions"]:
        lines.append("Precepts of the active presets:")
        lines.extend("- " + line for line in policy["instructions"])
    lines.append("Allowed models: " + (", ".join(policy["allowed"]) or "(none)") + ".")
    lines.append("Use /preset to change presets; ask the user for a different scope.")
    return "\n".join(lines)