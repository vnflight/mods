"""Shop labels from observed play (2026-10-05), without game source."""
import ast
from copy import deepcopy
from types import SimpleNamespace as NS

import pytest

from test_roadwarden_shim_api import module, SOURCE


def shop(texts, buttons):
    names = {'_vnf_roadwarden_shop_transform', '_vnf_roadwarden_inventory_catalog',
             '_vnf_roadwarden_shop_row_names', '_vnf_roadwarden_shop_row_prices', '_vnf_roadwarden_shop_rows', '_vnf_roadwarden_shop_offer_lines',
             '_vnf_rw_unavailable_note'}
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns = dict(renpy=NS(store=NS(coins=5, item_rations=2)),
              _VNF_NATIVE_DICT_TYPE=dict, _VNF_NATIVE_LIST_TYPE=list)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns['_vnf_roadwarden_shop_transform']([
        dict(_tag='shopscreen', texts=texts, buttons=deepcopy(buttons))])[0]


def test_logged_quarrels_offer_cannot_borrow_crossbow_description():
    # Runtime seq7277 offered the disabled crossbow for 30, but labelled the
    # two-coin SetField(item_crossbowquarrels, 5) as a crossbow with 5 quarrels.
    buttons = [dict(label='Buy: 30', actions=['NullAction'], is_disabled=True,
                    action_strs=['NullAction']),
               dict(label='Buy: 2', actions=['SetField', 'SetField', 'Notify'],
                    action_strs=['SetField field=item_crossbowquarrels value=5',
                                 'SetField field=coins value=3'],
                    _native_locator=('shopscreen', 5), is_disabled=False)]
    result = shop(['A Crossbow', 'A decent crossbow\nwith 5 quarrels.',
                   '5 Crossbow Quarrels', 'Ammunition.'], buttons)
    disabled, live = result['buttons']
    assert disabled['label'] == 'Buy A Crossbow: 30 (too expensive)'
    assert disabled['is_disabled'] is True
    assert live['label'] == 'Buy Crossbow Quarrels (+5): 2'
    assert live['is_disabled'] is False
    assert live['action_strs'] == buttons[1]['action_strs']
    assert live['_native_locator'] == buttons[1]['_native_locator']
    # Each offer's description is shown as the shop shows it.
    assert result['texts'] == ['Your resources: 5 dragon bones, 2 rations',
                               'A Crossbow: A decent crossbow with 5 quarrels.',
                               '5 Crossbow Quarrels: Ammunition.']


@pytest.mark.parametrize('key,name,misleading', [
    ('crossbowquarrels', 'Crossbow Quarrels', 'A crossbow with quarrels'),
    ('peltnorthberrytools', 'Peltnorth Berry Tools', 'A box of tools'),
    ('asterionbow', "Asterion's Bow", 'A crossbow'),
    ('rawfishtotalnumber', 'Raw Fish', 'A total number of fish traps'),
])
def test_exact_possession_key_beats_description_suffix(key, name, misleading):
    result = shop([misleading, 'Description.'], [dict(label='Buy', actions=['SetField'],
        action_strs=['SetField field=item_' + key + ' value=1', 'SetField field=coins value=3'])])
    assert result['buttons'][0]['label'] == 'Buy ' + name + ': 2'


@pytest.mark.parametrize('fields', [
    ['item_unknownquarrels'], ['item_crossbow', 'item_crossbowquarrels'],
])
def test_unknown_or_multiple_item_bindings_do_not_guess_product(fields):
    button = dict(label='Buy: 2', actions=['SetField'],
                  action_strs=['SetField field=' + field + ' value=1' for field in fields])
    result = shop(['A Crossbow', 'A decent crossbow with quarrels.'], [button])
    expected = 'Buy {}: 2'.format(fields[0][len('item_'):]) if len(fields) == 1 else 'Buy: 2'
    assert result['buttons'][0]['label'] == expected
    assert result['texts'][1:] == ['A Crossbow: A decent crossbow with quarrels.']


