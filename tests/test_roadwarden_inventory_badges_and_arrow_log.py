"""Roadwarden inventory badges, arrow-rect logging and sell rows.

- The number the inventory draws after a category label is a quantity badge on
  one of its icons (the coin count beside "Merchandise"), not an item count:
  the categories line no longer shows it as "(N)".
- The map logs the marker rects each arrow used, once per change at a place,
  so a debug log can show whether a marker's rect changes size between reads.
Place names are invented.
"""
from types import SimpleNamespace as NS

from test_image_label_provenance import transforms
from test_roadwarden_map_markers_and_status import FN, NAMES, FACILITIES, HERE_TIP, HERE, WEST, EAST, route, marker

INV = '_vnf_roadwarden_inventory_transform'


def inventory(texts):
    ns = transforms('roadwarden', [INV], _vnf_inv_scan_active=[False],
                    _VNF_RW_INV_CATEGORIES={'Supplies', 'Merchandise', 'Equipment', 'Weapons'},
                    _VNF_RW_ITEM_NAMES={'coins': 'Coins'}, _VNF_RW_ITEM_CATEGORY={'coins': 'Merchandise'},
                    renpy=NS(store=NS()))
    screen = dict(_tag='menu', texts=texts, buttons=[
        dict(label='[coins]', action_strs=['SetField field=item_detailedmenu value=coins'])])
    return ns[INV]([screen])[0]['texts']


def test_icon_badges_after_a_category_are_not_item_counts():
    texts = inventory(['3', 'Supplies', '2', 'Merchandise', '5', 'Equipment', 'Weapons', '4', 'Inventory'])
    assert texts == ['Inventory', 'Categories: Supplies, Merchandise, Equipment, Weapons']
    # The selected item's tooltip is still kept.
    texts = inventory(['A Pouch', 'Holds coins.', 'Supplies', '2', 'Merchandise', '7', 'Inventory'])
    assert texts == ['Inventory', 'Categories: Supplies, Merchandise', 'Selected: A Pouch - Holds coins.']


def map_read(markers, logged, lines):
    store = NS(pc_area='mossyhamlet', timescreen=1, world_daylength=None, quarters=0,
               toashford=1, tobrindle=3, ashford_firsttime=1, brindle_firsttime=1)
    ns = transforms(
        'roadwarden', [FN, '_vnf_rw_fmt_quarters', '_vnf_rw_daylight_delta', '_vnf_rw_daylight_left'],
        renpy=NS(store=store, display=NS(focus=NS(focus_list=[m[0] for m in markers]))),
        _VNF_ROADWARDEN_MAP_NAMES=NAMES, _VNF_ROADWARDEN_VARPREFIX={},
        _VNF_ROADWARDEN_ALWAYS_VISITED=set(), _VNF_RW_PLACE_MARKER_XY={},
        _VNF_RW_ARROW_RECTS_LOGGED=logged, _vnf_log=lines.append,
        _VNF_ROADWARDEN_FACILITIES=FACILITIES,
        _vnf_rw_area_display=NAMES.get, _vnf_get_focus_screen_name=lambda f: 'map_display',
        _vnf_is_sequence=lambda v: isinstance(v, (list, tuple)),
        _vnf_get_location_facilities=lambda place: [],
    )
    ns[FN]([dict(_tag='map_display', buttons=[m[1] for m in markers], texts=[])])


def test_arrow_rects_are_logged_once_per_change():
    logged, lines = {}, []
    markers = lambda: [marker(HERE_TIP, HERE), route('ashford', WEST), route('brindle', EAST)]
    map_read(markers(), logged, lines)
    assert lines == [u'RW map arrows at mossyhamlet: here 470,470 60x60 | '
                     u'ashford 370,470 60x60 ←; brindle 570,470 60x60 →']
    map_read(markers(), logged, lines)
    assert len(lines) == 1  # same rects: nothing new
    grown = markers()
    grown[2][0].w, grown[2][0].x = 90, 555  # Brindle's rect grows; its centre moves
    map_read(grown, logged, lines)
    assert len(lines) == 2 and u'brindle 555,470 90x60 →' in lines[1]


def test_no_arrow_line_without_a_player_marker():
    logged, lines = {}, []
    map_read([route('ashford', WEST), route('brindle', EAST)], logged, lines)
    assert lines == []


SELL_NAMES = {'rawfish': 'Raw Fish', 'axe02': 'Axe (2nd)', 'elkfur': 'Elk Fur'}


def test_numbered_sell_rows_read_the_catalog_name():
    # 'rawfish01' feeds the Raw Fish row; an exact selector still wins
    # ('axe02'), and an unknown one stays raw.
    jumps = ['Jump label=marketsellingrawfish01', 'Jump label=marketsellingaxe02',
             'Jump label=marketsellingelkfur', 'Jump label=marketsellingmystery07']
    expected = ['[Sell: Raw Fish]', '[Sell: Axe (2nd)]', '[Sell: Elk Fur]', '[Sell: mystery07]']
    import re
    fn = '_vnf_roadwarden_sell_transform'
    ns = transforms('roadwarden', [fn], _SELL_SCR_RE=re.compile(r'selling(\w+)$'),
                    _VNF_RW_ITEM_NAMES=SELL_NAMES)
    rows = [dict(label='[unlabelled]', action_strs=[j]) for j in jumps]
    ns[fn]([dict(_tag='selling', buttons=rows, texts=[])])
    assert [r['label'] for r in rows] == expected
    fn = '_vnf_roadwarden_selling_labels'
    ns = transforms('roadwarden', [fn], _SELL_LABEL_RE=re.compile(r'selling(\w+)$'),
                    _VNF_RW_ITEM_NAMES=SELL_NAMES)
    actions = [dict(screen='selling', source='button', label='', action_strs=[j]) for j in jumps]
    ns[fn](actions, None)
    assert [a['label'] for a in actions] == expected
