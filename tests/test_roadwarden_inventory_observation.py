"""Possession facts from native inv.rpy, independent of the adapter catalog.

The game uses 0/1/2 for shield shape, chisel state and stoat quality; those
are one possession each. Grouped icons and aliases are not extra items.
This is bounded coverage of audited native variables, not every game item.
"""
import ast
from types import SimpleNamespace

from hypothesis import given, strategies as st
import pytest

from test_roadwarden_shim_api import module, SOURCE


def observation(values):
    store = SimpleNamespace(**values)
    ns = dict(renpy=SimpleNamespace(store=store), _VNF_NATIVE_DICT_TYPE=dict,
              _VNF_NATIVE_LIST_TYPE=list)
    functions = {'_vnf_roadwarden_inventory_catalog',
                 '_vnf_roadwarden_inventory_selector_tables',
                 '_vnf_roadwarden_inventory_snapshot'}
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef) and n.name in functions]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    before = vars(store).copy()
    result = ns['_vnf_roadwarden_inventory_snapshot']()
    assert vars(store) == before  # Observation cannot alter native save variables.
    return result, ns


@given(shield=st.integers(0, 2), chisel=st.integers(0, 2), stoat=st.integers(0, 2),
       trophy=st.integers(0, 1), fish=st.integers(0, 30), traps=st.integers(0, 10))
def test_native_variants_are_not_quantities_and_trophy_is_not_duplicated(shield, chisel, stoat, trophy, fish, traps):
    rows, _ = observation(dict(item_shield=shield, item_magicchisel=chisel,
        item_stoat=stoat, item_furlesswolftrophy=trophy,
        item_rawfishtotalnumber=fish, item_fishtrap=traps))
    expected = {}
    if shield:
        expected['Kite Shield' if shield == 1 else 'Round Shield'] = 1
    if chisel:
        expected['Tool of Destruction' if chisel == 2 else 'Magic Chisel'] = 1
    if stoat:
        expected['Stoat (damaged)' if stoat == 1 else 'Stoat (perfect condition)'] = 1
    if trophy:
        expected['Furless Wolf Trophy'] = 1
    if fish:
        expected['Raw Fish'] = fish
    if traps:
        expected['Fish Trap'] = traps
    assert len(rows) == len(expected)
    assert {r['name']: r['quantity'] for r in rows} == expected


@given(flags=st.lists(st.booleans(), min_size=9, max_size=9))
def test_native_missing_possessions_appear_once(flags):
    facts = [
        ('item_horse', 'Horse'), ('item_rope', 'Rope'),
        ('item_fishtrap', 'Fish Trap'), ('item_scholaringredients', 'Alchemical Ingredients'),
        ('item_writinginstruments', 'Writing Instruments'), ('item_brokenknife', 'Broken Knife'),
        ('item_bugrepellent', 'Bug Repellent'), ('item_empresscarp', 'Empress Carp'),
        ('item_goblinspear', 'Goblin Spear'),
    ]
    rows, _ = observation({var: int(owned) for (var, _), owned in zip(facts, flags)})
    assert {r['name']: r['quantity'] for r in rows} == {
        name: 1 for (_, name), owned in zip(facts, flags) if owned}


def test_screen_selectors_are_names_not_possessions_or_write_authority():
    rows, ns = observation(dict(item_horse=1, item_horse01=7, item_travelequipment=1,
        item_travelset=8, item_trollurine=1, item_goblinrepellent=9,
        item_keysidle=10, coins=20, item_magicchisel=2, item_peltnorthberrytools=1))
    assert {r['name']: r['quantity'] for r in rows} == {
        'Horse': 1, 'Travel Equipment': 1, 'Troll Urine': 1,
        'Tool of Destruction': 1, 'Peltnorth Berry Tools': 1}
    names, _ = ns['_vnf_roadwarden_inventory_selector_tables']()
    assert names['horse01'] == 'Horse'
    assert names['travelset'] == 'Travel Equipment'
    assert names['goblinrepellent'] == 'Troll Urine'
    assert names['magicchisel2'] == 'Tool of Destruction'
    catalog = ns['_vnf_roadwarden_inventory_catalog']()
    assert len({r['var'] for r in catalog}) == len(catalog)
    raw_fish = next(r for r in catalog if r['var'] == 'item_rawfishtotalnumber')
    assert raw_fish['writable'] is False


@pytest.mark.parametrize('bad', [None, [], {}, '2', float('inf'), float('nan'), -2, 1.5])
def test_bad_count_does_not_empty_other_inventory(bad):
    rows, _ = observation(dict(item_rations=bad, item_rope=1))
    assert rows == [dict(name='Rope', type='quest_item', quantity=1)]


def test_native_readonly_blanket_and_bones_are_observed_from_real_variables():
    rows, ns = observation(dict(item_rawhide=1, item_pileofbones=1,
                                item_lostmanblanket=20, item_dragonbones=20))
    assert {r['name']: r['quantity'] for r in rows} == {'Old Blanket': 1, 'Human Bones': 1}
    catalog = {r['var']: r for r in ns['_vnf_roadwarden_inventory_catalog']()}
    assert not catalog['item_rawhide']['writable']
    assert not catalog['item_pileofbones']['writable']


@pytest.mark.parametrize('state', [0, 1, 2, 3, 7])
def test_logged_read_letter_state_is_one_possession(state):
    rows, _ = observation(dict(item_letterwhitemarshes=state))
    assert rows == ([dict(name='Letter from White Marshes', type='quest_item', quantity=1)]
                    if state in (1, 2) else [])


