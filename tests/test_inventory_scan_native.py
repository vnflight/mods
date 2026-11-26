"""Normal scans navigate visible native controls; observers never write the game."""
import ast
from types import SimpleNamespace as NS

import pytest

from test_inventory_scan_registration import scan_pipeline, scan_receipts
from test_roadwarden_shim_api import module, SOURCE
from test_visible_action_scrape import Button, Container


def test_periodic_tick_cannot_write_ui_state_before_native_execution(monkeypatch):
    p = scan_pipeline(monkeypatch)
    p.dispatch('scan')
    before = vars(p.store).copy()
    p.ns['_vnf_periodic_inventory_scan']()
    assert vars(p.store) == before
    assert p.ns['_vnf_runtime']._vnf_native_action_queue is not None


def test_new_timeline_retires_scan_without_touching_its_game(monkeypatch):
    p = scan_pipeline(monkeypatch)
    p.dispatch('scan')
    p.ns['_vnf_runtime'].timeline_serial += 1
    before = vars(p.store).copy()
    p.ns['_vnf_periodic_inventory_scan']()
    assert vars(p.store) == before
    assert not p.ns['_vnf_inv_scan_active'][0]
    terminal = [event for event in p.events if event.get('nonce') == 'scan'][-1]
    assert terminal['execution_pending'] is False and terminal['success'] is False


@pytest.mark.parametrize('version', ['6.99.12', '7.5.2', '8.5.2'])
def test_full_scan_runs_native_navigation_and_returns_only_observed_details(monkeypatch, version):
    p = scan_pipeline(monkeypatch, version)
    p.dispatch('scan'); p.finish()
    terminal = scan_receipts(p, 'scan')[-1]
    assert len(p.events) == 3
    assert terminal['success'] is True and terminal['execution_pending'] is False
    assert terminal['execution_applied'] is True and terminal['retry_safe'] is False
    assert [(r['id'], r['texts']) for r in terminal['items']] == [
        ('owned_one', ['Owned description: owned_one']),
        ('owned_two', ['Owned description: owned_two'])]
    assert p.store.inventoryscreenmode == 'list'
    # The SDK's native setters requested each redraw; observers did not.
    assert p.restarts == [('details', 'untouched'), ('details', 'owned_one'),
                          ('list', 'owned_one'), ('details', 'owned_one'),
                          ('details', 'owned_two'), ('list', 'owned_two')]
    assert [(action.field, action.value) for action in p.native_actions] == [
        ('inventoryscreenmode', 'details'), ('item_detailedmenu', 'owned_one'),
        ('inventoryscreenmode', 'list'), ('inventoryscreenmode', 'details'),
        ('item_detailedmenu', 'owned_two'), ('inventoryscreenmode', 'list')]
    assert all(type(action) is p.native.sdk.SetField and action.object is p.store
               for action in p.native_actions)
    assert len({id(action) for action in p.native_actions}) == 6
    before = list(p.native_actions), list(p.restarts)
    p.execute(); p.execute(); p.dispatch('scan')
    assert (p.native_actions, p.restarts) == before
    assert p.events[-1] == terminal  # Cached replay, never another native scan.


@pytest.mark.parametrize('change', ['cancel', 'timeline', 'context', 'node', 'epoch'])
def test_queued_scan_is_retired_before_it_can_enter_a_new_interaction(monkeypatch, change):
    p = scan_pipeline(monkeypatch)
    p.dispatch('scan'); p.ns['_vnf_periodic_inventory_scan']()
    runtime = p.ns['_vnf_runtime']
    if change == 'cancel': p.dispatch('cancel', {'action': 'cancel'})
    elif change == 'timeline': runtime.timeline_serial += 1
    elif change == 'context': p.native.e.p.contexts.append(NS(current='new'))
    elif change == 'node': p.native.e.p.contexts[-1].current = 'new'
    else: runtime.command_poll_epoch = object()
    before = vars(p.store).copy()
    p.execute(); p.ns['_vnf_periodic_inventory_scan']()
    assert vars(p.store) == before and p.restarts == []
    terminal = [e for e in p.events if e.get('nonce') == 'scan'][-1]
    assert terminal['success'] is False and terminal['execution_pending'] is False
    assert terminal['execution_applied'] is False and terminal['retry_safe'] is True


