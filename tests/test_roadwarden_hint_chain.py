"""A Roadwarden hint row is never promoted to a choice (seen at The Creepers).

A run offered a class-gated "(disabled)" hint as choice 1, "[knowledge] ...
(disabled)", with a pre-set that flips `at` to "knowledge". The screen draws
hints without an action, so a human cannot click it. This chains the real
menu augmenters (10, 20, 22, 25) and the undrawn-hint action transform (15) as
the shim runs them. Labels and conditions are invented.
"""
from pathlib import Path
import textwrap
from types import SimpleNamespace as NS

import pytest

from test_image_label_provenance import transforms

SOURCE = (Path(__file__).resolve().parents[1] / "roadwarden" / "roadwarden.rpy").read_text(encoding="utf-8")

HINT = u"To use the mushroom I must pick it at midday. (disabled)"
ENGINE_HINT = u"Nothing stops me from riding ahead. (disabled)"
CLIMB = u"Climb the creepers."
AUGMENTERS = ['_vnf_roadwarden_disable_hint_rows', '_vnf_roadwarden_augment_dice',
              '_vnf_roadwarden_drop_stale_hints', '_vnf_roadwarden_choice_filter']


def _undrawn_transform():
    start = SOURCE.index("        _vnf_rw_drawn_hints = ")
    end = SOURCE.index("        def _vnf_roadwarden_drop_choice_buttons(per_screen):", start)
    registered = {}
    namespace = {
        "_VNF_NATIVE_DICT_TYPE": dict,
        "_VNF_NATIVE_SET_TYPE": set,
        "_vnf_menu_active": lambda: True,
        "_vnf_rw_drop_image_names": transforms('roadwarden', ['_vnf_rw_drop_image_names'])[
            '_vnf_rw_drop_image_names'],
        "_vnf_normalize_quotes": lambda s: s,
        "_vnf_add_screen_transform": lambda fn, priority: registered.setdefault("screen", fn),
        "_vnf_add_action_transform": lambda fn, priority: registered.setdefault("action", fn),
    }
    exec(textwrap.dedent(SOURCE[start:end]), namespace)
    return registered["screen"], registered["action"]


def _promote(c, pre_sets, reason, reveal=False):
    c = dict(c)
    c["disabled"] = False
    c["_promoted"] = reason
    return c


def _run(raw, choices, value_map, next_idx, drawn=None):
    store = NS(at=0, at_unlock_knowledge=True, at_unlock_force=True, at_unlock_spell=False,
               scholar=True, midday=False)
    renpy = NS(python=NS(py_eval=lambda expr: eval(expr, {}, vars(store))), store=store)
    ns = transforms('roadwarden', AUGMENTERS + [
        '_vnf_rw_drop_image_names', '_vnf_roadwarden_condition_values',
        '_vnf_roadwarden_merge_class_toggles_enabled'],
        basestring=str,
        renpy=renpy, store=store, _vnf_is_mapping=lambda x: isinstance(x, dict),
        _vnf_log=lambda *a: None, _vnf_promote_choice=_promote, vnf_player=NS(),
        _VNF_RW_CHOICE_IMAGE_TAGS={},
        _ROADWARDEN_ATTITUDES={"friendly", "playful", "distanced", "intimidating", "vulnerable"},
        _ROADWARDEN_CLASS_ACTIONS={"force", "spell", "knowledge"})
    ctx = dict(raw_ast_items=raw, choices=choices, value_map=value_map, next_idx=next_idx,
               pre_sets={}, pre_resolve_steps={}, shared={})
    for name in AUGMENTERS:
        out = ns[name](ctx)
        if out is not None:
            ctx = out
    screen, action = _undrawn_transform()
    if drawn is not None:
        # The menu's NVL screen: its options and the hints it draws now.
        screen([{"_tag": "nvl", "buttons": [
            {"label": u"Ride on.", "actions": ["ChoiceReturn"]}] + [
            {"label": label, "actions": []} for label in drawn]}])
    rows = action([dict(source="choice", label=c["label"], disabled=c.get("disabled"),
                        caption=c.get("caption"), index=c.get("index"))
                   for c in ctx["choices"]], {})
    return ctx, rows


def _menu(hint_condition, hint_argument="at == 'knowledge'"):
    # What the shim builds: the hint is a sensitive ChoiceReturn (index 1),
    # the engine-insensitive hint and the class option carry their value.
    raw = [dict(ast_index=0, label=u"Caption", condition="True", item_kwargs={}),
           dict(ast_index=1, label=HINT, condition=hint_condition,
                item_kwargs={"condition": hint_argument}),
           dict(ast_index=2, label=ENGINE_HINT, condition="True", item_kwargs={}),
           dict(ast_index=3, label=CLIMB, condition="True",
                item_kwargs={"condition": "at == 'force'"})]
    choices = [dict(index=None, label=u"Caption", caption=True, disabled=False),
               dict(index=1, label=HINT, caption=False, disabled=False),
               dict(index=None, label=ENGINE_HINT, caption=False, disabled=True, _choice_value=2),
               dict(index=None, label=CLIMB, caption=False, disabled=True, _choice_value=3)]
    return raw, choices, {1: 1}, 2


