"""The shim names inline label images ("<d6> Climb"); the icon prefix
replaces that name so Roadwarden labels read as before. Labels are invented."""
import pytest

from test_image_label_provenance import transforms

TAGS = {'d6': '[chance]', 'coin': '[cost]'}


def ns():
    return transforms('roadwarden', ['_vnf_rw_drop_image_names', '_vnf_roadwarden_augment_dice',
                                     '_vnf_roadwarden_tag_dice'],
                      _VNF_RW_CHOICE_IMAGE_TAGS=TAGS, _VNF_RW_IMAGE_TAGS=TAGS)


@pytest.mark.parametrize('label,tags,expected', [
    (u'<d6> Climb the wall.', ['d6'], u'[chance] Climb the wall.'),
    (u'<coin> Pay the ferryman.', ['gui/coin.png'], u'[cost] Pay the ferryman.'),
    (u'<rune> Read the stone.', ['rune'], u'[special] Read the stone.'),
    # The older shape (image dropped) still reads the same.
    (u' Climb the wall.', ['d6'], u'[chance] Climb the wall.'),
    (u'Rest here.', [], u'Rest here.'),
])
def test_choice_icon_prefix_replaces_the_drawn_image_name(label, tags, expected):
    choice = dict(label=label, _image_tags=tags)
    out = ns()['_vnf_roadwarden_augment_dice'](dict(choices=[choice]))
    assert out['choices'][0]['label'] == expected


def test_choice_button_icon_prefix_replaces_the_drawn_image_name():
    rows = [dict(label=u'<d6> Climb the wall.', actions=['ChoiceReturn'], _image_tags=['d6'], has_image=True),
            dict(label=u'<rune> Read the stone.', actions=['ChoiceReturn'], _image_tags=['rune'], has_image=True)]
    out = ns()['_vnf_roadwarden_tag_dice']([dict(buttons=rows)])
    assert [b['label'] for b in out[0]['buttons']] == [u'[chance] Climb the wall.', u'[special] Read the stone.']


def test_disabled_placeholder_with_only_an_image_is_still_dropped():
    choice = dict(label=u'<d6> (disabled)', _image_tags=['d6'], disabled=True)
    assert ns()['_vnf_roadwarden_augment_dice'](dict(choices=[choice]))['choices'] == []
