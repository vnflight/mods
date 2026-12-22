"""Roadwarden rendered-only locked rows remain information, never act targets.

Set VNFLIGHT_CORE_TEST_ROOT to the paired owned core checkout.
"""
import ast
import copy
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from hypothesis import given, settings, strategies as st

from test_roadwarden_shim_api import module, SOURCE

from paired_core import core_root

CORE = core_root()
sys.path[:0] = [str(Path(CORE)/'tests'), str(Path(CORE)/'src')]
from test_autoskip_handover import pipeline
from test_shim_static import function_node, parse_shim_python
from test_visible_action_scrape import Button, ChoiceReturn, Container
from vnflight import handlers
from vnflight.format import build_state_data, format_state_text


class NullAction:
    pass


class Function:
    pass


class ImageButton:
    """An SDK-shaped image button whose picture is its only label."""

    def __init__(self, alt=None, filename='map/town.png'):
        self.style = SimpleNamespace(alt=alt)
        self.state_children = {'idle_': SimpleNamespace(filename=filename)}
        self.children, self.child = [], None
        self.action = Function()
        self.focusable = True

    def is_sensitive(self):
        return True


def trace(labels, active, null_kind='null', check_act=False):
    p = pipeline(); ns = p.ns
    ns['vnf_player'].auto_skip_single_choice = False
    ns['renpy'].exports.is_sensitive = lambda action: getattr(action, 'sensitive', True)
    names = ['_vnf_roadwarden_categorize_buttons', '_vnf_roadwarden_drop_choice_buttons']
    exec(compile(ast.Module(body=[n for n in module().body if isinstance(n, ast.FunctionDef)
        and n.name in names], type_ignores=[]), str(SOURCE), 'exec'), ns)
    helpers = ast.Module(body=[function_node(parse_shim_python(), name) for name in
        ('_vnf_transform_drop_null_unlabelled', '_vnf_disabled_choice_is_rendered',
         '_vnf_unwrap_choice_value')], type_ignores=[])
    exec(compile(helpers, '<paired core helpers>', 'exec'), ns)
    ns['_VNF_RW_NAV_LABELS'] = set()
    ns['_vnf_screen_transforms'][:] = [(0, ns[name]) for name in names] + [
        (10, ns['_vnf_transform_drop_null_unlabelled'])]
    native_disabled = ChoiceReturn(7)
    native_disabled.label = 'Owned native disabled'
    native_disabled.location = p.action.location
    native_disabled.sensitive = False
    native_disabled.get_sensitive = lambda: False
    result = {}
    def native(items):
        ornament = ImageButton(filename='owned/ornament.png')
        ornament.action = NullAction()
        locked = [Button(label, None if null_kind == 'none' else NullAction()) for label in labels]
        screen = Container(Button('Continue', p.action),
            Button(native_disabled.label, native_disabled, sensitive=False),
            *locked, Button('Ordinary caption', NullAction()), ornament)
        screen.modal = False; p.screens['nvl'] = screen
        data = dict(_tag='nvl', texts=[], choices=[], value_map={}, buttons=[])
        ns['_vnf_walk_screen'](screen, data)
        for button in data['buttons']: button['screen'] = 'nvl'
        original_enabled = next(row for row in data['buttons'] if row['label'] == 'Continue')
        original_disabled = next(row for row in data['buttons'] if row['label'] == native_disabled.label)
        original_rows = list(data['buttons'])
        original_fields = [{key: value if key.startswith('_') else copy.deepcopy(value)
                            for key, value in row.items()} for row in original_rows]
        transformed = ns['_vnf_apply_screen_transforms']([data])[0]
        enabled = next(row for row in transformed['buttons'] if row['label'] == 'Continue')
        disabled = next(row for row in transformed['buttons'] if row['label'] == native_disabled.label)
        assert enabled is not original_enabled and disabled is not original_disabled
        assert data['buttons'] == original_fields
        assert all(row is before for row, before in zip(data['buttons'], original_rows))
        for copied, original, action in ((enabled, original_enabled, p.action),
                                          (disabled, original_disabled, native_disabled)):
            assert copied['_action_obj'] is original['_action_obj'] is action
            assert copied['_displayable'] is original['_displayable']
            assert copied['_path'] is original['_path']
            assert copied['label'] == original['label']
        assert enabled['is_disabled'] is False and disabled['is_disabled'] is True
        retained = [row['label'] for row in transformed['buttons']]
        assert all(label in retained for label in labels)
        assert '[Image: owned/ornament.png]' not in retained
        assert ('Ordinary caption' in retained) == (not active)
        ns['_vnf_push_game_state'](transformed, [], [], inventory_stats=([], {}, p.env['now']))
        raw = p.bridge.get_state()
        public = format_state_text(build_state_data(raw), fmt='json')
        encoded = json.dumps(public, ensure_ascii=False)
        assert all(label in encoded for label in labels)
        assert [row['label'] for row in public['controls']] == ['Continue']
        assert public['controls'][0]['index'] == public['controls'][0]['number'] == 1
        for row in raw['game_state'].get('interactions', []):
            if row.get('display_label') in labels:
                assert row['disabled'] is True
                assert row.get('index') is None
        if active:
            assert ns['_vnf_request'].value_map == {1: 0}
        if check_act:
            from test_handlers import MockClient
            client = MockClient()
            client._state, client._game_state = raw, raw['game_state']
            ctx = handlers.HandlerContext(client, output_format='json')
            handlers.handle_tool(ctx, 'state', {'format': 'json'})
            denied = handlers.handle_tool(ctx, 'act', {'target': labels[0]})
            assert denied.get('error') and not denied.get('ok', False)
            assert 'disabled' in str(denied).lower()
            assert not any(call[0] == 'act' for call in client.calls)
            # Resolve the copied row against its original live widget, then
            # execute that exact enabled action. A copied presentation must
            # not manufacture an action or detach it from native ownership.
            locator = ns['_vnf_button_locator'](enabled['_displayable'], 'nvl',
                                               root=screen, path=enabled['_path'])
            live = ns['_vnf_live_button_action'](enabled['_action_obj'], 'nvl', locator)
            assert live is p.action
            blocked_locator = ns['_vnf_button_locator'](disabled['_displayable'], 'nvl',
                                                       root=screen, path=disabled['_path'])
            assert ns['_vnf_live_button_action'](disabled['_action_obj'], 'nvl', blocked_locator) is None
            calls = []
            def choose(action):
                calls.append(action)
                return action.value
            with patch.object(ChoiceReturn, '__call__', choose):
                assert ns['renpy'].run(live) == 0
            assert calls == [p.action] and calls[0] is p.action
            result['act_refusal'] = denied
        result.update(public=public, retained=retained)
        return 0
    items = [('Continue', p.action), (native_disabled.label, native_disabled)]
    if active:
        assert ns['_vnf_make_menu_wrapper'](native)(items) == 0
    else:
        native(items)
    assert not p.ends
    return result


