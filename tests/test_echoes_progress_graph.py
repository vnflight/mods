"""The progress graph names only what has happened in the story."""
import ast
import re
from pathlib import Path
from types import SimpleNamespace as NS

SOURCE = Path(__file__).parents[1] / 'echoes_of_tomorrow' / 'echoes_progress.rpy'


def graph(**store):
    body = re.split(r'^init [^\n]+python:\n', SOURCE.read_text(encoding='utf-8'), flags=re.M)[1]
    tree = ast.parse('\n'.join(line[4:] if line.startswith('    ') else line for line in body.splitlines()))
    nodes = {}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Subscript)
                and getattr(node.targets[0].value, 'id', '') == '_g'):
            value = eval(compile(ast.Expression(node.value), str(SOURCE), 'eval'), {'renpy': NS(store=NS(**store))})
            nodes[ast.literal_eval(node.targets[0].slice)] = value
    return nodes


def reached(**store):
    return {name for name, node in graph(**store).items() if 'check' in node and node['check']()}


def test_the_last_hour_of_the_hub_is_not_act_three():
    assert 'storm_climax' in reached(time_remaining=60, storm_intensity=3, hub_visits=5)
    assert 'act3_start' not in reached(time_remaining=60, storm_intensity=3, hub_visits=5)
    assert 'act3_start' in reached(time_remaining=0, storm_intensity=3, hub_visits=5)


def test_the_confrontation_is_reached_by_its_scene_alone():
    nodes = graph(marcus_knows_access=True, storm_intensity=2)
    assert 'check' not in nodes['act2_marcus_confrontation']
    assert 'marcus_knows_access' in reached(marcus_knows_access=True, storm_intensity=2)


def test_showing_marcus_the_signal_is_read_from_what_he_knows():
    assert 'act1_show_marcus' not in reached(marcus_relationship=1)
    assert 'act1_show_marcus' in reached(marcus_knows_first_signal=True, investigated_privately=True)
