# hermes-model-presets

Hermes Agent plugin: model presets with precepts, per-conversation or per-project activation, reasoned refusals, a slash command and a Hermes Desktop pane.

## Install

```sh
hermes plugins install atostivint/hermes-model-presets
hermes plugins enable hermes-model-presets
```

For local development, symlink or copy this folder into `~/.hermes/plugins/hermes-model-presets`.

## Usage

- `/preset` lists presets. `*` marks active in this conversation, `P` active in the project.
- `/preset NAME` toggles a preset in the current conversation.
- `/preset off` disables all presets in this conversation.
- `/preset inherit` removes the session override so the conversation inherits the project.
- `/preset project NAME` and `/preset project off` target the project.

Several presets can be active at once: allowed models and precepts are the union of the active presets.

## Enforcement

- `pre_llm_call` blocks the turn before any inference request when the session model is not allowed, and shows the configured reason.
- `pre_tool_call` blocks an explicit model passed to `delegate_task`, `subagent`, `spawn_agent` or `task` before the child is created.

State lives in `<hermes home>/plugin-data/hermes-model-presets/presets.json`, which survives `hermes plugins update` and `remove`.

## Desktop

The unified package ships `desktop/plugin.js` and `dashboard/plugin_api.py`. The Desktop pane lets you enable/disable presets for the focused conversation and inherit the project.

## Tests

```sh
python -m unittest discover -s tests -v
```