@pytest.mark.parametrize('change', ['disabled', 'covered', 'binding'])
def test_permission_change_after_queue_refuses_without_navigating(monkeypatch, change):
    p = scan_pipeline(monkeypatch)
    p.dispatch('scan'); p.ns['_vnf_periodic_inventory_scan']()
    button = p.native.owner.child.children[0]
    if change == 'disabled': button.sensitive = False
    elif change == 'covered': p.native.e.add('confirm', modal=True)
    else: button.action[1].value = 'wrong_item'
    p.execute(); p.ns['_vnf_periodic_inventory_scan']()
    assert p.store.inventoryscreenmode == 'list' and p.restarts == []
    assert p.events[-1]['success'] is False


@pytest.mark.parametrize('ending', ['cancel', 'timeline', 'foreign_view'])
def test_partial_scan_does_not_write_a_return_into_someone_elses_view(monkeypatch, ending):
    p = scan_pipeline(monkeypatch)
    p.dispatch('scan'); p.tick()
    assert p.store.inventoryscreenmode == 'details'
    if ending == 'cancel': p.dispatch('cancel', {'action': 'cancel'})
    elif ending == 'timeline': p.ns['_vnf_runtime'].timeline_serial += 1
    else: p.store.item_detailedmenu = 'human_selected_another_item'
    before, draws = vars(p.store).copy(), len(p.restarts)
    p.finish()
    assert vars(p.store) == before and len(p.restarts) == draws
    terminal = [e for e in p.events if e.get('nonce') == 'scan'][-1]
    assert terminal['success'] is False and terminal['execution_applied'] is True
    assert terminal['retry_safe'] is False and terminal['partial_results'] == []


@pytest.mark.parametrize('return_kind', ['use', 'duplicate', 'missing'])
def test_return_never_chooses_a_use_action_or_guesses_between_buttons(monkeypatch, return_kind):
    p = scan_pipeline(monkeypatch)
    p.dispatch('scan'); p.tick()
    assert p.store.inventoryscreenmode == 'details'
    button = p.native.owner.child.children[-1]
    p.store.item_quantity = 3
    if return_kind == 'use':
        button.action = [p.native.sdk.SetField(p.store, 'item_quantity', 2), button.action]
    elif return_kind == 'duplicate':
        p.native.owner.child = Container(button, Button('Another Back', button.action))
    else: p.native.owner.child = Container()
    p.native.owner.children = [p.native.owner.child]
    p.finish()
    assert p.store.item_quantity == 3 and p.store.inventoryscreenmode == 'details'
    assert p.events[-1]['success'] is False
    assert p.events[-1]['execution_applied'] is True


def test_popup_covering_details_before_capture_cannot_leak_them_as_partial_results(monkeypatch):
    p = scan_pipeline(monkeypatch)
    p.dispatch('scan'); p.tick()
    p.native.e.add('confirm', modal=True)
    draws = len(p.restarts)
    p.finish()
    assert p.events[-1]['success'] is False
    assert p.events[-1]['partial_results'] == []
    assert p.store.inventoryscreenmode == 'details' and len(p.restarts) == draws


def test_roadwarden_adapter_never_clicks_for_the_agent():
    # The startup quote is the agent's one-button screen like any other; an
    # adapter auto-dismisser raced the agent's own click.
    assert "_vnf_queue_native_click(" not in SOURCE.read_text(encoding="utf-8")


def test_roadwarden_map_reports_only_certain_unavailability():
    # Owner, Nov 2 2026: "[too late today]" where established, otherwise
    # "[not available now]"; no speculation about gates or margins.
    text = SOURCE.read_text(encoding="utf-8")
    assert "[not available now]" in text and "[too late today: " in text
    for removed in ("another gate", "[blocked", "[route unavailable]", '"[locked]"'):
        assert removed not in text