@pytest.mark.parametrize('value', [True, 1.0, 2**70])
def test_valid_count_emits_integer_quantity(value):
    rows, _ = observation(dict(item_rations=value))
    assert rows[0]['quantity'] == int(value)
    assert type(rows[0]['quantity']) is int


@given(amount=st.integers(min_value=1, max_value=20))
@pytest.mark.parametrize('pc_class', ['scholar', 'warrior', 'mage'])
def test_log_extras_follow_locally_verified_icon_visibility(pc_class, amount):
    # Logged screen/footer differences: teeth 21/25, mushroom 7/25, bait 3/25.
    # Qwen local audit (2026-10-04) established disabled teeth icon and
    # scholar ingredient grouping; these are not guessed enum thresholds.
    rows, _ = observation(dict(pc_class=pc_class, item_teethset=amount,
                                item_cavemushroom=amount, item_snakebait=amount))
    assert {r['name']: r['quantity'] for r in rows} == ({} if pc_class == 'scholar' else {
        'Cave Mushroom': 1, 'Snake Bait': amount})


def test_logged_aliases_and_group_icons_do_not_duplicate_possessions():
    rows, ns = observation(dict(item_snakebait=2, item_elkfur=1, item_sealskin=1))
    assert {r['name']: r['quantity'] for r in rows} == {
        'Snake Bait': 2, 'Elk Fur': 1, 'Seal Skin': 1}
    names, categories = ns['_vnf_roadwarden_inventory_selector_tables']()
    assert names['eudociaflower'] == 'Snake Bait'
    assert names['furs'] == 'Furs and Skins'
    assert categories['furs'] == 'Merchandise'
    catalog = ns['_vnf_roadwarden_inventory_catalog']()
    assert len([r for r in catalog if 'eudociaflower' in r['selectors']]) == 1
    assert not any(r['var'] in ('item_furs', 'item_eudociaflower') for r in catalog)


@given(value=st.integers(min_value=1, max_value=100))
def test_log_missing_possessions_are_readonly_and_unknown_counts_are_not_invented(value):
    names = {'item_mageamulets': 'Magical Amulets',
             'item_gambesonrepairset': 'Gambeson Repair Set',
             'item_sewingkit': 'Sewing Kit', 'item_bonebuckle': 'Decorative Buckle',
             'item_cookedfish': 'Roast Fish'}
    rows, ns = observation({var: value for var in names})
    assert {r['name'] for r in rows} == set(names.values())
    assert next(r for r in rows if r['name'] == 'Roast Fish')['quantity'] == value
    for row in rows:
        if row['name'] != 'Roast Fish':
            assert 'quantity' not in row
    catalog = {r['var']: r for r in ns['_vnf_roadwarden_inventory_catalog']()}
    assert all(not catalog[var]['writable'] for var in names)
    selectors, _ = ns['_vnf_roadwarden_inventory_selector_tables']()
    assert all(selector in selectors for selector in (
        'mageamulets', 'gambesonrepairset', 'sewingkit', 'bonebuckle', 'cookedfish',
        'eudociaflower', 'furs'))


def test_unknown_inventory_selector_carries_category_to_core():
    nodes = [node for node in module().body if isinstance(node, ast.FunctionDef)
             and node.name == '_vnf_roadwarden_inventory_transform']
    ns = dict(_vnf_inv_scan_active=[False], _VNF_RW_INV_CATEGORIES=[],
              _VNF_RW_ITEM_NAMES={'known': 'Known item'}, _VNF_RW_ITEM_CATEGORY={'known': 'Tools'})
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    screen = dict(_tag='menu', texts=['Inventory'], buttons=[
        dict(label=key, action_strs=['SetField field=item_detailedmenu value=' + key])
        for key in ('known', 'unlisted_selector')])
    ns['_vnf_roadwarden_inventory_transform']([screen])
    assert screen['_tag'] == 'inventory'
    assert [(b['label'], b['_category']) for b in screen['buttons']] == [
        ('Known item', 'Tools'), ('unlisted_selector', 'raw_item_actions')]


def test_named_uncategorized_selectors_keep_their_display_names():
    # These labels are already in our adapter catalog, not inferred from the
    # category table. An absent category does not make the selector unknown.
    expected = {'bonebuckle': 'Decorative Buckle', 'cookedfish': 'Roast Fish',
                'dragonbones': 'Dragon Bones', 'gambesonrepairset': 'Gambeson Repair Set',
                'mageamulets': 'Magical Amulets', 'sewingkit': 'Sewing Kit'}
    _, ns = observation({})
    names, categories = ns['_vnf_roadwarden_inventory_selector_tables']()
    ns.update(_vnf_inv_scan_active=[False], _VNF_RW_INV_CATEGORIES=[],
              _VNF_RW_ITEM_NAMES=names, _VNF_RW_ITEM_CATEGORY=categories)
    nodes = [node for node in module().body if isinstance(node, ast.FunctionDef)
             and node.name == '_vnf_roadwarden_inventory_transform']
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    screen = dict(_tag='menu', texts=['Inventory'], buttons=[
        dict(label=key, action_strs=['SetField field=item_detailedmenu value=' + key])
        for key in expected])
    ns['_vnf_roadwarden_inventory_transform']([screen])
    assert [b['label'] for b in screen['buttons']] == list(expected.values())
    assert all(b.get('_category') != 'raw_item_actions' for b in screen['buttons'])
