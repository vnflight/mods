"""Paired actual adapter getter -> GameState -> public info JSON and the state status line."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_roadwarden_hour_projection import BASE, getter

from paired_core import core_root

CORE = core_root()
sys.path.insert(0, str(Path(CORE) / 'src'))
from vnflight.bridge import GameState
from vnflight.format import build_state_data, format_state_text, run_info
from vnflight.info import build_info_tree, render_info


def public_stats(raw):
    """The STATS rows info(format="json") returns, by label."""
    node = render_info(build_info_tree(run_info(raw)), 'STATS', 'json')
    return {row['label']: row['value'] for row in node['rows']}


@pytest.mark.parametrize('daylength,quarters,raw,expected', [
    (84, 83, 0, '15m before dusk'), (84, 84, 0, 'dusk'),
    (84, 85, 0, '15m after dusk'), (84, 88, 0, '1h after dusk'),
    (0, 1, 0, 'Hour 0'), ('invalid', 1, False, 'Hour False'),
    (84, None, 'late', 'Hour late'), (84, {}, 3.5, 'Hour 3.5')])
def test_actual_public_state_contains_current_clock_or_exact_raw_fallback(daylength, quarters, raw, expected):
    store = SimpleNamespace(**dict(BASE, world_daylength=daylength, quarters=quarters, hour=raw))
    read = getter(store)
    inventory, stats = read()
    game = GameState()
    game.push_event(dict(type='narration', text='Owned clock projection'))
    game.push_event(dict(type='game_state', stats=stats, inventory=inventory, interactions=[]))
    data = build_state_data(game.get_state())
    public = dict(stats=public_stats(game.get_state()))
    brief = format_state_text(data)
    available = not expected.startswith('Hour ')
    assert ('hour' in public['stats']) is (not available)
    if not available:
        assert public['stats']['hour'] == raw and type(public['stats']['hour']) is type(raw)
    assert expected in brief['brief']
    assert brief['brief'] == stats['_summary']
    assert public['stats']['coins'] == 17 and public['stats']['pc_hp'] == 3
    assert game.get_state()['game_state']['inventory'] == inventory


def test_public_valid_missing_valid_transition_drops_obsolete_fallback_key():
    store = SimpleNamespace(**dict(BASE, hour=0, world_daylength=84, quarters=83))
    read = getter(store)
    game = GameState()
    game.push_event(dict(type='narration', text='Owned clock transition'))
    rows = []
    for quarters in (83, None, 85):
        store.quarters = quarters
        inventory, stats = read()
        game.push_event(dict(type='game_state', stats=stats, inventory=inventory, interactions=[]))
        rows.append(dict(stats=public_stats(game.get_state())))
    assert ['hour' in row['stats'] for row in rows] == [False, True, False]
    assert rows[1]['stats']['hour'] == 0
