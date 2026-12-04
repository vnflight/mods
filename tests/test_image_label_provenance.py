"""Filename fallbacks may be relabelled; authored text that looks alike may not."""
import ast
from pathlib import Path
import re
import textwrap
from types import SimpleNamespace as NS

import pytest

from test_roadwarden_shim_api import module


def transforms(game, names, **namespace):
    if game == 'roadwarden':
        tree = module()
    else:
        path = Path(__file__).resolve().parents[1] / game / (game + '.rpy')
        tree = ast.parse(textwrap.dedent(path.read_text(encoding='utf-8').split('init -989 python:', 1)[1]))
        assert len(tree.body) == 1 and isinstance(tree.body[0], ast.If)
        tree = ast.Module(body=tree.body[0].body, type_ignores=[])
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), game, 'exec'), namespace)
    return namespace


@pytest.mark.parametrize('source', ['image', 'text', 'alt', 'action_value', 'action_hint', 'adapter', None])
@pytest.mark.parametrize('screen,fn,actions,details,expected', [
    ('map_onlyview', '_vnf_roadwarden_label_map_buttons', ['Hide'], ['Hide'], '[close map]'),
    ('mundanejob', '_vnf_roadwarden_mundanejob_transform', ['Hide'], ['Hide'], 'Close'),
    ('selling', '_vnf_roadwarden_sell_transform', ['Jump'], ['Jump label=foggylakesellingelkfur'], '[Sell: Elk Fur]'),
])
def test_roadwarden_generated_image_labels_are_semantic_but_authored_labels_survive(source, screen, fn, actions, details, expected):
    ns = transforms('roadwarden', [fn], renpy=NS(store=NS()),
                    _SELL_SCR_RE=re.compile(r'selling(\w+)$'),
                    _VNF_RW_ITEM_NAMES={'elkfur': 'Elk Fur'}, _VNF_ROADWARDEN_MAP_NAMES={})
    label = '[Image: gui/close.png]'
    row = dict(label=label, _label_source=source, actions=actions, action_strs=details)
    result = ns[fn]([dict(_tag=screen, buttons=[row], texts=[])])
    assert result[0]['buttons'][0]['label'] == (expected if source == 'image' else label)
    assert row['_label_source'] == ('adapter' if source == 'image' else source)
    assert ns[fn](result)[0]['buttons'][0]['label'] == row['label']


@pytest.mark.parametrize('source', ['image', 'text', 'alt', 'action_value', 'action_hint', 'adapter', None])
def test_lltq_function_menu_keeps_authored_labels(source):
    ns = transforms('long_live_the_queen', ['_vnf_lltq_jump_label', '_vnf_lltq_sidebar_label',
                    '_vnf_lltq_label_sidebar'], _VNF_LLTQ_SIDEBAR_LABELS={}, _VNF_LLTQ_PAGE_SCREENS={})
    label = '[Image: gui/menu.png]'
    row = dict(label=label, _label_source=source, actions=['Function'], action_strs=['function'])
    result = ns['_vnf_lltq_label_sidebar']([dict(_tag='sidebar', buttons=[row])])
    assert result[0]['buttons'][0]['label'] == ('Menu' if source == 'image' else label)
    assert row['_label_source'] == ('adapter' if source == 'image' else source)
