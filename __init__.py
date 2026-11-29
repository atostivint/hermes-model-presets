"""Hermes plugin: model presets with precepts and reasoned refusals."""

from plugins.plugin_storage import plugin_data_dir

try:
    from . import presets
except ImportError:
    import presets

PLUGIN_ID = "hermes-model-presets"
DELEGATION_TOOLS = {"delegate_task", "subagent", "spawn_agent", "task"}
MODEL_KEYS = ("model", "model_name", "model_id")


def data_dir():
    return plugin_data_dir(PLUGIN_ID)


def _directory() -> str:
    try:
        from agent.runtime_cwd import resolve_agent_cwd

        return str(resolve_agent_cwd())
    except Exception:
        return ""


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


def _preset(raw_args: str, *, session_id: str = "", session_key: str = "", platform: str = "", **kwargs) -> str:
    del platform, kwargs
    state = presets.load_state(data_dir())
    words = [word for word in str(raw_args or "").strip().split(" ") if word]
    scope = "session"
    if words and words[0] in ("session", "project"):
        scope = words.pop(0)
    name = words[0] if words else ""
    key = session_id or session_key or "local"

    if not name or name in ("?", "list"):
        lines = []
        session_active = presets.active_names(state, state["sessions"].get(key))
        project_active = presets.active_names(state, state["projects"].get(_directory()))
        for preset_name, preset in state["presets"].items():
            mark = "*" if preset_name in session_active else " "
            project_mark = "P" if preset_name in project_active else " "
            precepts = " | ".join(preset.get("instructions", []))
            lines.append(mark + project_mark + " " + preset_name + " - " + str(preset.get("description", "")))
            if precepts:
                lines.append("   " + precepts)
        return "Presets (* active here, P active in project):\n" + "\n".join(lines)

    if scope == "session" and name in ("inherit", "reset"):
        presets.inherit(data_dir(), key)
        return "Session override removed: this conversation inherits the project."

    if name in ("off", "none", "disable"):
        policy = presets.set_active(data_dir(), scope, key, [], False)
        return "All presets disabled for " + scope + "."

    policy = presets.toggle(data_dir(), scope, key, name)
    return (
        "Active presets (" + scope + "): " + (", ".join(policy["names"]) or "(none)") + ". "
        + "Allowed models: " + (", ".join(policy["allowed"]) or "(none)") + "."
    )


def register(ctx):
    ctx.register_hook("pre_llm_call", _pre_llm_call)
    ctx.register_hook("pre_tool_call", _pre_tool_call)
    ctx.register_command(
        "preset",
        handler=_preset,
        description="List or toggle model presets for this conversation or project",
        args_hint="[name|off|inherit|project name]",
    )