"""Echoes map rooms are travel (MAP), not a story decision (owner, Nov 4 2026)."""
from pathlib import Path
import textwrap

SOURCE = (Path(__file__).resolve().parents[1] / "echoes_of_tomorrow" / "echoes_of_tomorrow.rpy").read_text(
    encoding="utf-8")


def categorize():
    start = SOURCE.index("        _VNF_EOT_TOPIC_SCREENS = ")
    end = SOURCE.index("        _VNF_EOT_DEVELOPER_BUTTONS = ", start)
    namespace = {}
    exec(textwrap.dedent(SOURCE[start:end]), namespace)
    start = SOURCE.index("        def _vnf_eot_categorize_buttons(")
    end = SOURCE.index("        _vnf_add_screen_transform(_vnf_eot_categorize_buttons", start)
    exec(textwrap.dedent(SOURCE[start:end]), namespace)
    return namespace["_vnf_eot_categorize_buttons"]


def _screen(tag, *labels):
    return {"_tag": tag, "buttons": [{"label": label, "action_strs": ["SetVariable", "Return"]}
                                     for label in labels]}


def test_map_rooms_get_their_own_category():
    screens = [_screen("observatory_map", "HABITAT", "LAB (current)")]
    categorize()(screens)
    assert [b["_category"] for b in screens[0]["buttons"]] == ["map", "map"]


def test_star_map_regions_stay_choices():
    screens = [_screen("star_map_screen", "Known sources")]
    categorize()(screens)
    assert screens[0]["buttons"][0]["_category"] == "choices"


def test_the_map_header_is_registered():
    assert '_vnf_register_button_category("map", "MAP")' in SOURCE


def test_parameterized_nvl_and_terminal_choices_match_via_actions():
    nvl = {"_tag": "nvl", "buttons": [
        {"label": "Ask Marcus", "actions": ["ChoiceReturn"], "action_strs": ["ChoiceReturn value=0"]},
        {"label": "Log", "actions": ["ShowMenu"], "action_strs": ["ShowMenu screen=history"]},
    ]}
    terminal = {"_tag": "echo_terminal_choice", "buttons": [
        {"label": "Ping ECHO-7", "actions": ["Return"], "action_strs": ["Return value='ping'"]},
        {"label": "Scroll", "actions": ["Function"], "action_strs": ["Function"]},
    ]}
    categorize()([nvl, terminal])
    assert nvl["buttons"][0].get("_category") == "choices"
    assert "_category" not in nvl["buttons"][1]
    assert terminal["buttons"][0].get("_category") == "choices"
    assert "_category" not in terminal["buttons"][1]
