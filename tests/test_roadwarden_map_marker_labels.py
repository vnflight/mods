"""Map place markers read "Name: description", without icon-row zeros.

The marker for the current place (a Hide-only button) and the locked places
(NullAction) are labelled by their tooltip. The tooltip's icon row reaches the
author-text path as a run of "0" characters glued to the description
("Name\\n000000A massive inn..."), which agents saw.
Place names and descriptions below are invented.
"""
from types import SimpleNamespace as NS

import pytest

from test_image_label_provenance import transforms

FN = '_vnf_roadwarden_label_map_buttons'


def run(rows, screen='map_display'):
    ns = transforms(
        'roadwarden', [FN],
        renpy=NS(store=NS(pc_area=None, timescreen=1)),
        _VNF_ROADWARDEN_MAP_NAMES={},
        _vnf_rw_daylight_left=lambda: None,
    )
    result = ns[FN]([dict(_tag=screen, buttons=rows, texts=[])])
    return result, ns


def marker(label, actions=('Hide',)):
    return dict(label=label, _label_source='author', actions=list(actions),
                action_strs=['{} screen=map_display'.format(a) for a in actions])


@pytest.mark.parametrize('screen', ['map_display', 'map_onlyview'])
@pytest.mark.parametrize('label,expected', [
    # Logged shape: icon row as zeros glued to the first description line.
    (u'Thornwall Inn\n000000A walled inn by the road.\nA refuge from wolves.\nYou’re currently here.',
     u'Thornwall Inn: A walled inn by the road. A refuge from wolves. You’re currently here.'),
    (u'The Eastern Fork\n0A meeting of three roads.',
     u'The Eastern Fork: A meeting of three roads.'),
    # The icon row alone marks a place tooltip, whatever the name's casing.
    (u'Tunnels under the Hill\n000A dark passage.',
     u'Tunnels under the Hill: A dark passage.'),
    # A place with no icon row (not yet visited) gets the same separator.
    (u'Mossy Hamlet\nA small hamlet of beekeepers.',
     u'Mossy Hamlet: A small hamlet of beekeepers.'),
    # An empty icon row and descriptions wrapped over several lines.
    (u'Brann’s Camp\n\nA fort of the guard,\nwell supplied.',
     u'Brann’s Camp: A fort of the guard, well supplied.'),
    (u'Old Pálos\n00A village of potters\nand weavers.',
     u'Old Pálos: A village of potters and weavers.'),
    # Real numbers in the description are prose, not icons.
    (u'Old Mill\n3 millstones lie in the grass.',
     u'Old Mill: 3 millstones lie in the grass.'),
    (u'Quiet Ford\n0.5 leagues of shallow water.',
     u'Quiet Ford: 0.5 leagues of shallow water.'),
    (u'Stone Ring\n000 07 standing stones.',
     u'Stone Ring: 000 07 standing stones.'),
])
def test_place_marker_label_is_name_colon_description(screen, label, expected):
    for actions in (('Hide',), ('NullAction',)):
        row = marker(label, actions)
        result, ns = run([row], screen)
        btn = result[0]['buttons'][0]
        assert btn['label'] == expected
        assert btn['original_label'] == label
        # A second pass over published rows leaves them alone.
        assert ns[FN](result)[0]['buttons'][0]['label'] == expected


def test_notices_and_single_line_map_buttons_keep_their_labels():
    # Wrapped notices share the marker buttons (Hide / NullAction) but are
    # sentences, not "Name: description".
    labels = [u'Map Key',
              u'It’d be too late to go\nsomewhere you have not seen.',
              u'This road is currently\nblocked by a fallen oak.',
              u'You can’t currently\nget to this place.']
    rows = [marker(labels[0], ('ToggleScreen',)), marker(labels[1]),
            marker(labels[2], ('NullAction',)), marker(labels[3])]
    result, _ = run(rows)
    assert [b['label'] for b in result[0]['buttons']] == labels
    assert all('original_label' not in b for b in result[0]['buttons'])
