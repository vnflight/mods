"""Actual adapter/core admission contract.

Set VNFLIGHT_CORE_TEST_ROOT to the paired core checkout for these integration
tests. Only owned shim/test code is loaded; no engine, game, or network runs.
"""
import ast
import copy
import os
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from test_roadwarden_shim_api import module, SOURCE

from paired_core import core_root

CORE = core_root()
sys.path.insert(0, str(Path(CORE) / 'tests'))
from test_shim_static import load_shim_functions
from test_command_click_outcome import command_world
from test_visible_action_scrape import Button, Container, Text


class EngineSignal(BaseException):
    pass


def scan_pipeline(monkeypatch, version='7.5.2'):
    native = command_world(version)
    ns = native.ns
    events, restarts, native_actions = native.e.p.events, [], []
    setter_call = native.sdk.SetField.__call__
    def record_setter(action):
        native_actions.append(action)
        return setter_call(action)
    monkeypatch.setattr(native.sdk.SetField, '__call__', record_setter)
    now = [100.0]
    store = ns['renpy'].store
    store.inventoryscreenmode, store.item_detailedmenu = 'list', 'untouched'
    ns.update(
        _vnf_command_handlers={}, _vnf_command_capabilities={'inventory_scan': ('remote', None)},
        _vnf_command_causal_boundaries={'inventory_scan': True},
        _vnf_command_result_cache={}, _vnf_command_result_order=[], _vnf_pending_command_box=[None],
        _VNF_CONTROL_EXCEPTIONS=(EngineSignal,), _CONTROL_EXCEPTIONS=(EngineSignal,),
        _VNF_NATIVE_LIST_TYPE=list, _VNF_NATIVE_DICT_TYPE=dict,
        _vnf_clock=lambda: now[0],
        _VNF_INV_SCAN_TIMEOUT=10.0, _VNF_INV_SCAN_SETTLE_DELAY=0.1,
        _VNF_RW_ITEM_NAMES={'owned_one': 'Owned one', 'owned_two': 'Owned two'},
        _VNF_RW_INV_CATEGORIES=())
    redraw = [False]
    def restart():
        restarts.append((store.inventoryscreenmode, store.item_detailedmenu))
        redraw[0] = True
    monkeypatch.setattr(native.sdk.renpy, 'restart_interaction', restart)
    ns['renpy'].restart_interaction = ns['renpy'].exports.restart_interaction = restart
    native.owner.tag = 'menu'
    native.e.layers['screens'][0].tag = 'menu'
    def draw():
        if store.inventoryscreenmode == 'list':
            children = [Button(item, [
                native.sdk.SetField(store, 'inventoryscreenmode', 'details'),
                native.sdk.SetField(store, 'item_detailedmenu', item)])
                for item in ('owned_one', 'owned_two')]
        else:
            children = [Text('Inventory'), Text('Owned description: ' + store.item_detailedmenu),
                Button('Back', native.sdk.SetField(store, 'inventoryscreenmode', 'list'))]
        native.owner.child = Container(*children)
        native.owner.children = [native.owner.child]
        redraw[0] = False
        native.frame()
    draw()
    # Non-default inactive state makes rollback equality/identity meaningful.
    for name, value in dict(active=False, phase='idle', queue=['prior'], current='prior',
                            results=[{'prior': 'information'}], deadline=8.0,
                            settle=7.0, total=4, completion=None).items():
        ns['_vnf_inv_scan_' + name] = [value]
    ns = load_shim_functions('_vnf_execute_pending_command', '_vnf_command_refusal',
        '_vnf_defer_command', '_vnf_remember_command_result', namespace=ns)
    ns['_vnf_clock'] = lambda: now[0]
    names = {'_vnf_rw_cmd_inventory_scan', '_vnf_periodic_inventory_scan',
             '_vnf_inv_scan_reset', '_vnf_inv_scan_abort', '_vnf_inv_scan_finish',
             '_vnf_inv_scan_capture_texts', '_vnf_inv_scan_views', '_vnf_inv_scan_queue_view'}
    exec(compile(ast.Module(body=[n for n in module().body if isinstance(n, ast.FunctionDef)
                                 and n.name in names], type_ignores=[]), str(SOURCE), 'exec'), ns)
    ns['_vnf_command_handlers']['inventory_scan'] = ns['_vnf_rw_cmd_inventory_scan']
    def dispatch(nonce, args=None):
        ns['_vnf_pending_command_box'][0] = dict(name='inventory_scan', args=args or {}, nonce=nonce)
        ns['_vnf_execute_pending_command']()
    def cells():
        return {key: value[0] for key, value in ns.items() if key.startswith('_vnf_inv_scan_')
                and isinstance(value, list)}
    def execute():
        ns['_vnf_execute_native_action_once']()
        if redraw[0]:
            draw()
    def tick():
        now[0] += 0.2
        native.e.p.env['now'] = now[0]
        ns['_vnf_periodic_inventory_scan']()
        execute()
    def finish():
        for _ in range(40):
            tick()
            if not ns['_vnf_inv_scan_active'][0]:
                break
    return NS(ns=ns, events=events, restarts=restarts, native_actions=native_actions,
              store=store, now=now,
              dispatch=dispatch, cells=cells, finish=finish, native=native,
              draw=draw, tick=tick, execute=execute)


