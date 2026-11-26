"""Actual adapter -> paired core locator/queue/gate/native owner execution."""
import ast
import os
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from hypothesis import given, settings, strategies as st

from test_roadwarden_shim_api import module, SOURCE

from paired_core import core_root

CORE = core_root()
sys.path[:0] = [str(Path(CORE)/'tests'), str(Path(CORE)/'src')]
from test_modal_reachability import engine
from test_shim_static import exec_shim_nodes, function_node, parse_shim_python
from test_visible_action_scrape import Button, Container
from sdk_action_bindings import install


def fixture():
    e = engine(); ns = e.ns; sdk = install(ns)
    exec_shim_nodes([function_node(parse_shim_python(), '_vnf_remember_command_result')], ns)
    ns['_vnf_command_result_cache'], ns['_vnf_command_result_order'] = {}, []
    ns['_vnf_client'].push_event_sync = e.p.events.append
    root = e.add('confirm', label='Confirm')
    poller = NS(scope={}, copied_from=None)
    ns['renpy'].display.screen._current_screen = poller
    effects = []
    def confirm(value):
        owner = ns['renpy'].current_screen()
        owner.scope['confirmed'] = value
        effects.append((value, owner))
    root.child.action = sdk.Function(confirm, 'A')
    ns['_CONTROL_EXCEPTIONS'] = ns['_VNF_CONTROL_EXCEPTIONS']
    fn = next(n for n in module().body if isinstance(n, ast.FunctionDef)
              and n.name == '_vnf_roadwarden_after_input_text')
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(SOURCE), 'exec'), ns)
    return NS(e=e, ns=ns, root=root, poller=poller, effects=effects, sdk=sdk, confirm=confirm,
              hook=lambda: ns[fn.name]('after_input_text', {'nonce': 'input-hook'}))


def test_confirm_captures_actual_locator_and_executes_once_in_its_native_owner():
    f = fixture(); result = f.hook()
    assert result['success'] is True and result['execution_pending'] is True
    assert 'auto_confirmed' not in result and f.effects == []
    click = f.ns['_vnf_runtime']._vnf_pending_click
    locator = click['native_locator']
    assert locator[1] is f.root and locator[3] is f.root.child
    assert 'nonce' not in click and 'navigation_nonce' not in click
    f.ns['_vnf_execute_native_action_once']()
    f.ns['_vnf_execute_native_action_once']()
    assert f.effects == [('A', f.root)]
    assert f.root.scope['confirmed'] == 'A' and f.poller.scope == {}
    assert f.ns['renpy'].current_screen() is f.poller
    assert f.ns['renpy'].display.screen.current_screen_stack == []
    receipt = f.e.p.events[-1]
    assert receipt['command'] == 'after_input_text' and receipt['nonce'] == 'input-hook'
    assert receipt['click_executed'] is True and receipt['execution_applied'] is True
    assert receipt['success'] is True and receipt['execution_pending'] is False
    assert not any(row['command'] == 'act' for row in f.e.p.events)
    assert 'auto_confirmed' not in result  # Scheduling never becomes a receipt.


@pytest.mark.parametrize('change', ['binding', 'withdrawn', 'disabled', 'modal', 'root'])
def test_changed_confirm_after_queue_never_executes_or_claims_confirmation(change):
    f = fixture(); result = f.hook()
    assert result.get('execution_pending') is True
    if change == 'binding': f.root.child.action.args = ('B',)
    elif change == 'withdrawn': f.e.layers['screens'].clear()
    elif change == 'disabled': f.root.child.sensitive = False
    elif change == 'modal': f.e.add('foreign', modal=True)
    else:
        f.e.layers['screens'].clear(); f.e.add('confirm', label='Confirm')
    f.ns['_vnf_execute_native_action_once']()
    assert f.effects == [] and f.root.scope == {} and f.poller.scope == {}
    assert 'auto_confirmed' not in result
    assert f.ns['_vnf_runtime']._vnf_native_action_queue is None
    receipt = f.e.p.events[-1]
    assert receipt['command'] == 'after_input_text' and receipt['nonce'] == 'input-hook'
    assert receipt['success'] is False and receipt['execution_pending'] is False
    assert receipt['click_executed'] is False and receipt['reason']


@pytest.mark.parametrize('condition', ['absent', 'modal', 'disabled', 'ambiguous', 'unknown', 'busy'])
def test_unavailable_confirm_never_queues(condition):
    f = fixture(); runtime = f.ns['_vnf_runtime']; previous = object()
    if condition == 'absent': f.e.layers['screens'].clear()
    elif condition == 'modal': f.e.add('foreign', modal=True)
    elif condition == 'disabled': f.root.child.sensitive = False
    elif condition == 'ambiguous':
        original = f.root.child
        f.root.child = Container(original, Button('Confirm', f.sdk.Function(f.confirm, 'B')))
        f.root.children = [f.root.child]
    elif condition == 'unknown':
        f.ns['renpy'].exports.scene_lists = lambda: (_ for _ in ()).throw(RuntimeError('unknown scene'))
    else: runtime._vnf_native_action_queue = previous
    result = f.hook()
    assert 'auto_confirm_queued' not in result and 'auto_confirmed' not in result
    assert runtime._vnf_native_action_queue is (previous if condition == 'busy' else None)
    if condition == 'absent': assert result['auto_confirm_skipped'] == 'no_confirm_screen'
    else: assert result['success'] is False
    assert f.effects == []


def test_validation_callback_cannot_overwrite_a_newer_queue():
    f = fixture(); runtime = f.ns['_vnf_runtime']; newer = object()
    def sensitive():
        runtime._vnf_native_action_queue = newer
        return True
    f.root.child.is_sensitive = sensitive
    result = f.hook()
    assert result['success'] is False and result['reason'] == 'action_in_flight'
    assert runtime._vnf_native_action_queue is newer and f.effects == []


def test_queue_contract_rejection_is_a_failed_hook_not_a_confirmation():
    f = fixture()
    queue = f.ns['_vnf_queue_native_click']
    # Reproduce a mismatched producer dropping the newly mandatory locator.
    f.ns['_vnf_queue_native_click'] = lambda action, label, screen, **identity: queue(
        action, label, screen)
    result = f.hook()
    assert result['success'] is False
    assert 'native_locator is required' in result['error']
    assert 'auto_confirm_queued' not in result and 'auto_confirmed' not in result
    assert f.ns['_vnf_runtime']._vnf_native_action_queue is None
    assert f.effects == []


def test_native_control_exception_from_screen_update_propagates():
    f = fixture()
    class NativeControl(Exception): pass
    f.ns['_CONTROL_EXCEPTIONS'] = (NativeControl,)
    f.root.child = None
    def update(): raise NativeControl()
    f.root.update = update
    with pytest.raises(NativeControl): f.hook()
    assert f.ns['_vnf_runtime']._vnf_native_action_queue is None


@settings(max_examples=20, deadline=None)
@given(st.lists(st.sampled_from(['same', 'binding', 'disabled', 'cover']), min_size=1, max_size=7))
def test_generated_postqueue_changes_only_execute_original_reachable_binding(events):
    f = fixture(); result = f.hook(); changed = False
    for event in events:
        if event == 'binding':
            f.root.child.action.args = ('B',); changed = True
        elif event == 'disabled':
            f.root.child.sensitive = False; changed = True
        elif event == 'cover':
            f.e.add('cover', modal=True); changed = True
    f.ns['_vnf_execute_native_action_once']()
    assert f.effects == ([] if changed else [('A', f.root)])
    assert result['execution_pending'] is True and 'auto_confirmed' not in result
