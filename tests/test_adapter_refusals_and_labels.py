"""Adapter refusals and label fixes. Names, items and lines are invented.

- Adapter refusals come from the shim's _vnf_refusal with a reason the paired
  core's table calls a refusal; no adapter builds success=False by hand, and an
  inventory/stats getter never turns a failed lookup into "no items, no stats".
- Echoes keeps a terminal line the game repeats.
- The Roadwarden shop shows each offer's description, a character-sheet
  modifier of any size is kept, and the work screen reads its status icons
  with the same parser as the rest screen.
"""
import ast
from copy import deepcopy
import re
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from paired_core import core_root
from test_image_label_provenance import transforms
from test_roadwarden_shim_api import module, SOURCE

ROOT = Path(__file__).resolve().parents[1]
CORE = Path(core_root())
sys.path[:0] = [str(CORE / 'tests'), str(CORE / 'src')]
from test_shim_static import function_node, parse_shim_python
from vnflight.shim_schema import reason_category


def adapter_trees():
    for path in sorted(ROOT.glob('*/*.rpy')):
        source = path.read_text(encoding='utf-8')
        for block in re.split(r'^init [^\n]+python:\n', source, flags=re.MULTILINE)[1:]:
            block = block.split('\ninit ', 1)[0]
            yield path, ast.parse('\n'.join(line[4:] if line.startswith('    ') else line
                                            for line in block.splitlines()))


def _false(node):
    return isinstance(node, ast.Constant) and node.value is False


def test_no_adapter_builds_a_failure_result_by_hand():
    found = []
    for path, tree in adapter_trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                hit = any(isinstance(k, ast.Constant) and k.value == 'success' and _false(v)
                          for k, v in zip(node.keys, node.values))
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'dict':
                hit = any(k.arg == 'success' and _false(k.value) for k in node.keywords)
            else:
                continue
            if hit:
                found.append((path.name, node.lineno))
    assert found == []


def test_every_adapter_refusal_names_a_refusal_reason_of_the_paired_core():
    reasons = set()
    for path, tree in adapter_trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, 'id', None) == '_vnf_refusal':
                assert isinstance(node.args[0], ast.Constant), (path.name, node.lineno)
                reasons.add(node.args[0].value)
    assert reasons and {r: reason_category(r) for r in reasons} == dict.fromkeys(reasons, 'refused')


def test_observation_hooks_have_no_handler_that_returns_or_swallows():
    # Inventory/stats getters, progress checkers and interpreters, and the
    # summary helpers they build on: the shim logs a raise and keeps the last
    # sample, so a handler must not turn an error into "nothing" (an empty
    # sample, no summary). A handler that sets one field's fallback is fine.
    hooks = {}
    for path, tree in adapter_trees():
        fns = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        names = {'_vnf_get_inventory_stats'} | {name for name in fns if 'summary' in name}
        for call in ast.walk(tree):
            if (isinstance(call, ast.Call) and getattr(call.func, 'id', None) in (
                    '_vnf_add_progress_checker', '_vnf_set_progress_interpreter')
                    and isinstance(call.args[0], ast.Name)):
                names.add(call.args[0].id)
        for name in names & set(fns):
            hooks[(path.name, name)] = fns[name]
    assert sum(name == '_vnf_get_inventory_stats' for _, name in hooks) == 3
    assert ('long_live_the_queen.rpy', '_vnf_lltq_skill_summary') in hooks
    assert ('roadwarden_progress.rpy', '_rw_hidden_stats') in hooks
    for key, fn in hooks.items():
        for handler in (n for n in ast.walk(fn) if isinstance(n, ast.ExceptHandler)):
            swallows = all(isinstance(n, ast.Pass) for n in handler.body)
            assert not swallows and not any(isinstance(n, ast.Return) for n in ast.walk(handler)), (
                key, handler.lineno)


def refusal_ns(**namespace):
    node = function_node(parse_shim_python(), '_vnf_refusal')
    exec(compile(ast.Module(body=[node], type_ignores=[]), 'vnflight.rpy', 'exec'), namespace)
    namespace.setdefault('_vnf_text', lambda value, default=u'': u'{}'.format(value) or default)
    return namespace


