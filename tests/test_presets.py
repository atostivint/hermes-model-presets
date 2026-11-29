import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from presets import active_names, instruction_text, is_model_allowed, load_state, refusal_text, resolve, set_active, toggle


class PresetsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_preset(self):
        policy = resolve(self.dir)
        self.assertEqual(policy["names"], ["gratuit"])
        self.assertEqual(policy["source"], "default")

    def test_session_toggle_and_inherit(self):
        toggle(self.dir, "session", "ses_1", "mistral")
        policy = resolve(self.dir, "ses_1")
        self.assertEqual(policy["names"], ["gratuit", "mistral"])
        self.assertEqual(policy["source"], "session")
        self.assertTrue(any("mistral" in model for model in policy["allowed"]))
        toggle(self.dir, "session", "ses_1", "mistral")
        self.assertEqual(resolve(self.dir, "ses_1")["names"], ["gratuit"])

    def test_project_scope_is_independent(self):
        set_active(self.dir, "project", "/tmp/project", ["local"], True)
        self.assertEqual(resolve(self.dir, "", "/tmp/project")["names"], ["local"])
        self.assertEqual(resolve(self.dir, "ses_other")["names"], ["gratuit"])

    def test_session_override_wins_over_project(self):
        set_active(self.dir, "project", "/tmp/project", ["local"], True)
        set_active(self.dir, "session", "ses_1", ["pro"], True)
        self.assertEqual(resolve(self.dir, "ses_1", "/tmp/project")["names"], ["pro"])

    def test_model_matching_accepts_suffix(self):
        state = load_state(self.dir)
        policy = resolve(self.dir)
        self.assertTrue(is_model_allowed(policy, policy["names"], "opencode-go/hy4-flash-free"))
        self.assertTrue(is_model_allowed(policy, policy["names"], "hy4-flash-free"))
        self.assertFalse(is_model_allowed(policy, policy["names"], "anthropic/claude-opus-4.6"))
        self.assertIn("hy4-flash-free", str(state["presets"]["gratuit"]["allow"]))

    def test_precepts_and_refusal(self):
        policy = resolve(self.dir)
        text = instruction_text(policy)
        self.assertIn("training", text)
        refusal = refusal_text(policy, "anthropic/claude-opus-4.6")
        self.assertIn("Refused", refusal)
        self.assertIn("free preset", refusal)

    def test_disabled_policy_allows_everything(self):
        set_active(self.dir, "session", "ses_off", [], False)
        policy = resolve(self.dir, "ses_off")
        self.assertEqual(active_names(load_state(self.dir), {"enabled": False}), [])
        self.assertTrue(is_model_allowed(policy, policy["names"], "anything/at-all"))


if __name__ == "__main__":
    unittest.main()