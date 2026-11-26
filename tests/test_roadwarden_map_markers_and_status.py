"""Roadwarden map markers, map-key icons, shop soap and the day limit.

- The map's arrows start at our marker: the Hide-only marker whose tooltip says
  "You’re currently here.", or names the place with either apostrophe. A
  locked place's Hide-only notice marker never counts as ours, and with no
  player marker there are no arrows (they used to start at the nearest
  destination).
- A map-key icon in a marker's tooltip reads as the facility word the
  destination entries use; an icon without one is dropped.
- Soap bought at a shop is listed in the inventory.
- "Day N/40" only when the game has a time limit.
Place names, descriptions and notices are invented.
"""
from types import SimpleNamespace as NS

from test_image_label_provenance import transforms
from test_roadwarden_hour_projection import getter, BASE

FN = '_vnf_roadwarden_label_map_buttons'
NAMES = {'ashford': 'Ash Ford', 'brindle': 'Brindle Hill', 'mossyhamlet': "Moss's Hamlet"}
HERE_TIP = u'Moss’s Hamlet\nA quiet village.\nYou’re currently here.'
LATE = u'It’d be too late to go\nsomewhere you have not seen.'
FACILITIES = {'mossyhamlet': [(None, 'shelter'), (None, 'water')]}


class Hide(object):
    pass


class Jump(object):
    pass


class SetField(object):
    def __init__(self, value):
        self.field, self.value = 'travel_destination', value


def place(xy, actions, tooltip=None):
    widget = NS(action=actions, hovered=[NS(value=tooltip)] if tooltip else None)
    return NS(x=xy[0] - 30, y=xy[1] - 30, w=60, h=60, widget=widget)


def route(dest, xy):
    focus = place(xy, [Hide(), SetField(dest), Jump()])
    return focus, dict(label='[unlabelled]', actions=['Hide', 'SetField', 'Jump'],
                       action_strs=['Hide screen=map_display',
                                    'SetField field=travel_destination value=' + dest, 'Jump'],
                       _displayable=focus.widget)


def marker(text, xy):
    focus = place(xy, [Hide()], text)
    return focus, dict(label=text, _label_source='author', actions=['Hide'],
                       action_strs=['Hide screen=map_display'], _displayable=focus.widget)


HERE = (500, 500)
# Ash Ford is nearest by travel time and lies west of us; Brindle Hill east.
WEST, EAST, NORTH = (400, 500), (600, 500), (500, 300)


def run(markers):
    store = NS(pc_area='mossyhamlet', timescreen=1, world_daylength=None, quarters=0,
               toashford=1, tobrindle=3, ashford_firsttime=1, brindle_firsttime=1)
    ns = transforms(
        'roadwarden', [FN, '_vnf_rw_fmt_quarters', '_vnf_rw_daylight_delta', '_vnf_rw_daylight_left'],
        renpy=NS(store=store, display=NS(focus=NS(focus_list=[m[0] for m in markers]))),
        _VNF_ROADWARDEN_MAP_NAMES=NAMES, _VNF_ROADWARDEN_VARPREFIX={},
        _VNF_ROADWARDEN_ALWAYS_VISITED=set(), _VNF_RW_PLACE_MARKER_XY={},
        _VNF_ROADWARDEN_FACILITIES=FACILITIES,
        _vnf_rw_area_display=NAMES.get, _vnf_get_focus_screen_name=lambda f: 'map_display',
        _vnf_is_sequence=lambda v: isinstance(v, (list, tuple)),
        _vnf_get_location_facilities=lambda place: [],
    )
    result = ns[FN]([dict(_tag='map_display', buttons=[m[1] for m in markers], texts=[])])
    return [b['label'] for b in result[0]['buttons']]


def ours(labels):
    return [label for label in labels if label.startswith(u'Moss')][0]


def entries(labels):
    return [label for label in labels if '[map:' in label]


