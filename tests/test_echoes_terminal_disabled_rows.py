"""A greyed terminal option stays on the agent surface (the audit console)."""
from pathlib import Path
import textwrap
import unittest


SOURCE = (Path(__file__).resolve().parents[1] / "echoes_of_tomorrow" / "echoes_of_tomorrow.rpy").read_text(encoding="utf-8")


def _function(name, next_marker):
    start = SOURCE.index("\n        def " + name + "(") + 1
    end = SOURCE.index(next_marker, start) + 1
    return textwrap.dedent(SOURCE[start:end])


SET_ROWS = _function("_vnf_eot_set_terminal_rows", "\n        def _vnf_eot_terminal_choice_scrape(")
SCRAPE = _function("_vnf_eot_terminal_choice_scrape",
                   "\n        _vnf_add_screen_transform(_vnf_eot_terminal_choice_scrape")
ACTIONS = _function("_vnf_eot_terminal_choice_actions",
                    "\n        _vnf_add_action_transform(_vnf_eot_terminal_choice_actions")

RUN = "Run protocol review. (15 minutes)"


class TerminalDisabledRowTests(unittest.TestCase):
    def namespace(self):
        namespace = {"_vnf_eot_terminal_store_rows": lambda: None,
                     "_vnf_eot_terminal_stable_rows": list}
        exec(SET_ROWS, namespace)
        exec(SCRAPE, namespace)
        exec(ACTIONS, namespace)
        return namespace

    def test_a_greyed_option_is_listed_with_its_reason_and_no_story_entry(self):
        scrape = self.namespace()["_vnf_eot_terminal_choice_scrape"]
        screen = {"_tag": "echo_terminal_choice", "texts": ["AUDIT TARGET"], "buttons": [
            {"label": RUN, "actions": ["Return"], "is_disabled": True},
            {"label": "Release the target.", "actions": ["Return"], "is_disabled": False},
            {"label": "AUDIT TARGET", "actions": [], "is_disabled": True},  # scrollback row
        ]}
        buttons = scrape([screen])[0]["buttons"]
        self.assertEqual([b["label"] for b in buttons], [RUN, "Release the target."])
        greyed, release = buttons
        self.assertEqual(greyed["_category"], "choices")
        self.assertEqual(greyed["annotation"], "Not enough time remains before storm peak.")
        self.assertNotIn("_wait_after_action", greyed)
        self.assertTrue(release["_wait_after_action"])

    def test_a_greyed_action_takes_no_number(self):
        actions_transform = self.namespace()["_vnf_eot_terminal_choice_actions"]
        actions = actions_transform([
            {"source": "button", "screen": "echo_terminal_choice", "actions": ["Return"],
             "label": RUN, "disabled": True},
            {"source": "button", "screen": "echo_terminal_choice", "actions": ["Return"],
             "label": "Release the target."},
        ], {})
        greyed, release = actions
        self.assertNotIn("id", greyed)
        self.assertEqual(greyed["_category"], "choices")
        self.assertEqual(release["id"], "1")


if __name__ == "__main__":
    unittest.main()
