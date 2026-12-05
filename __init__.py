"""Hermes plugin: model presets with precepts, reasoned refusals and temporary approvals."""

import re
from typing import Any

from plugins.plugin_storage import plugin_data_dir

try:
    from . import presets
except ImportError:
    import presets

PLUGIN_ID = "hermes-model-presets"
DELEGATION_TOOLS = {"delegate_task", "subagent", "spawn_agent", "task"}
MODEL_KEYS = ("model", "model_name", "model_id")
_CONTEXT = None

PRESET_REQUEST_SCHEMA = {
    "name": "preset_request",
    "description": (
        "Ask the user to temporarily approve a model preset for the current conversation, "
        "like a dangerous command. The approval expires after the requested minutes; the "
        "current agent may finish but no new agent may use the preset afterwards."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "preset": {"type": "string", "description": "Preset to approve temporarily"},
            "minutes": {"type": "number", "description": "Duration in minutes (5 by default)"},
        },
        "required": ["preset"],
        "additionalProperties": False,
    },
}


def data_dir():
    return plugin_data_dir(PLUGIN_ID)


def _directory() -> str:
    try:
        from agent.runtime_cwd import resolve_agent_cwd

        return str(resolve_agent_cwd())
    except Exception:
        return ""


def _key(session_id: str = "", session_key: str = "") -> str:
    return str(session_id or session_key or "local")


def _duration(word: str) -> int | None:
    match = re.fullmatch(r"(\d+)([mh]?)", str(word or "").strip())
    if not match:
        return None
    value = int(match.group(1))
    return value * 60 if match.group(2) == "h" else value


def _policy(session_id: str = "", directory: str = "") -> dict:
    return presets.resolve(data_dir(), session_id, directory)


def _pre_llm_call(session_id: str = "", model: str = "", **kwargs) -> dict | None:
    del kwargs
    policy = _policy(session_id)
    if not presets.is_model_allowed(policy, policy["names"], model):
        return {"action": "block", "message": presets.refusal_text(policy, model)}
    return {"context": presets.instruction_text(policy)}


def _pre_tool_call(tool_name: str = "", args: dict | None = None, task_id: str = "", **kwargs) -> dict | None:
    if tool_name not in DELEGATION_TOOLS or not isinstance(args, dict):
        return None
    model = ""
    for key in MODEL_KEYS:
        if args.get(key):
            model = str(args[key])
            break
    if not model:
        return None
    session_id = str(kwargs.get("session_id") or task_id or "")
    policy = _policy(session_id, _directory())
    if not presets.is_model_allowed(policy, policy["names"], model):
        return {"action": "block", "message": presets.refusal_text(policy, model)}
    return None


def _ask(request: dict[str, Any]) -> str:
    """Show the native CLI approval card when ask_choice is available."""
    question = presets.request_text(request)
    choices = [
        {"value": "approve", "label": "Approuver"},
        {"value": "refuse", "label": "Refuser"},
    ]
    if _CONTEXT is None:
        return question
    try:
        answer = _CONTEXT.ask_choice(question, choices)
    except Exception:
        answer = None
    if answer is None:
        return question
    value = answer if isinstance(answer, str) else str(answer.get("value", ""))
    if value not in ("approve", "refuse"):
        return question
    presets.reply_request(data_dir(), request["id"], value)
    return presets.request_text({**request, "status": "approved" if value == "approve" else "rejected"})