def _selectable(ctx):
    return [(c["index"], c["label"]) for c in ctx["choices"]
            if not c.get("caption") and not c.get("disabled")]


def _listed_hints(rows):
    return [r["label"] for r in rows
            if r["disabled"] and not r.get("hidden") and not r.get("caption")]


def _assert_class_option_promoted(ctx):
    # The genuine engine-insensitive [force] option is still offered.
    assert _selectable(ctx) == [(1, u"[force] " + CLIMB)]
    assert ctx["pre_sets"] == {1: [("at", "force")]}
    assert ctx["value_map"] == {1: 3}


@pytest.mark.parametrize("hint_condition", ["True", "scholar"])
@pytest.mark.parametrize("drawn", [
    None,  # no menu buttons in the scrape: no evidence, keep every hint
    [u"To use the mushroom I must pick it at midday.", u"Nothing stops me from riding ahead."],
])
def test_class_gated_hint_is_a_listed_disabled_hint_never_a_choice(hint_condition, drawn):
    # That hint's shape ("True": the condition is only an item argument; "scholar":
    # behind an `if` clause too). Its toggle is not on (at=0). Before, the
    # class filter promoted it to choice 1 with a pre-set to [knowledge].
    ctx, rows = _run(*_menu(hint_condition), drawn=drawn)
    hint = [c for c in ctx["choices"] if HINT in c["label"]]
    assert [(c["label"], c["index"], c["disabled"], c["_keep_stale"], c["_rw_hint"])
            for c in hint] == [(u"[knowledge] " + HINT, None, True, True, True)]
    _assert_class_option_promoted(ctx)
    # Listed with the hints (Unavailable), matched to the screen's drawn text.
    assert _listed_hints(rows) == [u"[knowledge] " + HINT, ENGINE_HINT]


def test_a_hint_the_screen_does_not_draw_is_hidden():
    ctx, rows = _run(*_menu("True"), drawn=[u"Nothing stops me from riding ahead."])
    assert _listed_hints(rows) == [ENGINE_HINT]
    _assert_class_option_promoted(ctx)


def test_a_truly_stale_hint_is_still_dropped():
    # False under every toggle it names: no longer applies at all.
    ctx, rows = _run(*_menu("True", "at == 'knowledge' and midday"))
    assert not any(HINT[:20] in c["label"] for c in ctx["choices"])
    assert _listed_hints(rows) == [ENGINE_HINT]
    _assert_class_option_promoted(ctx)


def test_drawn_hint_with_inline_image_matches_the_tagged_row():
    screen, action = _undrawn_transform()
    screen([dict(_tag='nvl', buttons=[
        dict(label='Leave.', actions=['ChoiceReturn']),
        dict(label='<cointest> Cannot pay.', actions=['none'], _image_tags=['cointest']),
        dict(label='<literal> Different hint.', actions=['none'])])])
    rows = [dict(source='choice', label=label, disabled=True) for label in (
        '[cost] Cannot pay. (disabled)', 'Different hint. (disabled)')]
    assert _listed_hints(action(rows, {})) == ['[cost] Cannot pay. (disabled)']


@pytest.mark.parametrize('ending', ['a room', 'a meal'])
def test_live_hint_survives_a_stale_row_with_the_same_words(ending):
    prefix = 'I do not have enough dragon bones to pay for '
    stale = prefix + 'a room. (disabled)'
    live = prefix + ending + '. (disabled)'
    raw = [dict(ast_index=0, label=stale, condition='midday'),
           dict(ast_index=1, label=live, condition='not midday')]
    choices = [dict(index=1, label=live, caption=False, disabled=False),
               dict(index=None, label=stale, caption=False, disabled=True, _choice_value=0)]
    ctx, rows = _run(raw, choices, {1: 1}, 2)
    assert [c['_choice_value'] for c in ctx['choices']] == [1]
    assert _listed_hints(rows) == [live]


def test_stale_hint_filter_checks_only_the_matching_hint_index():
    calls = []

    def evaluate(expr):
        calls.append(expr)
        return False

    drop = transforms("roadwarden", ["_vnf_roadwarden_drop_stale_hints"],
                      basestring=str, renpy=NS(python=NS(py_eval=evaluate)))[
                          "_vnf_roadwarden_drop_stale_hints"]
    ordinary = dict(label="Continue", index=1)
    hint = dict(label=HINT, _rw_hint=True, _choice_value=1)
    ctx = dict(raw_ast_items=[dict(ast_index=0, condition="charge_coin()"),
                              dict(ast_index=1, condition="out_of_coins")],
               choices=[ordinary])
    assert drop(ctx) is None
    assert calls == []
    ctx["choices"].append(hint)
    assert drop(ctx)["choices"] == [ordinary]
    assert calls == ["out_of_coins"]


def test_a_drawn_hint_with_a_dice_icon_is_listed():
    raw, choices, value_map, next_idx = _menu("True", hint_argument="scholar")
    dice = u"[chance] " + HINT
    raw[1]["label"] = choices[1]["label"] = dice
    ctx, rows = _run(raw, choices, value_map, next_idx)
    assert dice in _listed_hints(rows)
    _assert_class_option_promoted(ctx)
