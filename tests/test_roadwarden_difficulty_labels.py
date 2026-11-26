"""Advanced difficulty labels leave selection and unavailability markers to core.

Core appends "(selected)" and renders unavailable rows as "-: ... (disabled)";
the adapter added both again ("(selected) (selected)", "-: -:", Nov 4 2026).
"""
from pathlib import Path
import textwrap

SOURCE = (Path(__file__).resolve().parents[1] / "roadwarden" / "roadwarden.rpy").read_text(encoding="utf-8")


def _transform():
    start = SOURCE.index("        _VNF_ROADWARDEN_DIFFICULTY_FIELDS = {")
    end = SOURCE.index("        _vnf_add_screen_transform(\n            _vnf_roadwarden_difficulty_transform", start)
    namespace = {}
    exec(textwrap.dedent(SOURCE[start:end]), namespace)
    return namespace["_vnf_roadwarden_difficulty_transform"]


def _button(label, field=None, selected=False, null=False):
    return {"label": label, "is_selected": selected,
            "actions": ["NullAction"] if null else ["SetField"],
            "action_strs": [] if null else ["SetField field=%s value=1" % field]}


def test_advanced_labels_name_the_setting_without_core_markers():
    screen = {"_tag": "difficultypick", "texts": ["Pick difficulty mode."], "buttons": [
        _button("(switch to preset options)"),
        _button("40 days", "difficultypick_advanced_world_deadline", selected=True),
        _button("30 days", "difficultypick_advanced_world_deadline"),
        _button("select no time limit to unlock", null=True),
        _button("Proceed")]}
    labels = [b["label"] for b in _transform()([screen])[0]["buttons"]]
    assert labels == ["(switch to preset options)", "Time limit: 40 days", "Time limit: 30 days",
                      "Easier quests (select no time limit to enable)", "Proceed"]
    assert screen["buttons"][1]["is_selected"] is True
