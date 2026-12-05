"""REST surface for the Hermes Desktop presets pane."""

from fastapi import APIRouter

from plugins.plugin_storage import plugin_data_dir

try:
    from .presets import (
        active_names,
        create_request,
        grant,
        inherit,
        load_state,
        pending_requests,
        reply_request,
        revoke,
        resolve,
        set_active,
        set_temporary,
        toggle,
    )
except ImportError:
    from presets import (
        active_names,
        create_request,
        grant,
        inherit,
        load_state,
        pending_requests,
        reply_request,
        revoke,
        resolve,
        set_active,
        set_temporary,
        toggle,
    )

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
        "expires_at": policy.get("expires_at"),
        "temporary": policy.get("temporary", {}),
        "requests": policy.get("requests", []),
    }


@router.get("/requests")
def requests(session_id: str = ""):
    return {"requests": pending_requests(load_state(_dir()), session_id)}


@router.post("/reply")
def reply(body: dict):
    request = reply_request(
        _dir(), str(body.get("id", "")), str(body.get("decision", "refuse"))
    )
    return {"request": request, "expires_at": resolve(_dir(), request.get("session", "")).get("expires_at")}


@router.post("/temp")
def temporary(body: dict):
    scope = str(body.get("scope", "session"))
    key = str(body.get("key", ""))
    return set_temporary(
        _dir(), scope, key, str(body.get("name", "")), int(body.get("minutes", 5) or 5)
    )


@router.post("/request")
def request(body: dict):
    return create_request(
        _dir(), str(body.get("session_id", "")), str(body.get("name", "")), int(body.get("minutes", 5) or 5)
    )


@router.post("/grant")
def grant_preset(body: dict):
    return grant(
        _dir(),
        body.get("scope", "session"),
        str(body.get("key", "")),
        str(body.get("name", "")),
        body.get("minutes", body.get("duration", 0)),
    )


@router.post("/revoke")
def revoke_preset(body: dict):
    return revoke(
        _dir(), body.get("scope", "session"), str(body.get("key", "")), body.get("name")
    )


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
