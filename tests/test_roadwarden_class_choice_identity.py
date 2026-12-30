"""Class hints use retained native choice identity, never displayed label ties."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest

from test_roadwarden_shim_api import module, SOURCE
from paired_core import core_root

CORE = Path(core_root())
sys.path[:0] = [str(CORE / 'tests'), str(CORE / 'src')]
from test_shim_static import load_shim_functions


def filter_choices(raw, choices, value_map=None, **flags):
    store = SimpleNamespace(at=0, at_unlock_force=True, at_unlock_spell=False,
                            at_unlock_knowledge=False)
    vars(store).update(flags)
    ns = dict(renpy=SimpleNamespace(store=store,
                 python=SimpleNamespace(py_eval=lambda text: eval(text, {}, vars(store)))),
              store=store, _vnf_log=lambda *a: None,
              _ROADWARDEN_CLASS_ACTIONS={'force', 'spell', 'knowledge'},
              _ROADWARDEN_ATTITUDES={'friendly'},
              _vnf_roadwarden_merge_class_toggles_enabled=lambda: True)
    ns = load_shim_functions('_vnf_promote_choice', namespace=ns)
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef)
             and n.name in ('_vnf_roadwarden_choice_filter', '_vnf_roadwarden_condition_values')]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    ctx = dict(raw_ast_items=raw, choices=choices, value_map=value_map or {}, pre_sets={}, shared={})
    ns['_vnf_roadwarden_choice_filter'](ctx)
    assert store.at == flags.get('at', 0)
    return ctx


def raw(index, condition, label='Identical'):
    return dict(ast_index=index, label=label, item_kwargs={'condition': condition})


def choice(index, label='Identical'):
    return dict(index=None, disabled=True, caption=False, label=label, _choice_value=index)


def test_duplicate_labels_do_not_promote_the_wrong_class_branch():
    result = filter_choices([raw(0, "at == 'force'"), raw(1, "at == 'spell'")],
                            [choice(0), choice(1)])
    assert len(result['choices']) == 1
    assert result['choices'][0]['disabled'] is False
    assert result['value_map'] == {1: 0}
    assert result['pre_sets'] == {1: [('at', 'force')]}


def test_interpolated_or_adapter_label_does_not_lose_native_class_identity():
    result = filter_choices([raw(7, "at == 'force'", 'Push [object]')],
                            [choice(7, 'Push the door')])
    assert result['value_map'] == {1: 7}
    assert result['choices'][0]['label'] == '[force] Push the door'


@pytest.mark.parametrize('toggle', ['force', 'friendly'])
def test_sensitive_action_hidden_by_screen_condition_declares_reveal(toggle):
    row = dict(index=1, label='Owned option', disabled=False, caption=False)
    result = filter_choices([raw(7, "at == '" + toggle + "'")], [row], value_map={1: 7})
    policy = result['choices'][0]['_choice_policy']
    assert policy['source'] == 'adapter_promoted' and policy['reveal'] is True
    assert policy['pre_sets'] == (('at', toggle),)


def test_missing_native_identity_never_falls_back_to_label():
    row = choice(None)
    result = filter_choices([raw(0, "at == 'force'")], [row])
    assert result['choices'] == [row] and row['disabled'] is True
    assert result['value_map'] == {} and result['pre_sets'] == {}


def test_substring_in_other_condition_is_not_a_class_requirement():
    row = choice(0)
    result = filter_choices([raw(0, "combat_force")], [row], combat_force=True)
    assert result['choices'] == [row] and row['disabled'] is True
    assert result['value_map'] == {} and result['pre_sets'] == {}


def test_comparison_text_inside_a_string_is_not_a_requirement():
    row = choice(0)
    result = filter_choices([raw(0, '"at == \'force\'"')], [row])
    assert result['choices'] == [row] and row['disabled'] is True
    assert result['value_map'] == {} and result['pre_sets'] == {}


@pytest.mark.parametrize('condition', ["not (at == 'force')", "at == 'force' or True"])
def test_optional_or_negated_class_comparison_is_not_a_requirement(condition):
    row = choice(0)
    result = filter_choices([raw(0, condition)], [row])
    assert result['choices'] == [row] and row['disabled'] is True
    assert result['value_map'] == {} and result['pre_sets'] == {}


def test_attitude_discovery_keeps_comparisons_inside_conditional_expressions():
    result = filter_choices([raw(0, "at == 'friendly' if True else False")], [choice(0)])
    assert result['shared']['attitude_vals'] == {'friendly'}


def test_promoted_row_runs_captured_return_after_setup_through_paired_shim(tmp_path, monkeypatch):
    from test_modal_reachability import engine
    from test_choice_provenance import install_recorded_action_list
    monkeypatch.chdir(tmp_path)
    e = engine()
    ns, r = e.ns, e.ns['renpy']
    ns['vnf_player'].auto_skip_single_choice = False
    action = type(e.p.action)(0)
    action.label, action.location = 'Break the door', e.p.contexts[-1].current
    action.sensitive = False
    action.get_sensitive = lambda: False
    r.store.at, r.store.autosave_counter = 0, 0
    rendered_action = install_recorded_action_list(ns, action, r.store)
    def native(items, screen='nvl'):
        root = e.add('nvl', label='Break the door')
        root.scope['items'] = [('Break the door', action)]
        root.child.action, root.child.sensitive = rendered_action, False
        menu = ns['_vnf_current_menu_context'][0]
        disabled = dict(menu['choices'][0], disabled=True, index=None, _choice_value=0)
        result = filter_choices([raw(0, "at == 'force'")], [disabled])
        menu.update(choices=result['choices'], value_map=result['value_map'], pre_sets=result['pre_sets'])
        plan = ns['_vnf_plan_choice'](menu, 1)
        assert plan['source'] == 'adapter_promoted' and plan['error'] is None
        assert r.store.at == 0
        ns['_vnf_run_menu_choice'](0, plan=plan)
        assert r.store.at == 'force' and e.p.ends == [0]
        assert r.store.autosave_counter == 1
        return 0
    # This stand-in models the SDK renderer, not a game-defined fallback.
    ns['_vnf_sdk_display_menu'] = ns['_vnf_original_display_menu'] = native
    r.exports.has_screen = lambda name: name == 'nvl'
    ns['_vnf_make_menu_wrapper'](native)([('Break the door', 0)], screen='nvl')


@pytest.mark.parametrize('finish', ['selected', 'still_hidden', 'native_error'])
def test_recorded_hidden_class_row_reveals_through_real_adapter_and_delegation(tmp_path, monkeypatch, finish):
    from test_modal_reachability import engine
    from test_choice_provenance import RECORDED_SHAPES, install_recorded_action_list
    from test_shim_static import exec_shim_nodes, shim_nodes
    from test_visible_action_scrape import Button
    monkeypatch.chdir(tmp_path)
    shape = RECORDED_SHAPES[0]
    e = engine()
    ns, r = e.ns, e.ns['renpy']
    exec_shim_nodes(shim_nodes('_vnf_begin_observation', '_vnf_focus_snapshot_is_current',
                              '_vnf_apply_menu_augmenters'), ns)
    ns['vnf_player'].auto_skip_single_choice = False
    r.store.at, r.store.autosave_counter = 0, 0
    target, leave = type(e.p.action)(0), type(e.p.action)(1)
    for action, label in ((target, 'Break the door'), (leave, 'Leave')):
        action.label, action.location = label, e.p.contexts[-1].current
    target.get_sensitive = lambda: not shape['native_disabled']
    r.exports.is_sensitive = lambda action: action.get_sensitive() if hasattr(action, 'get_sensitive') else True
    draws = []
    r.restart_interaction = lambda: draws.append(True)
    def augment(ctx):
        result = filter_choices([raw(0, shape['adapter_condition']), dict(ast_index=1, item_kwargs={})],
                                ctx['choices'], value_map=ctx['value_map'])
        ctx.update(choices=result['choices'], value_map=result['value_map'],
                   next_idx=result['next_idx'], pre_sets=result['pre_sets'], shared=result['shared'])
        return ctx
    ns['_vnf_menu_augmenters'][:] = [(50, augment)]
    ns['_vnf_raw_menu_items'][0] = [raw(0, shape['adapter_condition']), dict(ast_index=1, item_kwargs={})]
    def native(items, screen='nvl'):
        root = e.add(screen, label='Leave')
        root.scope['items'] = items
        root.child.action = leave
        menu = ns['_vnf_current_menu_context'][0]
        req = ns['_vnf_request']
        req.action_nonce = 'recorded-class'
        ns['_vnf_begin_observation'](1)
        ns['_vnf_finish_observation']()
        assert all(getattr(r.store, field) == value for field, value in shape['visible_when'].items()), (
            str(menu['choices']), str(menu['value_map']), str(e.p.events[-2:]))
        assert draws and not e.p.ends and r.store.autosave_counter == 0
        if finish != 'still_hidden':
            actions = install_recorded_action_list(ns, target, r.store, shape)
            widget = Button('Drawn class row', actions)
            widget.sensitive = not shape['native_disabled']
            root.children.append(widget)
        if finish == 'native_error':
            def fail(action, owner, **kwargs):
                raise ValueError('Owned execution failure')
            ns['_vnf_run_button_action'] = fail
        r.display.focus.focus_list = []
        if finish == 'native_error':
            # A game's error still reaches Ren'Py after the failed receipt and
            # setup restoration. Scheduling/refusal does not swallow it.
            with pytest.raises(ValueError, match='Owned execution failure'):
                ns['_vnf_finish_observation']()
        else:
            ns['_vnf_finish_observation']()
        receipts = [event for event in e.p.events if event.get('nonce') == 'recorded-class'
                    and event.get('execution_pending') is False]
        assert len(receipts) == 1
        assert receipts[0]['success'] is (finish == 'selected'), receipts[0].get('error')
        assert e.p.ends == ([0] if finish == 'selected' else [])
        assert r.store.at == ('force' if finish == 'selected' else 0)
        assert r.store.autosave_counter == (shape['set_value'] if finish == 'selected' else 0)
        if finish != 'selected':
            assert 'Choice setup restored (at)' in receipts[0]['error']
        return 0 if finish == 'selected' else 1
    # The custom NVL renderer delegates to this SDK display-menu stand-in.
    ns['_vnf_sdk_display_menu'] = ns['_vnf_original_display_menu'] = native
    r.exports.has_screen = lambda name: name == shape['screen']
    delegate = ns['_vnf_make_menu_wrapper'](native)
    def custom(items):
        return delegate([('Drawn ' + label, action) for label, action in items], screen=shape['screen'])
    ns['_vnf_make_menu_wrapper'](custom, public_name='nvl_menu')([('Break the door', target), ('Leave', leave)])


@pytest.mark.parametrize('skill', ['force', 'spell', 'knowledge'])
def test_reachable_chance_row_gets_its_own_class_setup(skill):
    condition = "at == '%s'" % skill
    rows = [raw(0, condition), raw(1, condition), raw(2, condition + ' and False'),
            raw(3, 'True')]
    choices = [choice(0, 'Lift the beam.')] + [choice(i, '[chance] Kick the gate.') for i in (1, 2, 3)]
    result = filter_choices(rows, choices, **{'at_unlock_' + skill: True})
    assert result['value_map'] == {1: 0, 2: 1}
    assert result['pre_sets'][2] == [('at', skill)]
    promoted = result['choices'][1]
    assert promoted['label'] == '[%s] [chance] Kick the gate.' % skill
    assert not promoted['disabled'] and promoted['_choice_policy']['reveal']


def test_locked_chance_row_is_not_offered():
    result = filter_choices([raw(0, "at == 'spell'")], [choice(0, '[chance] Cast.')])
    assert not result['choices'] and not result['pre_sets']


@pytest.mark.parametrize('sibling', ['friendly', 'force'])
def test_ordinary_choice_keeps_current_attitude_without_setup(sibling):
    rows = [raw(0, 'fish > 0'), raw(1, "at == '%s'" % sibling)]
    choices = [dict(index=i, label=label, disabled=False, caption=False)
               for i, label in enumerate(['Offer fish.', 'Go on.'], 1)]
    result = filter_choices(rows, choices, {1: 0, 2: 1}, at='friendly', fish=1)
    assert result['pre_sets'] == {2: [('at', sibling)]}
    assert '_attitude' not in result['choices'][0]
    assert '_choice_policy' not in result['choices'][0]


@pytest.mark.parametrize("condition", ["fish > 0 or not (at == 'friendly')",
                                       "fish > 0 or at == 'friendly'",
                                       "at == 'friendly' and fish > 0"])
def test_only_required_attitude_can_replace_its_selector(condition):
    from test_image_label_provenance import transforms
    result = filter_choices([raw(0, condition)],
                            [dict(index=1, label="Offer fish.", disabled=False, caption=False)],
                            {1: 0}, at="friendly", fish=1)
    ns = transforms("roadwarden", ["_vnf_extract_at_value", "_vnf_roadwarden_promote_attitudes"],
                    _ROADWARDEN_ATTITUDES={"friendly"})
    actions = [dict(result["choices"][0], source="choice"),
               dict(source="button", label="[attitude: friendly]",
                    action_strs=["SetField field=at value=friendly"])]
    rows = ns["_vnf_roadwarden_promote_attitudes"](
        actions, dict(has_choices=True, shared=result["shared"])) or actions
    if condition.startswith("at =="):
        assert result["pre_sets"] == {1: [("at", "friendly")]}
        assert rows[1]["hidden"] is True
    else:
        assert result["pre_sets"] == {}
        assert "_attitude" not in rows[0]
        assert rows[1]["source"] == "button" and not rows[1].get("hidden")
