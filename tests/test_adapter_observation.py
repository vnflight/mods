"""Adapters observe a screen without running its code or dropping what it shows."""
import ast
from types import SimpleNamespace as NS

import pytest

from test_adapter_refusals_and_labels import echoes
from test_inventory_scan_registration import scan_pipeline
from test_lltq_agent_views import load, week_store
from test_roadwarden_shim_api import SOURCE, module

CONSTANTS = {'_ROADWARDEN_CLASS_ACTIONS', '_ROADWARDEN_ATTITUDES', '_ROADWARDEN_AT_RESET_VALUES',
             '_VNF_RW_OVERLAY_SCREENS'}


def rw(names, ns):
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef) and n.name in names
             or isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', None) in CONSTANTS]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns


def class_menu(merge=True, **values):
    store = NS(at_unlock_force=True, at_unlock_spell=False, at_unlock_knowledge=False, **values)
    return store, rw({
        '_vnf_roadwarden_merge_class_toggles_enabled', '_vnf_roadwarden_nvl_button_cleanup',
        '_vnf_roadwarden_choice_filter', '_vnf_roadwarden_condition_values',
    }, dict(store=store, renpy=NS(store=store, python=NS(py_eval=lambda s: eval(s, {}, vars(store)))),
            vnf_player=NS(roadwarden_merge_class_toggles=merge), _vnf_log=lambda *a: None, basestring=str,
            _vnf_promote_choice=lambda c, steps, reason, reveal=False: dict(c, disabled=False)))


@pytest.mark.parametrize('values', [dict(at=0), {}])
def test_only_listed_rows_have_their_condition_evaluated(values):
    store, ns = class_menu(**values)
    calls = []
    store.helper = lambda name: calls.append(name) or True
    ns['_vnf_roadwarden_choice_filter'](dict(
        raw_ast_items=[
            dict(ast_index=0, item_kwargs=dict(condition='helper("listed")')),
            dict(ast_index=1, condition='False', item_kwargs=dict(condition='helper("left out") and at == "force"')),
            dict(ast_index=2, item_kwargs=dict(condition='helper("greyed") and at == "force"'))],
        choices=[dict(index=1, label='Leave', disabled=False, caption=False),
                 dict(index=None, label='Lift it', disabled=True, caption=False, _choice_value=2)],
        value_map={1: 0}, next_idx=2, pre_sets={}, shared={}))
    assert set(calls) == {'listed', 'greyed'}
    assert ('at' in vars(store)) is ('at' in values)


@pytest.mark.parametrize('merge,at,shown', [
    (False, 'force', True), (False, 0, False), (False, 'friendly', False), (True, 'force', False)])
def test_the_reset_of_a_manually_used_class_ability_stays_listed(merge, at, shown):
    _store, ns = class_menu(merge, at=at)
    row, = ns['_vnf_roadwarden_nvl_button_cleanup'](
        [dict(source='button', screen='nvl', label='[force]', action_strs=['SetField field=at value=0'])], {})
    assert (not row.get('hidden')) is shown and bool(row.get('promoted')) is shown


def test_an_item_page_during_a_scan_shows_the_scan_progress(monkeypatch):
    p = scan_pipeline(monkeypatch)
    pauses = []
    ns = rw({'_vnf_roadwarden_overlay_guard', '_vnf_roadwarden_inventory_transform'}, p.ns)
    ns['_vnf_pause_autoskip'] = pauses.append

    def scrape():
        del pauses[:]
        screen = dict(_tag='menu', texts=[], choices=[], value_map={}, buttons=[])
        ns['_vnf_walk_screen'](p.native.owner, screen)
        ns['_vnf_roadwarden_inventory_transform']([screen])
        ns['_vnf_roadwarden_overlay_guard']([screen])
        return screen

    p.dispatch('scan')
    p.tick()  # The first item's page is open.
    assert p.store.inventoryscreenmode == 'details'
    page = scrape()
    assert page['_tag'] == 'inventory' and page['buttons'] == [] and pauses == ['overlay_screen']
    assert page['texts'] == ['Inventory scan in progress (0/2)...']
    p.finish()
    assert p.events[-1]['success']


@pytest.mark.parametrize('stored', [True, False])
@pytest.mark.parametrize('order', [('echo_terminal_choice',), ('echo_terminal_choice', 'echo_terminal_live'),
                                   ('echo_terminal_live', 'echo_terminal_choice')])
def test_the_terminal_question_is_told_once_with_its_answers(order, stored):
    store = NS(echo_terminal_rows=[dict(who='A', text='Pick a route.')]) if stored else NS()
    ns = echoes(['_vnf_eot_terminal_choice_scrape', '_vnf_eot_set_terminal_rows', '_vnf_eot_terminal_store_rows',
                 '_vnf_eot_terminal_row_text', '_vnf_eot_terminal_stable_rows',
                 '_vnf_eot_terminal_complete_last_row'],
                renpy=NS(store=store), _vnf_is_mapping=lambda x: isinstance(x, dict), _vnf_substitute=lambda x: x)
    screens = ns['_vnf_eot_terminal_choice_scrape']([
        dict(_tag=tag, texts=['Pick a route.'], buttons=[dict(label='Go', actions=['Return'])])
        if tag == 'echo_terminal_choice' else dict(_tag=tag, texts=[], buttons=[]) for tag in order])
    assert [b['label'] for scr in screens for b in scr['buttons']] == ['Go']
    texts = [(scr['_tag'], text) for scr in screens for text in scr['texts']]
    assert texts == [(sorted(order)[-1], '[A] Pick a route.' if stored else 'Pick a route.')]


def test_progress_at_the_title_does_not_report_the_last_run():
    store = week_store(3, poison=35)
    ns = load(store)
    assert ns['_vnf_lltq_progress']()['phase'] == 'week_3'
    store.main_menu = True
    ns['_vnf_lltq_forget_timeline'](dict(type='left_to_title'))
    assert ns['_vnf_lltq_progress']() == {'phase': 'title'}
    assert not ns['_vnf_lltq_week_start']
