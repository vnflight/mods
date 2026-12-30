"""Remote inventory changes cannot assign arbitrary Ren'Py store variables."""
import ast
from types import SimpleNamespace

import pytest
from hypothesis import given, settings, strategies as st
from test_roadwarden_shim_api import module, SOURCE

# The shim's refusal shape (vnflight.rpy _vnf_refusal) and text helper.
SHIM = dict(_vnf_refusal=lambda reason, error, **fields: dict(
    fields, success=False, reason=reason, error=error, execution_applied=False),
    _vnf_text=lambda value, default=u'': u'{}'.format(value) or default)


def writer(store, debug=True):
    ns = dict(renpy=SimpleNamespace(store=store), _VNF_NATIVE_DICT_TYPE=dict,
              _VNF_NATIVE_LIST_TYPE=list, _vnf_operator_debug_enabled=lambda: debug, **SHIM)
    nodes = [node for node in module().body if isinstance(node, ast.FunctionDef)
        and node.name in ('_vnf_roadwarden_inventory_catalog', '_vnf_apply_inventory_changes')]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns['_vnf_apply_inventory_changes'], ns['_vnf_roadwarden_inventory_catalog']()


# Each example compiles the adapter source, slow on a loaded machine.
@settings(deadline=None)
@given(name=st.sampled_from(['vnf_player', 'persistent', '_vnf_command_capabilities', 'save_slot', 'item_not_inventory']),
       amount=st.one_of(st.integers(), st.none(), st.just({})))
def test_protected_store_names_and_prior_valid_changes_are_untouched(name, amount):
    store = SimpleNamespace(item_rations=0)
    sentinel = object()
    setattr(store, name, sentinel)
    change, _ = writer(store)
    result = change([dict(action='add', item='item_rations', amount=2),
                     dict(action='set', item=name, amount=amount)])
    assert not result['success']
    assert getattr(store, name) is sentinel and store.item_rations == 0


@pytest.mark.parametrize('amount', [None, {}, -1, 1.5, float('inf'), float('nan'), True, '2'])
def test_invalid_counts_do_not_mutate(amount):
    store = SimpleNamespace(item_rations=0)
    change, _ = writer(store)
    assert not change([dict(action='set', item='item_rations', amount=amount)])['success']
    assert store.item_rations == 0


def test_every_declared_item_can_be_added_set_and_removed_when_initially_unowned():
    store = SimpleNamespace()
    change, catalog = writer(store)
    names = {row['var'] for row in catalog if row['writable']}
    # The old 73 plus nine individually audited native variables, never raw fish.
    assert len(names) == 82
    assert 'item_rawfishtotalnumber' not in names
    for name in names:
        setattr(store, name, 0)
    for action, amount, expected in [('add', 1, 1), ('set', 0, 0), ('add', 1, 1), ('remove', 1, 0)]:
        assert change([dict(action=action, item=name, amount=amount) for name in names])['success']
        assert all(getattr(store, name) == expected for name in names)


@pytest.mark.parametrize('name,maximum', [
    ('item_shield', 2), ('item_magicchisel', 2), ('item_stoat', 2),
    ('item_horse', 1), ('item_rope', 1), ('item_scholaringredients', 1),
    ('item_writinginstruments', 1), ('item_brokenknife', 1),
    ('item_bugrepellent', 1), ('item_goblinspear', 1), ('item_furlesswolftrophy', 1),
    ('item_cavemushroom', 1),
])
def test_native_state_domains_reject_invalid_enum_or_flag_atomically(name, maximum):
    store = SimpleNamespace(item_rations=0, **{name: 0})
    change, _ = writer(store)
    assert change([dict(action='set', item=name, amount=maximum)])['success']
    result = change([dict(action='add', item='item_rations', amount=2),
                     dict(action='add', item=name, amount=1)])
    assert not result['success']
    assert getattr(store, name) == maximum and store.item_rations == 0


def test_every_single_possession_item_has_maximum_one():
    _, catalog = writer(SimpleNamespace())
    singles = [row for row in catalog if row['quantity'] == 'single']
    assert singles
    assert [row['var'] for row in singles if row['maximum'] != 1] == []


@pytest.mark.parametrize('name', ['item_rawfishtotalnumber', 'item_rawhide', 'item_pileofbones', 'item_horse01',
    'item_travelset', 'item_goblinrepellent', 'item_keysidle', 'coins',
    'item_mageamulets', 'item_gambesonrepairset', 'item_sewingkit',
    'item_bonebuckle', 'item_cookedfish', 'item_eudociaflower', 'item_furs'])