def refused(result, reason):
    assert result['success'] is False and result['reason'] == reason
    assert result['execution_applied'] is False and result['error']
    return result['error']


def rw(names, **namespace):
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns = refusal_ns(_CONTROL_EXCEPTIONS=(KeyboardInterrupt,), _VNF_NATIVE_DICT_TYPE=dict,
                    _VNF_NATIVE_LIST_TYPE=list, **namespace)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns


@pytest.mark.parametrize('case,reason', [('busy', 'action_in_flight'), ('broken', 'precheck_failed'),
                                         ('empty', 'control_unavailable')])
def test_inventory_scan_refusals(case, reason):
    def views():
        if case == 'broken':
            raise RuntimeError('no screen')
        return []
    ns = rw({'_vnf_rw_cmd_inventory_scan'}, _vnf_inv_scan_active=[case == 'busy'], _vnf_inv_scan_views=views)
    error = refused(ns['_vnf_rw_cmd_inventory_scan']('inventory_scan', {}), reason)
    assert case != 'broken' or 'no screen' in error


def test_confirm_hook_check_failure_is_a_refusal():
    def pending():
        raise RuntimeError(u'caf\xe9 screen')
    ns = rw({'_vnf_roadwarden_after_input_text'}, _vnf_native_pending=pending)
    error = refused(ns['_vnf_roadwarden_after_input_text']('after_input_text', {}), 'precheck_failed')
    assert u'caf\xe9 screen' in error


def rw_modify(debug, **store):
    return rw({'_vnf_apply_inventory_changes', '_vnf_apply_stats_changes', '_vnf_roadwarden_inventory_catalog'},
              _vnf_operator_debug_enabled=lambda: debug, vnf_player=NS(stat_mode='normal'),
              renpy=NS(store=NS(**store)))


@pytest.mark.parametrize('fn', ['_vnf_apply_inventory_changes', '_vnf_apply_stats_changes'])
def test_roadwarden_debug_writes_without_the_marker_are_refused(fn):
    refused(rw_modify(False)[fn]([]), 'command_not_permitted')


def test_roadwarden_invalid_debug_writes_change_nothing():
    ns = rw_modify(True, item_rations=1, pc_hp=2, mana=1)
    store = ns['renpy'].store
    refused(ns['_vnf_apply_inventory_changes']([
        dict(action='add', item='item_rations', amount=1), dict(action='add', item='item_nothing')]),
        'invalid_arguments')
    refused(ns['_vnf_apply_stats_changes']({'pc_hp': 4, 'mana': 'lots'}), 'invalid_arguments')
    assert 'rejected pc_lies' in refused(ns['_vnf_apply_stats_changes']({'pc_lies': 1}), 'invalid_arguments')
    assert (store.item_rations, store.pc_hp, store.mana) == (1, 2, 1)
    result = ns['_vnf_apply_stats_changes']({'pc_hp': 4, 'pc_lies': 1})
    assert result == {'success': True, 'message': 'Stats: set pc_hp=4; rejected pc_lies'}
    assert store.pc_hp == 4


def echoes(names, **namespace):
    return transforms('echoes_of_tomorrow', names, **refusal_ns(basestring=str, **namespace))


