"""Map entries that read the same get their marker's compass bearing.

The travel map's eight arrows can give two entries the same label ("2: ↖
[map: unexplored — 15m]" and "3: ↖ [map: unexplored — 15m]"). Only
those entries get the bearing of their marker after the arrow ("↖ 310°");
unique entries are unchanged. Place names are invented.
"""
from types import SimpleNamespace as NS

from test_image_label_provenance import transforms

FN = '_vnf_roadwarden_label_map_buttons'
NAMES = {'ashford': 'Ash Ford', 'brindle': 'Brindle Hill', 'mossyhamlet': 'Mossy Hamlet',
         'coldwell': 'Cold Well', 'dunmoor': 'Dun Moor'}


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


HERE = (500, 500)
# Both north-west of us (an ↖ arrow), at 308.7° and 329.7°.
NW_LOW, NW_HIGH = (400, 420), (430, 380)
EAST = (600, 520)


def run(markers, cache, unlocked=(), dist=None, visited=('brindle',)):
    store = NS(pc_area='mossyhamlet', timescreen=1, world_daylength=None, quarters=0)
    for name, quarters in (dist or dict(ashford=1, coldwell=1, dunmoor=1, brindle=3)).items():
        setattr(store, 'to' + name, quarters)
    for name in visited:
        setattr(store, name + '_firsttime', 1)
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
    return [b['label'] for b in result[0]['buttons'] if 'Mossy' not in b['label']]


def test_same_arrow_same_name_entries_get_distinct_bearings():
    markers = [route('ashford', NW_LOW), route('coldwell', NW_HIGH), route('brindle', EAST)]
    labels = run(markers, {})
    assert labels == [u'↖ 310° [map: unexplored — 15m]',
                      u'↖ 330° [map: unexplored — 15m]',
                      u'→ [map: Brindle Hill — 45m]']
    # Stable across reads.
    assert run(markers, {}) == labels


def test_unique_entries_are_unchanged():
    labels = run([route('ashford', NW_LOW), route('coldwell', NW_HIGH)], {},
                 dist=dict(ashford=1, coldwell=2))
    assert labels == [u'↖ [map: unexplored — 15m]', u'↖ [map: unexplored — 30m]']


def test_bearings_in_whole_degrees_when_five_degree_steps_match():
    # 308.3° and 309.0° both round to 310°.
    labels = run([route('ashford', (400, 419)), route('coldwell', (400, 421))], {})
    assert sorted(labels) == [u'↖ 308° [map: unexplored — 15m]',
                              u'↖ 309° [map: unexplored — 15m]']


def test_locked_entries_that_read_the_same_get_bearings():
    cache = {}
    run([route('ashford', NW_LOW), route('coldwell', NW_HIGH)], cache)
    # Neither place is routable now; their markers keep their spots.
    labels = run([route('brindle', EAST)], cache, unlocked=('ashford', 'coldwell'),
                 dist=dict(ashford=100, coldwell=100, brindle=3))
    assert labels == [u'→ [map: Brindle Hill — 45m]',
                      u'↖ 310° [not available now] unexplored',
                      u'↖ 330° [not available now] unexplored']