def test_curly_apostrophe_marker_is_ours_beside_a_notice_marker():
    # Two Hide-only markers (ours and a locked place's notice); ours names the
    # place with a curly apostrophe. The arrows used to start at Ash Ford.
    labels = run([marker(HERE_TIP, HERE), marker(LATE, NORTH),
                  route('ashford', WEST), route('brindle', EAST)])
    assert entries(labels) == [u'← [map: Ash Ford — 15m]', u'→ [map: Brindle Hill — 45m]']


def test_currently_here_marker_is_ours_whatever_its_name():
    labels = run([marker(LATE, NORTH), route('ashford', WEST),
                  marker(u'The Old Hamlet\nA quiet village.\nYou’re currently here.', HERE),
                  route('brindle', EAST)])
    assert entries(labels) == [u'← [map: Ash Ford — 15m]', u'→ [map: Brindle Hill — 45m]']


def test_curly_name_marker_without_currently_here_is_ours():
    labels = run([marker(LATE, NORTH), route('ashford', WEST),
                  marker(u'Moss’s Hamlet\nA quiet village.', HERE), route('brindle', EAST)])
    assert entries(labels) == [u'← [map: Ash Ford — 15m]', u'→ [map: Brindle Hill — 45m]']


def test_no_player_marker_means_no_arrows():
    # A crossing with no marker of its own: a notice marker is not "us", and
    # nor is the nearest destination.
    labels = run([marker(LATE, NORTH), route('ashford', WEST), route('brindle', EAST)])
    assert entries(labels) == [u'[map: Ash Ford — 15m]', u'[map: Brindle Hill — 45m]']
    labels = run([route('ashford', WEST), route('brindle', EAST)])
    assert entries(labels) == [u'[map: Ash Ford — 15m]', u'[map: Brindle Hill — 45m]']


def test_map_key_icon_reads_as_the_facility_word():
    tip = u'Moss’s Hamlet\n<mapkeyx2shelter>\nA quiet village.\nYou’re currently here.'
    labels = run([marker(tip, HERE), route('ashford', WEST)])
    assert ours(labels) == u'Moss’s Hamlet (shelter): A quiet village. You’re currently here.'
    # Two known icons are both named; an unknown icon is dropped.
    tip = u'Moss’s Hamlet\n<mapkeyx2shelter><mapkeyx2dragon><mapkeyx2water>\nA quiet village.'
    labels = run([marker(tip, HERE), route('ashford', WEST)])
    assert ours(labels) == u'Moss’s Hamlet (shelter, water): A quiet village.'
    tip = u'Moss’s Hamlet\n<mapkeyx2dragon>\nA quiet village.'
    labels = run([marker(tip, HERE), route('ashford', WEST)])
    assert ours(labels) == u'Moss’s Hamlet: A quiet village.'


def stats(**values):
    store = NS(**dict(BASE, **values))
    return getter(store)()


def test_bought_soap_is_listed_in_the_inventory():
    inventory, _ = stats(item_soap=1)
    assert dict(name='Box of Soap', type='item', quantity=1) in inventory
    inventory, _ = stats(item_soap=0)
    assert not any(item['name'] == 'Box of Soap' for item in inventory)


def day(**values):
    return stats(**values)[1]['_summary'].split(' | ', 1)[0]


def test_day_shows_a_deadline_only_when_the_game_has_one():
    persistent = NS(difficultypick_advanced_world_deadline=40)
    assert day(difficulty=1, persistent=persistent) == 'Day 3'
    assert day(difficulty=2, persistent=persistent) == 'Day 3/40'
    assert day(difficulty=3, persistent=persistent) == 'Day 3/30'
    # Advanced options keep their own limit; 1000 means none.
    assert day(difficulty=1, difficultypick_advanced=1,
               persistent=NS(difficultypick_advanced_world_deadline=35)) == 'Day 3/35'
    assert day(difficultypick_advanced=1,
               persistent=NS(difficultypick_advanced_world_deadline=1000)) == 'Day 3'
    # The pick may live on persistent.
    assert day(persistent=NS(difficulty=2, difficultypick_advanced_world_deadline=40)) == 'Day 3/40'