def test_unknown_same_price_offers_remain_distinguishable_without_layout_guess():
    buttons = [dict(label='Buy: 3', actions=['SetField'],
                    action_strs=['SetField field=' + key + ' value=1'],
                    _native_locator=('shopscreen', index))
               for index, key in enumerate(('item_tentpegs', 'item_bedroll'))]
    result = shop(['A Bedroll', 'Sleep outdoors.', 'Tent Pegs', 'For camping.'], buttons)
    assert [b['label'] for b in result['buttons']] == [
        'Buy tentpegs: 3', 'Buy bedroll: 3']
    for before, after in zip(buttons, result['buttons']):
        assert before['action_strs'] == after['action_strs']
        assert before['_native_locator'] == after['_native_locator']
        assert after['original_label'] == 'Buy: 3'
    assert 'A Bedroll: Sleep outdoors.' in result['texts']


def test_a_service_without_an_action_is_not_offered():
    row = shop(['Repair armor', 'Service description.'], [dict(label='Pay: 9999', actions=['NullAction'])])['buttons'][0]
    assert row['is_disabled'] is True and row['original_label'] == 'Pay: 9999'
    assert row['label'].startswith('Pay for Repair armor: 9999 (')


def test_service_and_close_labels_are_unchanged():
    result = shop(['Repair armor', 'Service description.'], [
        dict(label='Pay: 3', actions=['Function']),
        dict(label='[unlabelled]', actions=['Hide', 'Jump'],
             action_strs=['Hide screen=shopscreen', 'Jump label=peltnorthafterinteraction'])])
    assert [b['label'] for b in result['buttons']] == ['Pay for Repair armor: 3', '[close shop]']


@pytest.mark.parametrize('offer', [
    # Offers that hide the shop before jumping.
    dict(label='Barter', actions=['Hide', 'Jump'],
         action_strs=['Hide screen=shopscreen',
                      'Jump label=greenmountaintribechiefbarteringfordragonhorn01']),
    dict(label='Work for 2 hours', actions=['Hide', 'Jump'],
         action_strs=['Hide screen=shopscreen', 'Jump label=galerocksdinnerbuyingfoodlabor']),
])
@pytest.mark.parametrize('close', [
    # Play logs: every shop's close is Hide + Jump back to the scene (13
    # shops); the Creeks' adds a SetField.
    dict(label='[unlabelled]', actions=['Hide', 'Jump'],
         action_strs=['Hide screen=shopscreen', 'Jump label=greenmountaintribeafterinteraction']),
    dict(label='[unlabelled]', actions=['SetField', 'Hide', 'Jump'],
         action_strs=['SetField field=creeks_shop value=1', 'Hide screen=shopscreen',
                      'Jump label=creeksafterinteraction']),
    dict(label='[Image: gui/close.png]', _label_source='image', actions=['Hide'],
         action_strs=['Hide screen=shopscreen']),
])
def test_offers_that_hide_the_shop_keep_their_label(offer, close):
    result = shop(['Some item', 'Description.'], [offer, close])
    assert [b['label'] for b in result['buttons']] == [offer['label'], '[close shop]']


def test_a_labelled_hide_button_keeps_its_label():
    result = shop([], [dict(label='Leave', actions=['Hide', 'Jump'])])
    assert [b['label'] for b in result['buttons']] == ['Leave']


def _row_shop(order):
    # A tree probe: each offer is one row [name, icon, description,
    # button]; a service row can sit between item rows. Invented names.
    rows = {'item': ('Trail Bread', 'Keeps for days.', dict(label='Buy: 1', actions=['SetField'],
                     action_strs=['SetField field=item_rations value=4', 'SetField field=coins value=4'])),
            'service': ('Hot Supper', 'A meal by the fire.', dict(label='Pay: 2', actions=['Hide', 'Jump'])),
            'other': ('Spare Laces', 'For boots.', dict(label='Buy: 3', actions=['SetField'],
                      action_strs=['SetField field=item_laces value=1', 'SetField field=coins value=2']))}
    texts, text_paths, buttons = [], [], []
    for index, kind in enumerate(order):
        name, desc, button = rows[kind]
        texts += [name, desc]
        text_paths += [(0, 1, 6, 0, index, 0, 0), (0, 1, 6, 0, index, 2)]
        buttons.append(dict(button, _path=(0, 1, 6, 0, index, 3, 0)))
    return shop_with_paths(texts, text_paths, buttons)


