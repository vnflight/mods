"""The info tool's blocks: Roadwarden groups its stats, LLTQ lists every skill.

- Roadwarden registers STATS/Character and STATS/Time and place over the
  flat stats its getter publishes, with display names for the game's
  variable names; each description is shown beside its stat.
- Long Live the Queen publishes every skill as an info-only stat (no change
  notice) and registers STATS/Skills once the game's table exists.
Values are invented.
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace as NS

from paired_core import core_root
from test_lltq_agent_views import load as load_lltq
from test_roadwarden_hour_projection import getter
from test_roadwarden_shim_api import module

CORE = Path(core_root())
sys.path[:0] = [str(CORE / 'tests'), str(CORE / 'src')]
from test_shim_static import load_shim_functions  # noqa: E402
from vnflight.info import build_info_tree, render_info  # noqa: E402


def shim_registry():
    """The paired shim's own registration function and registry."""
    return load_shim_functions('_vnf_register_info_block', namespace={
        '_vnf_runtime': NS(), '_vnf_log': lambda message: None, '_vnf_dump_log_ring': lambda reason: None,
        '_VNF_CONTROL_EXCEPTIONS': (), '_VNF_BUILTIN_INFO_BLOCKS': ('STATUS', 'STATS', 'INVENTORY'),
        '_vnf_info_blocks': {}})


def roadwarden_registrations(ns):
    """Run the adapter's info block registrations against the shim's."""
    calls = [node for node in ast.walk(module()) if isinstance(node, ast.Expr)
             and isinstance(node.value, ast.Call) and getattr(node.value.func, 'id', None) == '_vnf_register_info_block']
    assert len(calls) == 3
    for call in calls:
        assert eval(compile(ast.Expression(call.value), 'roadwarden.rpy', 'eval'), ns) is True
    return ns['_vnf_info_blocks']


def test_roadwarden_groups_its_stats_into_named_blocks():
    store = NS(day=3, pc_class='scholar', pc_hp=3, pc_food=2, coins=12, item_rope=1, pc_goal='iwanttohelp',
               timescreen=1, world_daylength=84, quarters=80)
    inventory, stats = getter(store)()
    assert 'pc_class_desc' not in stats and 'hp_desc' not in stats and 'food_desc' not in stats
    blocks = roadwarden_registrations(shim_registry())
    tree = build_info_tree({'stats': stats, 'inventory': inventory, 'info_blocks': blocks})
    text = render_info(tree, 'STATS', 'text')['text']
    assert text.startswith('--- STATS ---\nItems held: 1\n--- STATS/Character ---\nClass: scholar\n'
                           'HP: 3 (good - reasonably healthy)\nMax HP: 4\nFood: 2 (satisfied - full and content)\n')
    assert 'Goal: iwanttohelp (to help the local villages and make this region safer)' in text
    assert text.endswith('--- STATS/Time and place ---\nDay: 3\nDaylight: 1h before dusk\nTravel map mode: 1')
    assert 'pc_' not in text.replace('pc_hp', '')


def skills_store(**values):
    skill = lambda name, var: NS(name=name, varname=var)
    group = NS(groups=[NS(name='Expression', stats=[skill('Composure', 'composure'), skill('Elegance', 'elegance')]),
                       NS(name='Lore', stats=[skill('Herbs', 'herbs')])])
    return NS(social_skills=group, weeknum_shown=4, mood='Cheerful', **values)


def test_lltq_lists_every_skill_under_stats_once_the_table_exists():
    shim = shim_registry()
    ns = load_lltq(skills_store(composure=12.0, elegance=0, herbs=3))
    calls = []
    original = shim['_vnf_register_info_block']
    ns['_vnf_register_info_block'] = lambda *args, **kwargs: calls.append(args[0]) or original(*args, **kwargs)
    _, stats = ns['_vnf_get_inventory_stats']()
    assert {key: stats[key] for key in stats if key.startswith('_skill_')} == dict(
        _skill_composure=12.0, _skill_elegance=0, _skill_herbs=3)
    ns['_vnf_get_inventory_stats']()
    assert calls == ['lltq_skills']  # Registered once; the keys did not change.
    tree = build_info_tree({'stats': stats, 'inventory': [], 'info_blocks': shim['_vnf_info_blocks']})
    assert render_info(tree, 'Skills', 'text')['text'] == (
        '--- STATS/Skills ---\nComposure: 12\nElegance: 0\nHerbs: 3')
    # The private keys stay out of STATS itself, and the bare listing folds
    # the skill list to its count.
    listing = render_info(tree, None, 'text')['text']
    assert '_skill_' not in listing
    assert listing.endswith('--- STATS/Skills (closed) ---\n3 entries') and 'Composure: 12' not in listing, listing


def test_lltq_labels_its_stats_at_init():
    labels = load_lltq(skills_store())['_registered']['info']['STATS']['labels']
    assert labels['skills_this_week'] == 'This week' and labels['top_skills'] == 'Top skills'