def test_echoes_invalid_debug_writes_change_nothing():
    store = NS(evidence_log=['A lead'], trust_signal=0, blocked_signal=False)
    gated = echoes(['_vnf_apply_inventory_changes', '_vnf_apply_stats_changes'],
                   renpy=NS(store=store), _vnf_is_mapping=lambda v: isinstance(v, dict),
                   _vnf_operator_debug_enabled=lambda: False)
    refused(gated['_vnf_apply_inventory_changes']([dict(action='add', item='B lead')]), 'command_not_permitted')
    refused(gated['_vnf_apply_stats_changes']({'trust_signal': 1}), 'command_not_permitted')
    assert store.evidence_log == ['A lead'] and store.trust_signal == 0

    ns = echoes(['_vnf_apply_inventory_changes', '_vnf_apply_stats_changes'],
                renpy=NS(store=store), _vnf_is_mapping=lambda v: isinstance(v, dict),
                _vnf_operator_debug_enabled=lambda: True)
    class Unprintable(object):
        def __str__(self):
            raise ValueError('unprintable')
    refused(ns['_vnf_apply_inventory_changes']([dict(action='add', item='B lead'),
                                                dict(action='remove', item=Unprintable())]), 'invalid_arguments')
    refused(ns['_vnf_apply_stats_changes']({'trust_signal': 'high'}), 'invalid_arguments')
    refused(ns['_vnf_apply_stats_changes']({'trust_signal': True}), 'invalid_arguments')
    refused(ns['_vnf_apply_stats_changes']({'blocked_signal': 'false'}), 'invalid_arguments')
    assert store.evidence_log == ['A lead'] and store.trust_signal == 0 and store.blocked_signal is False
    assert ns['_vnf_apply_inventory_changes']([dict(action='add', item='B lead')])['success'] is True
    assert store.evidence_log == ['A lead', 'B lead']
    assert ns['_vnf_apply_inventory_changes']([dict(action='remove', item='')])['success'] is True
    assert store.evidence_log == ['A lead', 'B lead']  # No name matches no evidence.
    assert ns['_vnf_apply_inventory_changes']([dict(action='remove', item='B lead')])['success'] is True
    assert store.evidence_log == ['A lead']
    assert ns['_vnf_apply_stats_changes']({'trust_signal': 2, 'blocked_signal': True})['success'] is True
    assert store.trust_signal == 2 and store.blocked_signal is True
    refused(echoes(['_vnf_apply_inventory_changes'], renpy=NS(store=NS()),
                   _vnf_operator_debug_enabled=lambda: True)['_vnf_apply_inventory_changes']([]),
            'operation_unavailable')


def test_roadwarden_stats_modify_stat_mode_fallback_and_type_checks():
    store = NS(pc_hp=2, pc_lies=0)
    # Missing stat_mode fails closed to normal (allows pc_hp, rejects debug-only pc_lies).
    ns_missing = rw(['_vnf_apply_stats_changes'], renpy=NS(store=store), vnf_player=NS(),
                    _vnf_operator_debug_enabled=lambda: True)
    refused(ns_missing['_vnf_apply_stats_changes']({'pc_lies': 3}), 'invalid_arguments')
    refused(ns_missing['_vnf_apply_stats_changes']({'pc_hp': True}), 'invalid_arguments')
    assert store.pc_hp == 2 and store.pc_lies == 0
    assert ns_missing['_vnf_apply_stats_changes']({'pc_hp': 4})['success'] is True
    assert store.pc_hp == 4

    # Explicit debug stat_mode enables internal stat writes.
    ns_debug = rw(['_vnf_apply_stats_changes'], renpy=NS(store=store), vnf_player=NS(stat_mode='debug'),
                  _vnf_operator_debug_enabled=lambda: True)
    assert ns_debug['_vnf_apply_stats_changes']({'pc_lies': 3})['success'] is True
    assert store.pc_lies == 3


@pytest.mark.parametrize('bad_value', [1.9, 2.7, '3', '4', float('inf'), float('nan'), True, False])
def test_stats_modify_rejects_non_integral_floats_and_numeric_strings(bad_value):
    rw_store = NS(pc_hp=2)
    rw_ns = rw(['_vnf_apply_stats_changes'], renpy=NS(store=rw_store), vnf_player=NS(stat_mode='normal'),
               _vnf_operator_debug_enabled=lambda: True)
    refused(rw_ns['_vnf_apply_stats_changes']({'pc_hp': bad_value}), 'invalid_arguments')
    assert rw_store.pc_hp == 2

    eot_store = NS(trust_signal=0)
    eot_ns = echoes(['_vnf_apply_stats_changes'], renpy=NS(store=eot_store),
                    _vnf_is_mapping=lambda v: isinstance(v, dict),
                    _vnf_operator_debug_enabled=lambda: True)
    refused(eot_ns['_vnf_apply_stats_changes']({'trust_signal': bad_value}), 'invalid_arguments')
    assert eot_store.trust_signal == 0