def _preset(raw_args: str, *, session_id: str = "", session_key: str = "", platform: str = "", **kwargs) -> str:
    del platform, kwargs
    state = presets.load_state(data_dir())
    words = [word for word in str(raw_args or "").strip().split(" ") if word]
    scope = "session"
    if words and words[0] in ("session", "project"):
        scope = words.pop(0)
    name = words[0] if words else ""
    key = _key(session_id, session_key)

    if not name or name in ("?", "list"):
        lines = []
        session_active = presets.active_names(state, state["sessions"].get(key))
        project_active = presets.active_names(state, state["projects"].get(_directory()))
        temporary_active = presets.resolve(data_dir(), key, _directory()).get("temporary", {})
        for preset_name, preset in state["presets"].items():
            mark = ("*" if preset_name in session_active else " ") + ("T" if preset_name in temporary_active else " ")
            project_mark = "P" if preset_name in project_active else " "
            precepts = " | ".join(preset.get("instructions", []))
            lines.append(mark + project_mark + " " + preset_name + " - " + str(preset.get("description", "")))
            if precepts:
                lines.append("   " + precepts)
        answer = "Presets (* actif ici, P actif dans le projet) :\n" + "\n".join(lines)
        pending = presets.pending_requests(state, key)
        if pending:
            answer += "\n\n" + "\n".join(
                presets.request_text(request) for request in pending
            )
        return answer

    if name in ("requests", "request-list"):
        pending = presets.pending_requests(state, key)
        if not pending:
            return "Aucune demande d'approbation temporaire en attente."
        return "\n".join(presets.request_text(request) for request in pending)

    if name in ("approve", "refuse", "reject"):
        pending = presets.pending_requests(state, key)
        request_id = words[1] if len(words) > 1 else (pending[0]["id"] if pending else "")
        try:
            request = presets.reply_request(
                data_dir(), request_id, "approve" if name == "approve" else "refuse"
            )
        except ValueError as error:
            return str(error)
        return presets.request_text(request)

    if scope == "session" and name in ("inherit", "reset"):
        presets.inherit(data_dir(), key)
        return "Override de session supprimé : cette conversation hérite du projet."

    if name in ("off", "none", "disable"):
        policy = presets.set_active(data_dir(), scope, key, [], False)
        return "Tous les presets désactivés pour " + scope + "."

    if name in ("grant", "temp", "temporary"):
        target = words[1] if len(words) > 1 else ""
        minutes = _duration(words[2]) if len(words) > 2 else 5
        if not target or minutes is None or minutes > presets.MAX_GRANT_MINUTES:
            return "Usage : /preset grant NOM [15m|2h] (max 1440 min)"
        try:
            policy = presets.grant(data_dir(), scope, key, target, minutes)
        except ValueError as error:
            return str(error)
        expiry = policy.get("temporary", {}).get(target, "(inconnue)")
        return (
            "Approbation temporaire pour le preset " + target + " (" + str(minutes) + " min) jusqu'au " + expiry + ". "
            "L'agent en cours peut terminer ; aucun nouvel agent n'utilisera ce preset après expiration."
        )

    if name == "revoke":
        target = words[1] if len(words) > 1 else None
        policy = presets.revoke(data_dir(), scope, key, target)
        return (
            "Activation temporaire révoquée (" + scope + "). Presets actifs : "
            + (", ".join(policy["names"]) or "(aucun)") + "."
        )

    if name == "request":
        target = words[1] if len(words) > 1 else ""
        if not target:
            return "Usage : /preset request NOM [minutes]"
        minutes = int(words[2]) if len(words) > 2 and words[2].isdigit() else 5
        try:
            request = presets.create_request(data_dir(), key, target, minutes)
        except ValueError as error:
            return str(error)
        return _ask(request)

    policy = presets.toggle(data_dir(), scope, key, name)
    return (
        "Presets actifs (" + scope + ") : " + (", ".join(policy["names"]) or "(aucun)") + ". "
        + "Modèles autorisés : " + (", ".join(policy["allowed"]) or "(aucun)") + "."
    )


def _preset_request_tool(preset: str = "", minutes: int = 5, **kwargs) -> str:
    key = _key(str(kwargs.get("session_id") or ""), str(kwargs.get("session_key") or ""))
    try:
        request = presets.create_request(data_dir(), key, str(preset), int(minutes) if minutes else 5)
    except ValueError as error:
        return str(error)
    return presets.request_text(request)


def register(ctx):
    global _CONTEXT
    _CONTEXT = ctx
    ctx.register_hook("pre_llm_call", _pre_llm_call)
    ctx.register_hook("pre_tool_call", _pre_tool_call)
    ctx.register_command(
        "preset",
        handler=_preset,
        description="List, toggle, time-grant model presets, or request/answer a temporary approval",
        args_hint="[name|off|inherit|grant NAME 15m|revoke NAME|request NAME [MIN]|requests|approve|refuse]",
    )
    ctx.register_tool(
        name="preset_request",
        toolset="hermes-model-presets",
        schema=PRESET_REQUEST_SCHEMA,
        handler=_preset_request_tool,
        description="Ask the user to approve a temporary preset activation for this conversation.",
    )
