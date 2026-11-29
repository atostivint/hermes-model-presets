"""REST surface for the Hermes Desktop presets pane."""

from fastapi import APIRouter

from plugins.plugin_storage import plugin_data_dir

try:
    from .presets import active_names, inherit, load_state, resolve, set_active, toggle
except ImportError:
    from presets import active_names, inherit, load_state, resolve, set_active, toggle

PLUGIN_ID = "hermes-model-presets"
router = APIRouter()


def _dir():
    return plugin_data_dir(PLUGIN_ID)


@router.get("/state")
def state(session_id: str = "", directory: str = ""):
    data = _dir()
    policy = resolve(data, session_id, directory)
    stored = load_state(data)
    return {
        "names": policy["names"],
        "source": policy["source"],
        "enabled": policy["enabled"],
        "allowed": policy["allowed"],
        "instructions": policy["instructions"],
        "presets": stored["presets"],
        "session_active": active_names(stored, stored["sessions"].get(session_id)),
        "project_active": active_names(stored, stored["projects"].get(directory)),
    }


@router.post("/toggle")
def toggle_preset(body: dict):
    return toggle(_dir(), body.get("scope", "session"), str(body.get("key", "")), str(body.get("name", "")))


@router.post("/off")
def off(body: dict):
    return set_active(_dir(), body.get("scope", "session"), str(body.get("key", "")), [], False)


@router.post("/inherit")
def inherit_preset(body: dict):
    inherit(_dir(), str(body.get("session_id", "")))
    return {"ok": True}