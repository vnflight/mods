"""Hint rows Roadwarden's NVL screen does not draw are not listed (live probe).

Shapes from the live probe: every "(disabled)" hint reaches the screen as a
sensitive menu item; the screen draws the applicable ones as action-less
buttons without the suffix and leaves the rest out. Game text is replaced.
"""
from pathlib import Path
import textwrap

SOURCE = (Path(__file__).resolve().parents[1] / "roadwarden" / "roadwarden.rpy").read_text(encoding="utf-8")


def _load(menu_active=True):
    start = SOURCE.index("        _vnf_rw_drawn_hints = ")
    end = SOURCE.index("        def _vnf_roadwarden_drop_choice_buttons(per_screen):", start)
    registered = {}
    namespace = {
        "_VNF_NATIVE_DICT_TYPE": dict,
        "_VNF_NATIVE_SET_TYPE": set,
        "_vnf_menu_active": lambda: menu_active,
        "_vnf_normalize_quotes": lambda s: s.replace("’", "'"),
        "_vnf_add_screen_transform": lambda fn, priority: registered.setdefault("screen", fn),
        "_vnf_add_action_transform": lambda fn, priority: registered.setdefault("action", fn),
    }
    exec(textwrap.dedent(SOURCE[start:end]), namespace)
    return registered["screen"], registered["action"]


def _nvl(*buttons):
    return [{"_tag": "nvl", "buttons": list(buttons)}]


def _option(label, value):
    return {"label": label, "actions": ["ChoiceReturn", "SetField"],
            "action_strs": ["ChoiceReturn value=%d label=%s" % (value, label)]}


def _drawn_hint(label):
    return {"label": label, "actions": [], "action_strs": [], "_category": "info"}


def _hint(label):
    return {"source": "choice", "label": label, "disabled": True, "caption": False}


def _visible(actions):
    return [a["label"] for a in actions if not a.get("hidden")]


def test_an_undrawn_hint_is_hidden_and_a_drawn_one_stays():
    screen, action = _load()
    screen(_nvl(_option("Go to the well.", 6), _drawn_hint("Your clothes need no washing.")))
    rows = [{"source": "choice", "label": "Go to the well.", "disabled": False},
            _hint("Your clothes need no washing. (disabled)"),
            _hint("It is too dark to pick berries. (disabled)"),
            _hint("Someone is waiting for a later quest step. (disabled)")]
    assert _visible(action(rows, {})) == ["Go to the well.", "Your clothes need no washing. (disabled)"]


def test_prefixes_quotes_and_requirement_notes_still_match():
    screen, action = _load()
    screen(_nvl(_option("Leave.", 1), _drawn_hint("It’s too late to ask about work."),
                _drawn_hint("Too tired to help. (Required vitality: 2)")))
    rows = [_hint("[cost] It's too late to ask about work. (disabled)"),
            _hint("[cost] Too tired to help. (Required vitality: 2) (disabled)")]
    assert not any(a.get("hidden") for a in action(rows, {}))


def test_without_the_menu_renderer_nothing_is_hidden():
    # A scrape that does not show the menu's own buttons proves nothing.
    screen, action = _load()
    screen(_nvl(_drawn_hint("Unrelated text.")))
    rows = [_hint("Not drawn. (disabled)")]
    assert not action(rows, {})[0].get("hidden")
    screen, action = _load(menu_active=False)
    screen(_nvl(_option("Leave.", 1)))
    assert not action([_hint("Not drawn. (disabled)")], {})[0].get("hidden")


def test_only_suffixed_disabled_choice_rows_are_touched():
    screen, action = _load()
    screen(_nvl(_option("Leave.", 1)))
    rows = [{"source": "choice", "label": "Locked choice", "disabled": True, "caption": False},
            {"source": "button", "label": "Sleep (disabled)", "disabled": True},
            {"source": "choice", "label": "A caption. (disabled)", "disabled": True, "caption": True}]
    assert not any(a.get("hidden") for a in action(rows, {}))
