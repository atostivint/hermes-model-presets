import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from presets import (
    DEFAULT_PRESETS,
    active_names,
    create_request,
    grant,
    instruction_text,
    is_expired,
    is_model_allowed,
    load_state,
    pending_requests,
    reply_request,
    resolve,
    refusal_text,
    revoke,
    set_active,
    set_temporary,
    toggle,
)


class PresetsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_preset_is_opencode(self):
        policy = resolve(self.dir)
        self.assertEqual(policy["names"], ["opencode"])
        self.assertEqual(policy["source"], "default")
        self.assertIn("opencode-go/hy4-flash", policy["allowed"])

    def test_session_toggle_and_inherit(self):
        toggle(self.dir, "session", "ses_1", "mistral")
        policy = resolve(self.dir, "ses_1")
        self.assertEqual(policy["names"], ["opencode", "mistral"])
        self.assertEqual(policy["source"], "session")
        self.assertTrue(all(model.startswith("acp-vibe/") for model in load_state(self.dir)["presets"]["mistral"]["allow"]))
        toggle(self.dir, "session", "ses_1", "mistral")
        self.assertEqual(resolve(self.dir, "ses_1")["names"], ["opencode"])

    def test_project_scope_is_independent(self):
        set_active(self.dir, "project", "/tmp/project", ["local"], True)
        self.assertEqual(resolve(self.dir, "", "/tmp/project")["names"], ["local"])
        self.assertEqual(resolve(self.dir, "ses_other")["names"], ["opencode"])

    def test_session_override_wins_over_project(self):
        set_active(self.dir, "project", "/tmp/project", ["local"], True)
        set_active(self.dir, "session", "ses_1", ["pro-opencode"], True)
        self.assertEqual(resolve(self.dir, "ses_1", "/tmp/project")["names"], ["pro-opencode"])

    def test_wildcards_allow_new_free_models(self):
        state = load_state(self.dir)
        set_active(self.dir, "session", "ses_free", ["gratuit"], True)
        policy = resolve(self.dir, "ses_free")
        self.assertTrue(is_model_allowed(state, ["gratuit"], "opencode/nouveau-modele-free"))
        self.assertTrue(is_model_allowed(state, ["gratuit"], "opencode-go/iceman-contributor-free"))
        self.assertFalse(is_model_allowed(state, ["gratuit"], "opencode/deepseek-v4-pro"))
        self.assertTrue(is_model_allowed(state, ["mistral"], "acp-vibe/nouveau-modele") is False)
        self.assertIn("jokers", instruction_text(policy))

    def test_temporary_activation_expires_for_new_agents(self):
        policy = set_temporary(self.dir, "session", "ses_1", "pro-mistral", 5)
        self.assertIn("pro-mistral", policy["names"])
        self.assertIsNotNone(policy["expires_at"])
        self.assertIn("temporaire", instruction_text(policy))
        expired = resolve(self.dir, "ses_1", now=time.time() * 1000 + 600_000)
        self.assertEqual(expired["names"], ["opencode"])
        self.assertTrue(is_expired({"expires_at": 1}))

    def test_approval_request_and_reply(self):
        request = create_request(self.dir, "ses_1", "pro-opencode", 7)
        self.assertEqual(request["status"], "pending")
        self.assertEqual(len(pending_requests(load_state(self.dir), "ses_1")), 1)
        approved = reply_request(self.dir, request["id"], "approve")
        self.assertEqual(approved["status"], "approved")
        policy = resolve(self.dir, "ses_1")
        self.assertIn("pro-opencode", policy["names"])
        self.assertIsNotNone(policy["expires_at"])
        self.assertEqual(pending_requests(load_state(self.dir)), [])

    def test_refused_request_does_not_activate(self):
        request = create_request(self.dir, "ses_1", "pro-mistral", 5)
        reply_request(self.dir, request["id"], "refuse")
        self.assertEqual(resolve(self.dir, "ses_1")["names"], ["opencode"])

    def test_precepts_and_refusal(self):
        set_active(self.dir, "session", "ses_free", ["gratuit"], True)
        policy = resolve(self.dir, "ses_free")
        text = instruction_text(policy)
        self.assertIn("gratuits", text)
        refusal = refusal_text(policy, "anthropic/claude-opus-4.6")
        self.assertIn("Refusé", refusal)

    def test_disabled_policy_allows_everything(self):
        set_active(self.dir, "session", "ses_off", [], False)
        policy = resolve(self.dir, "ses_off")
        self.assertEqual(active_names(load_state(self.dir), {"enabled": False}), [])
        self.assertTrue(is_model_allowed(policy, policy["names"], "anything/at-all"))


    def test_grant_and_revoke_time_limited_preset(self):
        policy = grant(self.dir, "session", "ses_1", "pro", 15)
        self.assertIn("pro", policy["names"])
        self.assertIn("pro", policy["temporary"])
        self.assertIn("Approbation temporaire", instruction_text(policy))
        with self.assertRaises(ValueError):
            grant(self.dir, "session", "ses_1", "pro", 1441)
        policy = revoke(self.dir, "session", "ses_1", "pro")
        self.assertEqual(policy["temporary"], {})
        self.assertNotIn("pro", policy["names"])

    def test_oracle_presets_are_preserved(self):
        state = load_state(self.dir)
        self.assertIn("pro", state["presets"])
        self.assertIn("opencode-go/glm-5.4", state["presets"]["pro"]["allow"])
        self.assertIn("bazzite/gpt-oss-20b-MXFP4", state["presets"]["local"]["allow"])
        self.assertIn("pro-opencode", state["presets"])
        self.assertIn("pro-mistral", state["presets"])

    def _write_state(self, data):
        (Path(self.dir) / "presets.json").write_text(json.dumps(data), encoding="utf-8")

    def test_legacy_partial_state_merges_shipped_presets(self):
        custom = {
            "description": "Preset maison",
            "default": "local/custom",
            "allow": ["local/custom"],
            "instructions": ["Custom"],
            "deny_reason": "Custom",
        }
        customised_gratuit = {
            "description": "Gratuit personnalise",
            "default": "opencode-go/hy4-flash-free",
            "allow": ["opencode-go/*-free"],
        }
        self._write_state({
            "presets": {
                "gratuit": customised_gratuit,
                "local": DEFAULT_PRESETS["local"],
                "perso": custom,
            },
        })

        state = load_state(self.dir)
        for name in DEFAULT_PRESETS:
            self.assertIn(name, state["presets"])
        self.assertIn("opencode", state["presets"])
        self.assertIn("pro-opencode", state["presets"])
        self.assertIn("pro-mistral", state["presets"])
        self.assertEqual(state["presets"]["perso"], custom)
        self.assertEqual(state["presets"]["gratuit"], customised_gratuit)
        self.assertEqual(state["default_preset"], "opencode")

        policy = resolve(self.dir)
        self.assertEqual(policy["names"], ["opencode"])
        self.assertTrue(policy["enabled"])
        self.assertIn("opencode-go/hy4-flash", policy["allowed"])

    def test_legacy_state_toggle_opencode(self):
        self._write_state({
            "default_preset": "local",
            "presets": {
                "gratuit": DEFAULT_PRESETS["gratuit"],
                "local": DEFAULT_PRESETS["local"],
            },
        })
        state = load_state(self.dir)
        self.assertIn("opencode", state["presets"])
        self.assertIn("pro-opencode", state["presets"])
        self.assertIn("pro-mistral", state["presets"])

        set_active(self.dir, "session", "ses_1", ["local"], True)
        policy = toggle(self.dir, "session", "ses_1", "opencode")
        self.assertEqual(policy["names"], ["local", "opencode"])
        self.assertIn("opencode-go/hy4-flash", policy["allowed"])

        policy = toggle(self.dir, "session", "ses_1", "opencode")
        self.assertEqual(policy["names"], ["local"])

    def test_missing_default_preset_falls_back_to_opencode(self):
        self._write_state({
            "default_preset": "preset_disparu",
            "presets": {
                "gratuit": DEFAULT_PRESETS["gratuit"],
                "local": DEFAULT_PRESETS["local"],
            },
        })
        with self.assertLogs("presets", level="WARNING") as logs:
            state = load_state(self.dir)
        self.assertEqual(state["default_preset"], "opencode")
        self.assertTrue(any("preset_disparu" in line for line in logs.output))

        policy = resolve(self.dir)
        self.assertEqual(policy["names"], ["opencode"])
        self.assertTrue(policy["enabled"])
        self.assertIn("opencode-go/hy4-flash", policy["allowed"])


if __name__ == "__main__":
    unittest.main()