def shop_with_paths(texts, text_paths, buttons):
    names = {'_vnf_roadwarden_shop_transform', '_vnf_roadwarden_inventory_catalog',
             '_vnf_roadwarden_shop_row_names', '_vnf_roadwarden_shop_row_prices', '_vnf_roadwarden_shop_rows', '_vnf_roadwarden_shop_offer_lines',
             '_vnf_rw_unavailable_note'}
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns = dict(renpy=NS(store=NS(coins=5, item_rations=2, item_laces=0)),
              _VNF_NATIVE_DICT_TYPE=dict, _VNF_NATIVE_LIST_TYPE=list)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns['_vnf_roadwarden_shop_transform']([
        dict(_tag='shopscreen', texts=texts, _text_paths=text_paths, buttons=deepcopy(buttons))])[0]


@pytest.mark.parametrize('order', [('item', 'service', 'other'), ('service', 'item', 'other'),
                                   ('item', 'other', 'service')])
def test_each_offer_is_named_from_its_own_tree_row(order):
    # Positional slicing assumed services come first and named the
    # middle service after the first item ("Pay for Food Rations: 2").
    labels = {b['label'] for b in _row_shop(order)['buttons']}
    assert labels == {'Buy Food Rations (+2): 1', 'Pay for Hot Supper: 2', 'Buy laces: 3'}


@pytest.mark.parametrize("stocked", [False, True])
def test_sale_tiles_show_the_terms_even_when_the_player_cannot_sell(stocked):
    close = dict(label="[unlabelled]", actions=["Hide", "Jump"])
    icon = dict(label="[unlabelled]", actions=["NullAction"], _label_source="image")
    sale = dict(label="Sell 3 loaves\nfor 1", actions=["SetField", "Notify"] if stocked else ["NullAction"],
                _native_locator=("shopscreen", 4), is_disabled=False)
    other = dict(label="Sell 2 beans\nfor 1", actions=["NullAction"], is_disabled=True)
    result = shop(["Bread", "Beans"], [close, icon, sale, other])
    assert result["texts"][1:] == ["Bread", "Beans"]
    exit_row, first, second = result["buttons"]
    assert exit_row["label"] == "[close shop]"
    assert first == dict(sale, is_disabled=not stocked)
    assert second == other


def test_column_paths_keep_ingredient_descriptions():
    texts = ['An Ingredient', 'Mint', 'Dill', 'Useful for...', 'Tea.', 'Soup.']
    paths = [(0, col, row) for col in range(2) for row in range(3)]
    buttons = [dict(_path=(0, 2, i), label='Buy', actions=['SetField'],
                    action_strs=['SetField field=item_' + name + ' value=1',
                                 'SetField field=coins value=3'])
               for i, name in enumerate(('mint', 'dill'))]
    assert shop_with_paths(texts, paths, buttons)['texts'][1:] == ['Mint: Tea.', 'Dill: Soup.']
    assert shop_with_paths(texts[:-1], paths[:-1], buttons)['texts'][1:] == texts[:-1]


def test_owned_offer_still_occupies_its_position_before_disabled_buy():
    result = shop(['Crossbow', 'Bow.', 'Quarrels', 'Ammo.'], [
        dict(label='You already have it', actions=['NullAction'], is_disabled=True),
        dict(label='Buy: 10', actions=['NullAction'], is_disabled=True)])
    owned, buy = result['buttons']
    assert owned['label'] == 'You already have it' and owned['is_disabled']
    assert buy['label'] == 'Buy Quarrels: 10 (too expensive)' and buy['is_disabled']