def test_derived_counts_and_screen_aliases_do_not_grant_writes(name):
    store = SimpleNamespace(item_rations=1, **{name: 2})
    change, _ = writer(store)
    assert not change([dict(action='set', item=name, amount=0)])['success']
    assert getattr(store, name) == 2


# Each example compiles the adapter source, slow on a loaded machine.
@settings(deadline=None)
@given(amount=st.integers(min_value=0, max_value=10000))
@pytest.mark.parametrize('name', ['item_rations', 'item_crossbowquarrels',
                                'item_fishtrap', 'item_empresscarp'])
def test_real_stack_counts_remain_counts(name, amount):
    store = SimpleNamespace(**{name: 0})
    change, _ = writer(store)
    assert change([dict(action='add', item=name, amount=amount)])['success']
    assert getattr(store, name) == amount


def test_legacy_write_domain_is_preserved_except_verified_value_bounds():
    # Pinned ca60e8d write domain, independent of the new catalog.
    legacy = set("""
        item_antlers item_arrow item_asterionbow item_asterionkey
        item_asterionspear item_asteriontablet item_asterionwine item_axe01
        item_axe02 item_axe03 item_beholderroot item_blindingpowder
        item_boartusks item_bonehook item_bonering item_boxfromdolmen
        item_bronzerod item_casket item_cavemushroom item_chicken
        item_cidercask item_crossbow item_crossbowquarrels item_dragonhorn
        item_dragonlingclaws item_dragonlingpaw item_elkfur item_furlesswolftrophy
        item_gambeson01 item_gambeson02 item_generichealingpotion item_ghoulblood
        item_golemglove item_griffonegg item_harepelt item_ironingot
        item_ironscraps item_lantern item_letterwhitemarshes item_linen
        item_machete item_magicalsapling item_magicchisel item_magicfruit
        item_magicpens item_mountainroadspear item_oceannecklace item_oldtunnelkey
        item_peltnorthberryclaw item_peltnorthberrytools item_piershedkey item_potiondolmen
        item_rations item_sealskin item_sharpeningpotion item_shield
        item_smallhealingpotion item_snakebait item_spices item_spidersilk
        item_spiritrock item_stingointment item_stoat item_teethset
        item_thaisletter item_thyrsusgift item_trapdoorkeydolmen item_travelequipment
        item_trollurine item_watchtowerkey item_wildplants item_wingedhourglass
        item_witheringdust
    """.split())
    additions = {"item_horse", "item_rope", "item_fishtrap", "item_scholaringredients",
                 "item_writinginstruments", "item_brokenknife", "item_bugrepellent",
                 "item_empresscarp", "item_goblinspear"}
    _, rows = writer(SimpleNamespace())
    assert {r["var"] for r in rows if r["writable"]} == legacy | additions


@pytest.mark.parametrize('current', [False, True, 2**70])
def test_native_boolean_and_large_integral_current_can_be_modified_in_debug(current):
    store = SimpleNamespace(item_rations=current)
    change, _ = writer(store)
    assert change([dict(action='add', item='item_rations', amount=2**70)])['success']
    assert store.item_rations == int(current) + 2**70


@pytest.mark.parametrize('amount', [0, 1, 2, 3, 7])
def test_read_letter_state_is_bounded_and_batch_stays_atomic(amount):
    store = SimpleNamespace(item_rations=0, item_letterwhitemarshes=1)
    change, _ = writer(store)
    result = change([dict(action='add', item='item_rations', amount=1),
                     dict(action='set', item='item_letterwhitemarshes', amount=amount)])
    assert result['success'] == (amount <= 2)
    assert store.item_rations == (1 if amount <= 2 else 0)
    assert store.item_letterwhitemarshes == (amount if amount <= 2 else 1)


def test_direct_writer_requires_operator_debug_marker():
    store = SimpleNamespace(item_rations=2)
    change, _ = writer(store, debug=False)
    assert not change([dict(action='set', item='item_rations', amount=0)])['success']
    assert store.item_rations == 2


def test_direct_stats_writer_requires_operator_debug_marker():
    store = SimpleNamespace(pc_hp=3)
    ns = dict(renpy=SimpleNamespace(store=store), vnf_player=SimpleNamespace(debug=True, stat_mode='debug'),
              _vnf_operator_debug_enabled=lambda: False, **SHIM)
    node = next(n for n in module().body if isinstance(n, ast.FunctionDef)
                and n.name == '_vnf_apply_stats_changes')
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), ns)
    assert not ns[node.name]({'pc_hp': 5})['success']
    assert store.pc_hp == 3