@pytest.mark.parametrize('active', [False, True])
@pytest.mark.parametrize('null_kind', ['null', 'none'])
def test_actual_rendered_disabled_alternatives_have_no_binding_or_action(active, null_kind):
    trace(['Locked (Required: owned key)', 'Later to unlock'], active, null_kind, check_act=True)


@settings(max_examples=20, deadline=None)
@given(st.lists(st.sampled_from(['Locked (Required: key)', 'Wait to unlock',
    'Need rest (disabled)', 'ğ 日本語 (Required: token)']), min_size=1, max_size=4, unique=True),
    st.booleans(), st.sampled_from(['null', 'none']))
def test_generated_rendered_rows_preserve_only_the_existing_enabled_number(labels, active, null_kind):
    # Independent expectation: recognized unavailable labels remain visible,
    # but the sole enabled menu choice is the entire numbered/action domain.
    trace(labels, active, null_kind)


def test_null_row_exemption_requires_both_disabled_and_choice_category():
    ns = {'_vnf_menu_active': lambda: True}
    node = next(n for n in module().body if isinstance(n, ast.FunctionDef)
                and n.name == '_vnf_roadwarden_drop_choice_buttons')
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), ns)
    rows = [dict(label='disabled info', actions=['NullAction'], is_disabled=True, _category='info'),
            dict(label='enabled category', actions=['NullAction'], is_disabled=False, _category='choices'),
            dict(label='known locked', actions=['NullAction'], is_disabled=True, _category='choices')]
    result = ns[node.name]([dict(_tag='nvl', buttons=rows)])
    assert result[0]['buttons'] == [rows[2]]