def scan_receipts(p, nonce):
    """Admission, deferred ownership, then one native-operation terminal."""
    rows = [event for event in p.events if event.get('nonce') == nonce]
    assert [row.get('execution_pending') for row in rows] == [True, True, False]
    assert all(row['type'] == 'command_result' and row['command'] == 'inventory_scan'
               and row['causal_boundary'] is True for row in rows)
    admission, deferred, terminal = rows
    assert admission['success'] is True and admission['status'] == 'started'
    assert admission['retry_safe'] is False and 'expected_duration' not in admission
    assert deferred['success'] is True and deferred['status'] == 'started'
    assert deferred['expected_duration'] == 30.0
    assert p.ns['_vnf_command_result_cache'][nonce] == terminal
    return rows


@pytest.mark.parametrize('fault', ['registration', 'ack_publication', 'engine_flow'])
def test_failed_registration_restores_prior_state_and_retry_completes(monkeypatch, fault):
    p = scan_pipeline(monkeypatch)
    p.ns['_vnf_inv_scan_completion'][0] = NS(finished=True, nonce='prior-completed')
    before = p.cells()
    before_values = copy.deepcopy(before)
    before_store = vars(p.store).copy()
    original_defer = p.ns['_vnf_defer_command']
    signal = EngineSignal('owned defer failure')
    failures = []
    def reject(*args, **kwargs):
        assert p.ns['_vnf_inv_scan_active'][0]
        failures.append('registration')
        if fault == 'engine_flow':
            raise signal
        raise RuntimeError('owned defer failure')
    def reject_ack(event):
        # The dispatcher admission precedes staging. Fail the deferred-owner
        # acknowledgment so this still exercises the adapter's rollback.
        if event.get('execution_pending') and 'expected_duration' in event:
            assert p.ns['_vnf_inv_scan_active'][0]
            assert p.ns['_vnf_inv_scan_queue'][0] is not before['_vnf_inv_scan_queue']
            failures.append('deferred_ack')
            raise RuntimeError('owned ack publication failure')
        p.events.append(event)
    if fault == 'ack_publication':
        p.ns['_vnf_client'].push_event_sync = reject_ack
    else:
        p.ns['_vnf_defer_command'] = reject
    if fault == 'engine_flow':
        with pytest.raises(EngineSignal) as caught:
            p.dispatch('failed')
        assert caught.value is signal
    else:
        p.dispatch('failed')
    assert failures == ['deferred_ack' if fault == 'ack_publication' else 'registration']
    admission, terminal = p.events
    assert admission['nonce'] == terminal['nonce'] == 'failed'
    assert admission['execution_pending'] is True and admission['status'] == 'started'
    assert 'expected_duration' not in admission
    assert terminal['success'] is False and terminal['execution_pending'] is False
    assert terminal['outcome_unconfirmed'] and terminal['mutation_may_have_applied']
    assert terminal['retry_safe'] is False
    assert terminal['reason'] == ('adapter_control_transfer' if fault == 'engine_flow'
                                  else 'adapter_command_failed')
    assert p.ns['_vnf_command_result_cache']['failed'] == terminal
    assert p.cells() == before_values
    assert all(p.cells()[key] is value for key, value in before.items())
    p.ns['_vnf_periodic_inventory_scan']()
    assert vars(p.store) == before_store
    assert not p.restarts and not p.native_actions
    p.ns['_vnf_defer_command'] = original_defer
    p.ns['_vnf_client'].push_event_sync = p.events.append
    p.dispatch('failed')  # Retired nonce replays its result without re-entry.
    assert failures == ['deferred_ack' if fault == 'ack_publication' else 'registration']
    assert p.events[-1] == terminal and p.cells() == before_values
    assert vars(p.store) == before_store and not p.native_actions
    p.dispatch('retry')
    p.finish()
    results = scan_receipts(p, 'retry')
    assert results[-1]['success'] is True and results[-1]['item_count'] == 2
    assert [item['id'] for item in results[-1]['items']] == ['owned_one', 'owned_two']
    assert not p.ns['_vnf_inv_scan_active'][0]
    assert p.ns['_vnf_inv_scan_completion'][0] is None


