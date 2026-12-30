"""Rest-panel costs belong to the option or room they sit beside."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace as NS

from test_roadwarden_shim_api import module
from paired_core import core_root

CORE = Path(core_root())
sys.path[:0] = [str(CORE / 'tests'), str(CORE / 'src')]
from test_shim_static import load_shim_functions


class Image:
    def __init__(self, name):
        self.filename = 'gui/statuspoints/' + name + '.png'


class Box:
    def __init__(self, *children):
        self.children = list(children)


class Button:
    def __init__(self, label):
        self.child = NS(text=label)


def transform(root):
    names = {'_vnf_rw_statuspoint_effect', '_vnf_rw_rest_effects', '_vnf_roadwarden_rest_transform',
             '_vnf_rw_bed_price', '_vnf_rw_bed_label'}
    ns = load_shim_functions('_vnf_group_by_section')
    ns.update(renpy=NS(get_screen=lambda tag: NS(child=root), store=NS(coins=4, item_rations=0)),
              _vnf_add_screen_transform=lambda *a, **k: None)
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(nodes) == len(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), 'roadwarden', 'exec'), ns)
    return ns['_vnf_roadwarden_rest_transform']


def row(widget, label, section, actions=('Return',)):
    return dict(label=label, actions=list(actions), action_strs=[], _section=section, _displayable=widget)


def screen(texts, sections, buttons):
    return dict(_tag='restscreen', texts=list(texts), _text_sections=list(sections), buttons=buttons)


def test_two_rooms_keep_their_own_costs_including_a_shared_one():
    # An inn: "-1 appearance" in both rooms; the old walk kept one and split by count.
    hall, attic, close = Button('Sleep'), Button('Sleep'), Button('')
    root = Box(Box(Image('minus1hp'), Image('minus2food'), Image('minus1appearance'), hall),
               Box(Image('plus1hp'), Image('minus1appearance'), attic), close)
    scr = screen(['Sleeping in the main hall', 'The bear fur...', 'Sleeping in the attic', 'Plenty of space.'],
                 [1, 1, 2, 2], [row(hall, 'Sleep', 1), row(attic, 'Sleep', 2), row(close, '', 0, ['Hide'])])
    texts = transform(root)([scr])[0]['texts']
    assert texts[0] == 'Sleeping in the main hall: The bear fur... Effects: -1 hp, -2 food, -1 appearance'
    assert texts[1] == 'Sleeping in the attic: Plenty of space. Effects: +1 hp, -1 appearance'


def test_one_room_with_two_ways_to_pay_names_each_option():
    # Gale Rocks house: pay in bones or in labour; both cost sets merged before.
    rent, work, close = Button('Rent: 2'), Button('Work'), Button('')
    root = Box(Box(Box(Image('plus1hp'), Image('minus2food'), Image('minus1appearance'), rent),
                   Box(Image('minus3food'), Image('minus2appearance'), work)), close)
    scr = screen(['Sleeping at a house', 'An elder allows you to stay.'], [1, 1],
                 [row(rent, 'Rent: 2', 1), row(work, 'Work', 1), row(close, '', 0, ['Hide'])])
    text = transform(root)([scr])[0]['texts'][0]
    assert text == ('Sleeping at a house: An elder allows you to stay. '
                    'Effects of [Rent: 2 dragon bones]: +1 hp, -2 food, -1 appearance. '
                    'Effects of [Work]: -3 food, -2 appearance.')


def test_an_icon_outside_every_room_is_reported_as_unclear():
    a, b = Button('Sleep'), Button('Sleep')
    root = Box(Image('minus1food'), Box(Image('plus1hp'), a), Box(Image('plus2hp'), b))
    scr = screen(['Room A', 'Desc A', 'Room B', 'Desc B'], [1, 1, 2, 2], [row(a, 'Sleep', 1), row(b, 'Sleep', 2)])
    texts = transform(root)([scr])[0]['texts']
    assert texts[:3] == ['Room A: Desc A Effects: +1 hp', 'Room B: Desc B Effects: +2 hp',
                         'Effects (option unclear): -1 food']


def test_two_options_with_icons_beside_only_one_still_name_it():
    # A room-wide line would hide that the cost is Rent's.
    rent, work = Button('Rent: 2'), Button('Work')
    root = Box(Box(Box(Image('minus2food'), rent), Box(work)))
    scr = screen(['Sleeping at a house', 'Choose rent or work.'], [1, 1],
                 [row(rent, 'Rent: 2', 1), row(work, 'Work', 1)])
    text = transform(root)([scr])[0]['texts'][0]
    assert text == 'Sleeping at a house: Choose rent or work. Effects of [Rent: 2 dragon bones]: -2 food.'


def test_each_bed_is_named_by_its_room_and_an_unaffordable_one_is_listed_disabled():
    # An inn whose beds read "Rest: 0" and "Rest: 2": the paid bed
    # (4 coins short of nothing here, but NullAction when unaffordable) was
    # loose text and the free one a bare price.
    village, inn = Button('Rest: 0'), Button('Rest: 9')
    root = Box(Box(Image('plus1hp'), village), Box(Image('plus2hp'), inn))
    scr = screen(['Resting in the village', 'Chores all day.', 'Resting at the inn', 'A fancy meal.'],
                 [1, 1, 2, 2], [row(village, 'Rest: 0', 1), row(inn, 'Rest: 9', 2, ['NullAction'])])
    out = transform(root)([scr])[0]
    beds = {b['label']: b for b in out['buttons']}
    assert set(beds) == {'Resting in the village: free', 'Resting at the inn: 9 dragon bones (you have 4)'}
    assert beds['Resting in the village: free']['_category'] == 'rest_free'
    paid = beds['Resting at the inn: 9 dragon bones (you have 4)']
    assert paid['is_disabled'] and paid['_category'] == 'rest_paid'
    assert not any(t.startswith('Rest:') for t in out['texts'])


def test_a_rent_price_in_rations_is_still_a_paid_bed():
    # "Rent: 2 rations" fell through to SLEEP (FREE).
    sleep, rent = Button('Sleep'), Button('Rent: 2 rations')
    root = Box(Box(Image('plus1hp'), sleep, rent))
    scr = screen(['A camp', 'A fire and a tent.'], [1, 1],
                 [row(sleep, 'Sleep', 1), row(rent, 'Rent: 2 rations', 1)])
    beds = {b['label']: b['_category'] for b in transform(root)([scr])[0]['buttons']}
    assert beds == {'Sleep': 'rest_free', 'Rent: 2 rations': 'rest_paid'}


def test_with_two_rooms_each_bed_names_its_room():
    # Two "Rent" buttons for one room and a bare "Sleep" for the
    # other did not say which bed was which.
    sleep, coin, food = Button('Sleep'), Button('Rent: 1'), Button('Rent: 2 rations')
    root = Box(Box(Image('minus1hp'), sleep), Box(Image('plus1hp'), coin, food))
    scr = screen(['Sleeping in the hall', 'A bear fur.', 'Sleeping upstairs', 'Plenty of furs.'],
                 [1, 1, 2, 2],
                 [row(sleep, 'Sleep', 1), row(coin, 'Rent: 1', 2), row(food, 'Rent: 2 rations', 2)])
    labels = [b['label'] for b in transform(root)([scr])[0]['buttons']]
    assert labels == ['Sleep (Sleeping in the hall)',
                      'Rent: 1 dragon bones (Sleeping upstairs)',
                      'Rent: 2 rations (Sleeping upstairs)']


def test_one_room_keeps_plain_labels():
    sleep, rent = Button('Sleep'), Button('Rent: 1')
    root = Box(Box(Image('plus1hp'), sleep, rent))
    scr = screen(['A camp', 'A fire.'], [1, 1], [row(sleep, 'Sleep', 1), row(rent, 'Rent: 1', 1)])
    labels = [b['label'] for b in transform(root)([scr])[0]['buttons']]
    assert labels == ['Sleep', 'Rent: 1 dragon bones']


def test_disabled_ration_bed_keeps_its_benefit_separate_from_free_sleep():
    for label in ("Rent: 2 rations", "Rent: 1 ration"):
        sleep, rent, warning = Button("Sleep"), Button(label), Button("Hungry!")
        root = Box(Box(Box(sleep), Box(Image("plus2hp"), rent)), warning)
        scr = screen(["A camp", "A fire and a tent."], [1, 1],
                     [row(sleep, "Sleep", 1), row(rent, label, 1, ["NullAction"]),
                      row(warning, "Hungry!", 0, ["NullAction"])])
        out = transform(root)([scr])[0]
        assert out["texts"][0] == "A camp: A fire and a tent. Effects of [{}]: +2 hp.".format(label)
        assert "Hungry!" in out["texts"] and label not in out["texts"]
        free, paid = out["buttons"]
        assert free["_category"] == "rest_free"
        assert paid["label"] == label and paid["is_disabled"] is True
        assert paid["_category"] == "rest_paid"
