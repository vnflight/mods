"""Locked map markers: their notice is the reason on their place's entry.

Near dusk a locked place's marker carries only a notice ("It'd be too late
to ..."), at the spot the place had while routable. The adapter learns marker
positions from routable markers, ties a notice to its place's synthesized
entry, and never names a place the player has not visited. Place names and
notices are invented.
"""
from types import SimpleNamespace as NS

from test_image_label_provenance import transforms

FN = '_vnf_roadwarden_label_map_buttons'
NAMES = {'ashford': 'Ash Ford', 'brindle': 'Brindle Hill', 'mossyhamlet': 'Mossy Hamlet',
         'coldwell': 'Cold Well'}
LATE = u'It’d be too late to go\nsomewhere you have not seen.'
LATE_TEXT = u'It’d be too late to go somewhere you have not seen.'
CLOSED = u'You can’t currently\nget to this place.'


class Hide(object):
    pass


class Jump(object):
    pass


class NullAction(object):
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


def notice(text, xy, action=Hide):
    focus = place(xy, [action()], text)
    return focus, dict(label=text, _label_source='author', actions=[action.__name__],
                       action_strs=[action.__name__ + ' screen=map_display'],
                       _displayable=focus.widget)


HERE = (500, 500)
WEST, EAST, NORTH = (400, 520), (600, 520), (500, 300)


def run(markers, cache, left=None, unlocked=('ashford', 'brindle', 'coldwell')):
    store = NS(pc_area='mossyhamlet', timescreen=1, world_daylength=left, quarters=0,
               toashford=2, tobrindle=3, tocoldwell=4, brindle_firsttime=1)
    for name in unlocked:
        setattr(store, name + '_unlocked', True)
    here = place(HERE, [Hide()], u'Mossy Hamlet\nA quiet village.')
    focus = [here] + [m[0] for m in markers]
    buttons = [dict(label=u'Mossy Hamlet\nA quiet village.', _label_source='author',
                    actions=['Hide'], action_strs=['Hide screen=map_display'],
                    _displayable=here.widget)] + [m[1] for m in markers]
    ns = transforms(
        'roadwarden', [FN, '_vnf_rw_fmt_quarters', '_vnf_rw_daylight_delta', '_vnf_rw_daylight_left'],
        renpy=NS(store=store, display=NS(focus=NS(focus_list=focus))),
        _VNF_ROADWARDEN_MAP_NAMES=NAMES, _VNF_ROADWARDEN_VARPREFIX={},
        _VNF_ROADWARDEN_ALWAYS_VISITED=set(), _VNF_RW_PLACE_MARKER_XY=cache,
        _vnf_rw_area_display=NAMES.get, _vnf_get_focus_screen_name=lambda f: 'map_display',
        _vnf_is_sequence=lambda v: isinstance(v, (list, tuple)),
        _vnf_get_location_facilities=lambda place: [],
    )
    result = ns[FN]([dict(_tag='map_display', buttons=buttons, texts=[])])
    return [b['label'] for b in result[0]['buttons']]


def test_locked_marker_notice_merges_into_its_place_without_naming_it():
    cache = {}
    labels = run([route('ashford', WEST), route('brindle', EAST)], cache, left=20)
    assert u'← [map: unexplored — 30m]' in labels
    assert u'→ [map: Brindle Hill — 45m]' in labels
    # Dusk: both markers keep their spots and carry the same notice.
    labels = run([notice(LATE, WEST), notice(LATE, EAST)], cache, left=1)
    for expected in (u'← [too late today: 30m travel, 15m of daylight left] unexplored: ',
                     u'→ [too late today: 45m travel, 15m of daylight left] Brindle Hill: '):
        assert expected + LATE_TEXT in labels
    assert not any(label.startswith(u'It’d') for label in labels)
    assert not any('Ash Ford' in label for label in labels)
    # A place that never had a routable marker here keeps a bare entry.
    assert u'[too late today: 1h travel, 15m of daylight left] unexplored' in labels


def test_unavailable_place_carries_its_marker_reason():
    cache = {}
    run([route('coldwell', NORTH)], cache, left=20, unlocked=('coldwell',))
    labels = run([notice(CLOSED, NORTH, NullAction)], cache, left=None, unlocked=('coldwell',))
    labels = [label for label in labels if 'Mossy' not in label]
    assert labels == [u'↑ [not available now] unexplored: You can’t currently get to this place.']


def test_unplaced_identical_notices_are_listed_once():
    labels = run([notice(LATE, WEST), notice(LATE, EAST), notice(CLOSED, NORTH)], {},
                 left=1, unlocked=())
    notices = [label for label in labels if 'Mossy' not in label]
    assert sorted(notices) == sorted([LATE, CLOSED])
