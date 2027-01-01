"""The read-only map's Visited list gives curly-apostrophe places an arrow.

The game's tooltips write "Howler’s Dell" (U+2019); our place names use
"Howler's Dell". The travel map reads tooltips through _tip_text; the view-only
map compared them raw, so those places got no compass arrow there. Place
names are invented.
"""
from types import SimpleNamespace as NS

from test_image_label_provenance import transforms

FN = '_vnf_roadwarden_label_map_buttons'
NAMES = {'brann': u"Brann's Camp", 'eastfork': u'The Eastern Fork', 'mossy': u'Mossy Hamlet'}


class Hide(object):
    pass


def marker(xy, tooltip):
    widget = NS(action=[Hide()], hovered=[NS(value=tooltip)])
    return NS(x=xy[0] - 30, y=xy[1] - 30, w=60, h=60, widget=widget)


def visited(focus, area='mossy'):
    store = NS(pc_area=area, timescreen=1)
    for name in NAMES:
        setattr(store, name + '_firsttime', 1)
        setattr(store, name + '_unlocked', True)
    ns = transforms(
        'roadwarden', [FN],
        renpy=NS(store=store, display=NS(focus=NS(focus_list=focus))),
        _VNF_ROADWARDEN_MAP_NAMES=NAMES, _VNF_ROADWARDEN_VARPREFIX={},
        _VNF_ROADWARDEN_ALWAYS_VISITED=set(), _VNF_RW_PLACE_MARKER_XY={},
        _vnf_rw_area_display=lambda area: NAMES.get(area.split('_')[0]), _vnf_get_focus_screen_name=lambda f: 'map_onlyview',
        _vnf_is_sequence=lambda v: isinstance(v, (list, tuple)),
        _vnf_get_location_facilities=lambda place: [],
        _vnf_rw_daylight_left=lambda: None,
    )
    result = ns[FN]([dict(_tag='map_onlyview', buttons=[], texts=[])])
    text = [t for t in result[0]['texts'] if t.startswith('Visited locations:')][0]
    return sorted(line.strip() for line in text.split('\n')[1:])


def test_curly_apostrophe_place_gets_an_arrow_on_the_read_only_map():
    focus = [
        marker((500, 500), u'Mossy Hamlet\nA quiet village. You’re currently here.'),
        marker((700, 500), u'Brann’s Camp\nA fort of the guard.'),
        marker((500, 200), u'The Eastern Fork\nA meeting of three roads.'),
    ]
    assert visited(focus) == sorted([u"- → Brann's Camp", u'- ↑ The Eastern Fork'])


def test_a_marker_whose_description_mentions_another_place_keeps_its_own_arrow():
    camp = marker((700, 500), u'Brann’s Camp\nA fort of the guard.')
    fork = marker((500, 200), u'The Eastern Fork\nThe road to Brann’s Camp starts here.')
    here = marker((500, 500), u'Mossy Hamlet\nYou’re currently here.')
    for focus in ([here, camp, fork], [here, fork, camp]):
        assert visited(focus) == sorted([u"- → Brann's Camp", u'- ↑ The Eastern Fork'])


def test_the_place_you_stand_in_is_not_listed_under_an_area_variant():
    here = marker((500, 500), u'Mossy Hamlet\nYou’re currently here.')
    rows = visited([here], area='mossy_night')
    assert len(rows) == 2 and not any('Mossy Hamlet' in row for row in rows)


def test_one_unreadable_marker_does_not_cost_later_markers_their_arrow():
    class Broken(object):
        @property
        def x(self):
            raise ValueError('focus rect gone')
    focus = [
        marker((500, 500), u'Mossy Hamlet\nA quiet village. You’re currently here.'),
        Broken(),
        marker((500, 200), u'The Eastern Fork\nA meeting of three roads.'),
    ]
    assert u'- ↑ The Eastern Fork' in visited(focus)
