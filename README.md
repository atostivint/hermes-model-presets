# hermes-model-presets

Hermes Agent plugin: model presets with precepts, per-conversation or per-project activation, reasoned refusals, temporary approvals, a slash command and a Hermes Desktop pane.

## Install

```sh
hermes plugins install atostivint/hermes-model-presets
hermes plugins enable hermes-model-presets
```

For local development, symlink or copy this folder into `~/.hermes/plugins/hermes-model-presets`.

## Shipped presets

- `opencode` (default): paid OpenCodeGo daily models `hy4-flash` and `deepseek-v4.1-flash`.
- `gratuit`: always available, covers every free model with the wildcards `opencode/*-free` and `opencode-go/*-free` — new free models are included automatically.
- `pro`: legacy broad OpenCodeGo catalogue (GLM 5.3/5.4 and other Pro models).
- `local`: local models only (`bazzite/*` on Oracle, `ollama/*` elsewhere), no remote calls.
- `mistral`: ACP models only (`acp-vibe/*`), never the direct Mistral API.
- `pro-opencode` and `pro-mistral`: separate Pro presets, activated temporarily only.

Entries in `allow` accept `*` (zero or more characters) and `?` (one character).

## Usage

- `/preset` lists presets. `*` marks active in this conversation, `P` active in the project.
- `/preset NAME` toggles a preset in the current conversation.
- `/preset off` disables all presets in this conversation.
- `/preset inherit` removes the session override so the conversation inherits the project.
- `/preset project NAME` and `/preset project off` target the project.
- `/preset grant NAME 15m` (or `2h`) gives a time-limited grant for one preset in this conversation; `/preset revoke [NAME]` removes it. `T` marks a time-limited preset in `/preset`.
- `/preset temp NAME [minutes]` is an alias for `grant`.
- `/preset request NAME [minutes]` asks for a native approval; `/preset requests`, `/preset approve [id]` and `/preset refuse [id]` manage pending requests.

Several presets can be active at once: allowed models and precepts are the union of the active presets.

## Temporary approval

`preset_request` (agent tool) and `/preset request` create the same approval request. The card names the preset explicitly and states that the approval is temporary. Approving activates the preset for the current session only, until expiry (5 minutes by default). The running agent may finish, but no new agent or delegation may use the preset afterwards. The Hermes Desktop pane shows the same pending requests with Approve / Refuse buttons.

## Enforcement

- `pre_llm_call` blocks the turn before any inference request when the session model is not allowed, and shows the configured reason.
- `pre_tool_call` blocks an explicit model passed to `delegate_task`, `subagent`, `spawn_agent` or `task` before the child is created.

State lives in `<hermes home>/plugin-data/hermes-model-presets/presets.json`, which survives `hermes plugins update` and `remove`.

## Desktop

The unified package ships `desktop/plugin.js` and `dashboard/plugin_api.py`. The Desktop pane lets you enable/disable presets for the focused conversation, inherit the project, and answer temporary approval requests.

## Tests

```sh
python -m unittest discover -s tests -v
```
