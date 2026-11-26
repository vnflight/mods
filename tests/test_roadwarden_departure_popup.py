"""The High Island departure popup above the travel map.

The popup (world_popupnarration_box) opens over the travel map. Its only
button is an image-only close (Hide of the popup), read "[unlabelled]"; and
the map's header and expedition note were listed under it as if they were
the popup's text. Place names are invented.
"""
from types import SimpleNamespace as NS

from test_image_label_provenance import transforms

FN = '_vnf_roadwarden_label_map_buttons'


def run(with_popup):
    store = NS(pc_area='mossy', timescreen=1)
    ns = transforms(
        'roadwarden', [FN, '_vnf_rw_fmt_quarters', '_vnf_rw_daylight_delta', '_vnf_rw_daylight_left'],
        renpy=NS(store=store, display=NS(focus=NS(focus_list=[]))),
        _VNF_ROADWARDEN_MAP_NAMES={'mossy': 'Mossy Hamlet'}, _VNF_ROADWARDEN_VARPREFIX={},
        _VNF_ROADWARDEN_ALWAYS_VISITED=set(), _VNF_RW_PLACE_MARKER_XY={},
        _VNF_ROADWARDEN_DEPARTURE_POINTS={'pier': 'the pier'},
        _vnf_rw_area_display={'mossy': 'Mossy Hamlet'}.get,
        _vnf_get_focus_screen_name=lambda f: 'map_display',
        _vnf_is_sequence=lambda v: isinstance(v, (list, tuple)),
        _vnf_get_location_facilities=lambda place: [],
    )
    depart = dict(label='[hamlet]', actions=['SetField', 'SetField', 'Show'],
                  action_strs=['SetField field=world_popupnarration_name value=highislandprep',
                               'SetField field=highisland_journey_startingpoint value=pier',
                               'Show screen=world_popupnarration_box'])
    screens = [dict(_tag='map_display', buttons=[depart], texts=[])]
    if with_popup:
        screens.append(dict(_tag='world_popupnarration_box', texts=['The crew waits.'], buttons=[
            dict(label='[unlabelled]', actions=['Hide'],
                 action_strs=['Hide screen=world_popupnarration_box'])]))
    return {s['_tag']: s for s in ns[FN](screens)}


def test_map_notes_are_listed_without_the_popup():
    out = run(False)['map_display']
    assert out['texts'][0].startswith('[Interactive travel map')
    # Row arrows are bearings from here, not road directions; the header says so.
    assert "compass bearing from your current position, not the road's direction" in out['texts'][0]
    assert any(t.startswith('Expedition: the [depart: ...]') for t in out['texts'])


def test_popup_close_is_named_and_map_notes_are_not_under_it():
    out = run(True)
    popup = out['world_popupnarration_box']
    assert [b['label'] for b in popup['buttons']] == ['[close]']
    assert popup['buttons'][0]['original_label'] == '[unlabelled]'
    assert popup['texts'] == ['The crew waits.']
    texts = out['map_display']['texts']
    assert not any(t.startswith('[Interactive travel map') or t.startswith('Expedition:')
                   for t in texts)
    assert len(out['map_display']['_text_paths']) == len(texts)
    # The departure entry itself stays listed and named.
    assert out['map_display']['buttons'][0]['label'].startswith('[depart: the pier]')


def test_a_labelled_popup_button_keeps_its_label():
    popup = dict(_tag='world_popupnarration_box', texts=[], buttons=[
        dict(label='Gather the crew', actions=['Hide', 'Jump'])])
    ns = transforms('roadwarden', [FN], renpy=NS(store=NS(pc_area=None, timescreen=1)),
                    _VNF_ROADWARDEN_MAP_NAMES={})
    assert ns[FN]([popup])[0]['buttons'][0]['label'] == 'Gather the crew'
