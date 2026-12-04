"""Roadwarden owns its screen policy without changing native row identity."""
import ast
from pathlib import Path
import sys

import pytest

from test_roadwarden_shim_api import module
from paired_core import core_root

CORE = Path(core_root())
sys.path[:0] = [str(CORE / 'tests'), str(CORE / 'src')]
from test_shim_static import load_shim_functions


def policy():
    nodes = [node for node in module().body if isinstance(node, ast.FunctionDef)
             and node.name == '_vnf_roadwarden_screen_categories']
    assert len(nodes) == 1
    ns = load_shim_functions('_vnf_stringify', '_vnf_text')
    exec(compile(ast.Module(body=nodes, type_ignores=[]), '<roadwarden-screen-policy>', 'exec'), ns)
    return ns['_vnf_roadwarden_screen_categories']


@pytest.mark.parametrize('screen, names, hidden, category', [
    ('doubleimage', ['SetField'], True, None),
    ('doubleimage2', ['Return'], True, None),
    ('tutorialtooltips', ['Return'], False, 'info'),
    ('characterstatus', ['SetField'], False, 'info'),
    ('achievements', ['SetField'], False, 'info'),
    ('notifyimage', ['Hide'], False, 'info'),
    ('notify', ['Hide'], False, 'info'),
    ('shopscreen', ['SetField'], False, 'shop'),
    ('shopscreen_extra', ['ShowMenu'], False, 'shop'),
    ('shopscreen', ['ChoiceReturn', 'SetField'], False, None),
    ('shopscreen', ['Return'], False, None),
    ('unrelated', ['SetField'], False, None),
])
def test_screen_policy_preserves_native_identity(screen, names, hidden, category):
    row = dict(source='button', screen=screen, actions=names, _action_obj=object(),
               _displayable=object(), aliases=['observed original'])
    original = dict(row)
    apply = policy()
    rows = [row]
    assert apply(rows, {}) is rows and rows[0] is row
    assert bool(row.get('hidden')) is hidden
    assert row.get('_interaction_type') == category
    assert all(row[key] is value for key, value in original.items())
    first = dict(row)
    apply(rows, {})
    assert row == first


@pytest.mark.parametrize('extra', [dict(source='choice'),
    dict(_interaction_type='nav'), dict(_category='keys', actions=['KeyBinding'])])
def test_explicit_and_choice_policies_keep_precedence(extra):
    row = dict(source='button', screen='doubleimage', actions=['SetField'])
    row.update(extra)
    original = dict(row)
    policy()([row], {})
    assert row == original


def test_policy_is_registered_after_game_action_renames():
    registrations = [node for node in module().body if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
        and node.value.func.id == '_vnf_add_action_transform'
        and node.value.args and isinstance(node.value.args[0], ast.Name)
        and node.value.args[0].id == '_vnf_roadwarden_screen_categories']
    assert len(registrations) == 1
    assert next(ast.literal_eval(keyword.value) for keyword in registrations[0].value.keywords
                if keyword.arg == 'priority') == 90


@pytest.mark.parametrize('screen', [None, '', b'', b'ordinary', b'\xff', '普通', 7])
def test_absent_or_nontext_screen_does_not_cancel_unrelated_rows(screen):
    # Optional screen metadata reaches transforms before the wire boundary
    # normalizes it. One such row must not discard the whole classification.
    neutral = dict(source='button', screen=screen, actions=['SetField'])
    hidden = dict(source='button', screen='doubleimage', actions=['SetField'])
    info = dict(source='button', screen='tutorialtooltips', actions=['Return'])
    shop = dict(source='button', screen='shopscreen', actions=['SetField'])
    rows = [neutral, hidden, info, shop]
    assert policy()(rows, {}) is rows
    assert neutral == dict(source='button', screen=screen, actions=['SetField'])
    assert hidden['hidden'] is True
    assert info['_interaction_type'] == 'info'
    assert shop['_interaction_type'] == 'shop'


def test_byte_screen_metadata_uses_the_same_classification():
    row = dict(source='button', screen=b'shopscreen', actions=['SetField'])
    policy()([row], {})
    assert row['_interaction_type'] == 'shop'
    assert row['screen'] == b'shopscreen'


@pytest.mark.parametrize('screen, names, category', [
    ('achievements', ['SetField'], 'info'),
    ('notifyimage', ['Hide'], 'info'),
    ('notify', ['Hide'], 'info'),
    ('mundanejob', ['Hide', 'Jump'], 'rest_util'),
    ('unrelated', ['Hide'], None),
])
def test_game_screen_categories_moved_from_core(screen, names, category):
    # Core no longer maps these screen names for every game.
    row = dict(source='button', screen=screen, actions=names)
    policy()([row], {})
    assert row.get('_category') == category


def test_mundanejob_keeps_an_explicit_category():
    row = dict(source='button', screen='mundanejob', actions=['Jump'], _category='items')
    policy()([row], {})
    assert row['_category'] == 'items'


def test_only_timers_verified_cosmetic_are_exempt():
    # Each exemption was checked live: releasing its timer changed no
    # question, choice or stat (quick_menu refreshes the sidebar, notify hides
    # its popup, achievements grants and syncs an achievement).
    calls = [node for node in ast.walk(module()) if isinstance(node, ast.Call)
             and getattr(node.func, 'id', None) == '_vnf_rw_exempt']
    screens = [node.args[0].value for node in calls]
    assert sorted(screens) == ['achievements', 'notify', 'quick_menu']
    assert all(isinstance(node.args[1].value, str) and node.args[1].value for node in calls)


def test_travel_and_navigation_are_never_folded():
    # Act replies may fold a section; the way out of a place stays shown.
    collapse = {}
    for node in ast.walk(module()):
        if (isinstance(node, ast.Call) and getattr(node.func, 'id', None) == '_vnf_register_button_category'
                and isinstance(node.args[0], ast.Constant)):
            keywords = {k.arg: k.value.value for k in node.keywords if isinstance(k.value, ast.Constant)}
            collapse[node.args[0].value] = keywords.get('collapse', 'open')
    assert collapse['map'] == 'never' and collapse['navigation'] == 'never'
    assert {name for name, value in collapse.items() if value != 'open'} == {'map', 'navigation'}