@pytest.mark.parametrize('ending', ['complete', 'timeout', 'cancel'])
def test_ordinary_completion_owner_remains_exactly_once(monkeypatch, ending):
    p = scan_pipeline(monkeypatch)
    p.dispatch('scan')
    owner = p.ns['_vnf_inv_scan_completion'][0]
    p.ns['_vnf_periodic_inventory_scan']()
    if ending == 'timeout':
        p.now[0] += 11
        p.ns['_vnf_periodic_inventory_scan']()
    elif ending == 'cancel':
        p.dispatch('cancel', {'action': 'cancel'})
    else:
        p.finish()
    owner.finish(success=True, status='duplicate must be ignored')
    results = scan_receipts(p, 'scan')
    assert owner.finished and owner.nonce == 'scan'
    assert results[-1]['status'] == ('complete' if ending == 'complete' else 'aborted')
    assert results[-1]['success'] == (ending == 'complete')
    assert p.store.inventoryscreenmode == 'list'
    assert not p.ns['_vnf_inv_scan_active'][0]
    assert p.ns['_vnf_inv_scan_completion'][0] is None
    if ending == 'cancel':
        cancellation = [e for e in p.events if e.get('nonce') == 'cancel']
        assert [e['status'] for e in cancellation] == ['started', 'cancelled']
        assert [e['execution_pending'] for e in cancellation] == [True, False]
    if ending != 'complete':
        assert not p.native_actions and not p.restarts


def test_failed_old_admission_does_not_restore_over_callback_replacement(monkeypatch):
    p = scan_pipeline(monkeypatch)
    real_defer = p.ns['_vnf_defer_command']
    newer = []
    def replaced(*args, **kwargs):
        # An acknowledgement callback can cancel the current staged attempt
        # and synchronously start a distinct scan before unwinding the old one.
        p.ns['_vnf_inv_scan_reset']()
        p.ns['_vnf_defer_command'] = real_defer
        p.ns['_vnf_rw_cmd_inventory_scan']('inventory_scan', {'nonce': 'newer'})
        newer.append(p.cells())
        raise RuntimeError('old registration unwinds')
    p.ns['_vnf_defer_command'] = replaced
    p.dispatch('old')
    assert all(p.cells()[key] is value for key, value in newer[0].items())
    p.finish()
    results = [e for e in p.events if e.get('nonce') == 'newer']
    assert [e.get('execution_pending') for e in results] == [True, False]
    assert results[-1]['success'] is True