def test_stats_modify_accepts_whole_number_float_and_int():
    rw_store = NS(pc_hp=2)
    rw_ns = rw(['_vnf_apply_stats_changes'], renpy=NS(store=rw_store), vnf_player=NS(stat_mode='normal'),
               _vnf_operator_debug_enabled=lambda: True)
    assert rw_ns['_vnf_apply_stats_changes']({'pc_hp': 3.0})['success'] is True
    assert rw_store.pc_hp == 3 and type(rw_store.pc_hp) is int

    eot_store = NS(trust_signal=0)
    eot_ns = echoes(['_vnf_apply_stats_changes'], renpy=NS(store=eot_store),
                    _vnf_is_mapping=lambda v: isinstance(v, dict),
                    _vnf_operator_debug_enabled=lambda: True)
    assert eot_ns['_vnf_apply_stats_changes']({'trust_signal': 2.0})['success'] is True
    assert eot_store.trust_signal == 2 and type(eot_store.trust_signal) is int


def test_echoes_terminal_keeps_a_line_the_game_repeats():
    rows = ['[ARIA>] ...', '[elara>] Who is there?', '[ARIA>] ...', '[ARIA>] Wait.']
    ns = echoes(['_vnf_eot_keep_rows', '_vnf_eot_text_dedup'], _VNF_EOT_CONTENT_OVERLAYS=set())
    out = ns['_vnf_eot_text_dedup']([dict(_tag='echo_terminal_live', texts=list(rows)),
                                     dict(_tag='say', texts=['A', 'A', 'AB'])])
    assert out[0]['texts'] == rows
    assert out[1]['texts'] == ['AB']  # Cumulative dialogue pages are still collapsed.


@pytest.mark.parametrize('content_overlay', [False, True])
def test_echoes_rows_keep_their_own_section_and_path(content_overlay):
    """One row added and one repeat dropped leave the count unchanged, so
    unmoved sections and paths would pass for the wrong rows."""
    ns = echoes(['_vnf_eot_keep_rows', '_vnf_eot_text_dedup', '_vnf_eot_audit_armed_status'],
                _VNF_EOT_CONTENT_OVERLAYS={'station_audit_console'} if content_overlay else set(),
                _VNF_EOT_AUDIT_DATASET_LABELS={'chen': 'Chen Profile'},
                renpy=NS(store=NS(audit_focus='chen')))
    screen = dict(_tag='station_audit_console', texts=['Datasets', 'Run', 'Run', 'Log'],
                  _text_sections=[1, 2, 3, 4], _text_paths=[(1,), (2,), (3,), (4,)])
    ns['_vnf_eot_text_dedup'](ns['_vnf_eot_audit_armed_status']([screen]))
    assert screen['texts'] == ['DATASET ARMED: Chen Profile', 'Datasets', 'Run', 'Log']
    assert screen['_text_sections'] == [0, 1, 2, 4]
    assert screen['_text_paths'] == [(), (1,), (2,), (4,)]