@pytest.mark.parametrize('price', ['2', '5', '?'])
def test_unavailable_offer_needs_evidence_for_a_price_warning(price):
    result = shop(['Lamp', 'Gives light.'], [dict(label='Buy: ' + price, actions=['NullAction'])])
    offer, = result['buttons']
    assert offer['label'] == 'Buy Lamp: ' + price + ' (unavailable)'
    assert offer['is_disabled'] is True


@pytest.mark.parametrize('field,value,label', [
    ('item_shield', 1, 'Kite Shield'), ('item_shield', 2, 'Round Shield'),
    ('item_magicchisel', 1, 'Magic Chisel'), ('item_magicchisel', 2, 'Tool of Destruction'),
    ('item_stoat', 2, 'Stoat (perfect condition)'), ('item_rations', 4, 'Food Rations (+2)'),
])
def test_a_value_that_names_the_item_is_not_a_quantity(field, value, label):
    row = shop(['An item', 'Description.'], [dict(label='Buy: 2', actions=['SetField'], action_strs=[
        'SetField field={} value={}'.format(field, value), 'SetField field=coins value=3'])])['buttons'][0]
    assert row['label'] == 'Buy {}: 2'.format(label)


def _ingredients(price_paths, mint='7'):
    texts = ['An Ingredient', 'Mint', 'Dill', 'Useful for...', 'Tea.', 'Soup.', mint, '2']
    paths = [(0, col, row) for col in range(2) for row in range(3)] + price_paths
    return shop_with_paths(texts, paths, [
        dict(_path=(0, 2, 0, 1), label='Buy', actions=['NullAction'], action_strs=['NullAction']),
        dict(_path=(0, 2, 1, 1), label='Buy', actions=['SetField'],
             action_strs=['SetField field=item_dill value=1', 'SetField field=coins value=3'])])


def test_an_unavailable_ingredient_keeps_the_price_drawn_beside_it():
    result = _ingredients([(0, 2, 0, 0), (0, 2, 1, 0)])
    assert [b['label'] for b in result['buttons']] == ['Buy Mint: 7 (too expensive)', 'Buy dill: 2']
    assert result['texts'][1:] == ['Mint: Tea.', 'Dill: Soup.']


@pytest.mark.parametrize('mint', ['7', '5', '2'])  # 5 and 2 are also the coins and the rations.
def test_a_price_of_no_certain_offer_is_still_shown(mint):
    result = _ingredients([(0, 3, 0), (0, 3, 1)], mint)
    assert [b['label'] for b in result['buttons']] == ['Buy Mint: ? (unavailable)', 'Buy dill: 2']
    assert result['texts'][1:] == ['Mint: Tea.', 'Dill: Soup.', 'Other numbers shown: ' + mint]


@pytest.mark.parametrize('drawn,inline,shown', [
    (['5'], False, '5'),            # Equal to the coins, which are not drawn.
    (['5', '2', '5'], False, '5'),  # Both counts are drawn beside it.
    (['5', '2', '7'], False, '7'),
    (['3'], True, '3'),             # Equal to the price written in "Buy: 3".
    (['5', '2'], False, '5, 2'),    # The counts, or a price: not certain.
])
def test_an_unmatched_price_equal_to_a_known_number_is_still_shown(drawn, inline, shown):
    buttons = [dict(_path=(0, 2, 0, 1), label='Buy', actions=['NullAction'], action_strs=['NullAction'])]
    if inline:
        buttons.append(dict(_path=(0, 2, 1, 1), label='Buy: 3', actions=['SetField'],
                            action_strs=['SetField field=item_dill value=1', 'SetField field=coins value=2']))
    texts = ['Mint', 'Tea.', 'Dill', 'Soup.'][:2 * len(buttons)]
    paths = [(0, 0, row) for row in range(len(texts))] + [(0, 3, row) for row in range(len(drawn))]
    result = shop_with_paths(texts + drawn, paths, buttons)
    assert result['buttons'][0]['label'] == 'Buy Mint: ? (unavailable)'
    assert result['texts'][-1] == 'Other numbers shown: ' + shown