def test_echoes_reorders_widget_metadata_before_shim_deduplication():
    store = NS(audit_focus="chen", eot_process_line=lambda label, status: label,
               eot_station_processes=lambda: [("ARIA PARTITION SCAN", "A", 1),
                                              ("ARIA CORE SOURCE AUDIT", "B", 1)])
    ns = echoes(["_vnf_eot_keep_rows", "_vnf_eot_text_dedup", "_vnf_eot_audit_armed_status",
                 "_vnf_eot_evidence_process_order"], renpy=NS(store=store),
                _VNF_EOT_AUDIT_DATASET_LABELS={"chen": "Chen Profile"},
                _vnf_is_mapping=lambda v: isinstance(v, dict))
    node = function_node(parse_shim_python(), "_vnf_transform_drop_duplicate_texts")
    exec(compile(ast.Module(body=[node], type_ignores=[]), "vnflight.rpy", "exec"), ns)
    screens = [
        dict(_tag="station_audit_console", texts=["Datasets", "Run", "Run", "Log"],
             _text_ids=[1, 2, 2, 4]),
        dict(_tag="evidence_screen", _text_ids=[1, 2, 3, 3, 4, 5, 6],
             texts=["ACTIVE PROCESSES", "EVIDENCE ENTRIES", "Entry1", "Entry1", "Entry2",
                    "ARIA PARTITION SCAN", "ARIA CORE SOURCE AUDIT"]),
    ]
    for screen in screens:
        screen["_text_sections"] = list(screen["_text_ids"])
        screen["_text_paths"] = [(i,) for i in screen["_text_ids"]]
    for name in ("_vnf_eot_audit_armed_status", "_vnf_eot_evidence_process_order",
                 "_vnf_eot_text_dedup", "_vnf_transform_drop_duplicate_texts"):
        screens = ns[name](screens)
    audit, log = screens
    assert audit["texts"] == ["DATASET ARMED: Chen Profile", "Datasets", "Run", "Log"]
    assert audit["_text_ids"][1:] == [1, 2, 4]
    assert log["texts"] == ["ACTIVE PROCESSES", "ARIA PARTITION SCAN", "ARIA CORE SOURCE AUDIT",
                            "EVIDENCE ENTRIES", "Entry1", "Entry2"]
    assert log["_text_sections"] == log["_text_ids"] == [1, 5, 6, 2, 3, 4]
    assert log["_text_paths"] == [(i,) for i in log["_text_ids"]]


SHOP = {'_vnf_roadwarden_shop_transform', '_vnf_roadwarden_inventory_catalog',
        '_vnf_roadwarden_shop_rows', '_vnf_roadwarden_shop_row_names', '_vnf_roadwarden_shop_row_prices', '_vnf_roadwarden_shop_offer_lines'}


def shop(texts, buttons, **screen):
    ns = rw(SHOP, renpy=NS(store=NS(coins=5, item_rations=2)))
    return ns['_vnf_roadwarden_shop_transform']([dict(_tag='shopscreen', texts=texts, buttons=deepcopy(buttons),
                                                       **screen)])[0]


def test_shop_shows_each_offer_with_its_description():
    buttons = [dict(label='Pay: 2', actions=['Function']),
               dict(label='Buy: 1', actions=['SetField'], action_strs=['SetField field=item_rations value=3'])]
    result = shop(['Hot Supper', 'A meal by\nthe fire.', 'Trail Bread', 'Keeps for days.'], buttons)
    assert result['texts'] == ['Your resources: 5 dragon bones, 2 rations',
                               'Hot Supper: A meal by the fire.', 'Trail Bread: Keeps for days.']
    # Tree rows pair each name with its own description, in row order.
    paths = [(0, 1), (0, 1, 2), (0, 0), (0, 0, 2)]
    for b, row in zip(buttons, (1, 0)):
        b['_path'] = (0, row, 3)
    result = shop(['Hot Supper', 'A meal.', 'Trail Bread', 'Keeps.'], buttons, _text_paths=paths)
    assert result['texts'][1:] == ['Trail Bread: Keeps.', 'Hot Supper: A meal.']
    # Texts that do not pair up are kept as the game shows them.
    assert shop(['Trail Bread', 'Keeps.', 'Sale!'], buttons[1:])['texts'][1:] == ['Trail Bread', 'Keeps.', 'Sale!']


def test_character_sheet_keeps_modifiers_of_any_size():
    ns = rw({'_vnf_roadwarden_character_transform'},
            _SKILL_LABELS=[], _STAT_BAR_PREFIXES=['Appearance:'], _MODIFIER_KEYWORDS={'stained with blood': 'Appearance:'})
    screen = dict(_tag='menu', texts=['Ada', 'Character Sheet', '-3 - Your clothes are stained with blood.',
                                      '+4 - A fine hat.'],
                  buttons=[dict(label='Appearance: 1', actions=['NullAction'])])
    texts = ns['_vnf_roadwarden_character_transform']([screen])[0]['texts']
    assert texts == ['Ada', 'Appearance: 1 (-3 - Your clothes are stained with blood.)', '+4 - A fine hat.']


def test_work_screen_reads_status_icons_with_the_shared_parser():
    class Image(NS):
        pass
    tree = NS(children=[Image(filename='images/statuspoints/' + name + '.png', children=[], child=None)
                        for name in ('plus2coins', 'minusquestionmarkfood', 'other')], child=None)
    ns = rw({'_vnf_roadwarden_mundanejob_transform', '_vnf_rw_statuspoint_effect'},
            renpy=NS(get_screen=lambda tag: NS(child=tree) if tag == 'mundanejob' else None))
    fn = next(n for n in module().body if isinstance(n, ast.FunctionDef)
              and n.name == '_vnf_roadwarden_mundanejob_transform')
    assert 'questionmark' not in ast.unparse(fn)
    out = ns[fn.name]([dict(_tag='mundanejob', texts=['Chop wood.', '0'], buttons=[])])
    assert out[0]['texts'] == ['Chop wood. Effects: +2 coins, -? food']


@pytest.mark.parametrize('cancel', [False, True])
def test_aborted_inventory_scan_names_a_table_reason(cancel):
    # Its view-only clicks may have run: a failure, not a refusal.
    done = []
    ns = rw({'_vnf_inv_scan_abort', '_vnf_inv_scan_reset'},
            _vnf_inv_scan_completion=[NS(finish=lambda **fields: done.append(fields))],
            **{name: [None] for name in ('_vnf_inv_scan_results', '_vnf_inv_scan_active', '_vnf_inv_scan_phase',
                                         '_vnf_inv_scan_queue', '_vnf_inv_scan_current', '_vnf_inv_scan_deadline',
                                         '_vnf_inv_scan_settle', '_vnf_inv_scan_total')})
    ns['_vnf_inv_scan_results'][0] = ['axe']
    if cancel:
        ns['_vnf_inv_scan_abort']('Cancelled by user', 'cancelled')
    else:
        ns['_vnf_inv_scan_abort']('Selected inventory detail view changed')
    [fields] = done
    assert fields['reason'] == ('cancelled' if cancel else 'native_action_interrupted')
    assert reason_category(fields['reason']) == 'failed'
    assert fields['success'] is False and fields['partial_results'] == ['axe'] and fields['error']


def test_roadwarden_python_has_no_lambda_inside_a_comprehension():
    # Ren'Py 7 (Python 2) ran `[... for ... in sorted(..., key=lambda pair: pair[0])]`
    # with `pair` looked up as a global; the NameError dropped every shop row.
    comprehensions = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    found = [node.lineno for comp in ast.walk(module()) if isinstance(comp, comprehensions)
             for node in ast.walk(comp) if isinstance(node, ast.Lambda)]
    assert found == []


@pytest.mark.parametrize('extra_hp', [False, True])
def test_roadwarden_debug_writes_respect_displayed_limits(extra_hp):
    store = NS(pc_hp_can5=extra_hp, pc_hp=2, cleanliness=1, appearance=2)
    ns = rw(['_vnf_apply_stats_changes'], renpy=NS(store=store), vnf_player=NS(stat_mode='debug'),
            _vnf_operator_debug_enabled=lambda: True)
    apply_stats = ns['_vnf_apply_stats_changes']
    assert apply_stats({'pc_hp': 8, 'cleanliness': 8, 'appearance': 7})['success']
    assert (store.pc_hp, store.cleanliness, store.appearance) == (5 if extra_hp else 4, 3, 5)


def test_echoes_only_cumulative_dialogue_collapses_contained_text():
    dedup = echoes(['_vnf_eot_keep_rows', '_vnf_eot_text_dedup'],
                   _VNF_EOT_CONTENT_OVERLAYS=set())['_vnf_eot_text_dedup']
    rows = ['5 MIN', '15 MIN', 'READ', 'UNREAD']
    ordinary, say, nvl = dedup([dict(_tag=tag, texts=list(rows))
                                for tag in ('station_audit_console', 'say', 'nvl')])
    assert ordinary['texts'] == rows
    assert say['texts'] == nvl['texts'] == ['15 MIN', 'UNREAD']
