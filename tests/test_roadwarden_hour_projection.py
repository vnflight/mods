"""Actual getter contract: current display wins, raw fallback remains exact."""
import ast
import copy
from functools import lru_cache
from types import SimpleNamespace

import pytest
from hypothesis import given, settings, strategies as st
from test_roadwarden_shim_api import module, SOURCE

BASE = dict(day=3, pc_class='warrior', pc_hp=3, pc_food=2, coins=17, item_rope=1)


@lru_cache(maxsize=1)
def getter_code():
    names = {'_vnf_get_inventory_stats', '_vnf_rw_time_display',
             '_vnf_rw_daylight_delta', '_vnf_rw_fmt_quarters',
             '_vnf_roadwarden_inventory_snapshot', '_vnf_roadwarden_inventory_catalog'}
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(nodes) == len(names)
    return compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec')


def getter(store):
    ns = dict(renpy=SimpleNamespace(store=store), basestring=str,
              _VNF_NATIVE_DICT_TYPE=dict, _VNF_NATIVE_LIST_TYPE=list)
    exec(getter_code(), ns)
    return ns['_vnf_get_inventory_stats']


def observe(values):
    store = SimpleNamespace(**dict(BASE, **values))
    before = copy.deepcopy(vars(store))
    inventory, stats = getter(store)()
    assert vars(store) == before
    assert inventory == [dict(name='Rope', type='quest_item', quantity=1)]
    assert {k: stats[k] for k in ('day', 'pc_class', 'pc_hp', 'pc_food', 'coins', 'inventory_count')} == dict(
        day=3, pc_class='warrior', pc_hp=3, pc_food=2, coins=17, inventory_count=1)
    return inventory, stats


@pytest.mark.parametrize('quarters,display', [(79, '1h 15m before dusk'),
    (80, '1h before dusk'), (83, '15m before dusk'), (84, 'dusk'),
    (85, '15m after dusk'), (88, '1h after dusk'), (89, '1h 15m after dusk')])
def test_supported_quarter_boundaries_omit_stale_raw_hour(quarters, display):
    _, stats = observe(dict(hour=0, world_daylength=84, quarters=quarters))
    assert 'hour' not in stats
    assert stats['_time_display'] == display
    assert stats['_summary'] == 'Day 3 | %s | Warrior, HP 3/4 | Food: satisfied | Coins: 17' % display


@pytest.mark.parametrize('clock', [{}, {'world_daylength': 84}, {'quarters': 1},
    {'world_daylength': 0, 'quarters': 1}, {'world_daylength': -1, 'quarters': 1},
    {'world_daylength': 'bad', 'quarters': 1}, {'world_daylength': 84, 'quarters': 'bad'},
    {'world_daylength': 84, 'quarters': None}, {'world_daylength': 84, 'quarters': []}])
@pytest.mark.parametrize('hour', [0, False, 3.5, 'late', [], {'raw': 3}, None])
def test_unavailable_clock_preserves_exact_fallback(clock, hour):
    _, stats = observe(dict(clock, hour=hour))
    assert '_time_display' not in stats
    if hour is None:
        assert 'hour' not in stats and 'Hour ' not in stats['_summary']
    else:
        assert stats['hour'] == hour and type(stats['hour']) is type(hour)
        assert 'Hour %s' % hour in stats['_summary']


def test_missing_hour_and_clock_does_not_invent_time():
    _, stats = observe({})
    assert not {'hour', '_time_display'} & stats.keys()
    assert 'Hour ' not in stats['_summary']


@settings(max_examples=60, deadline=None)
@given(daylength=st.integers(-2, 200), quarters=st.integers(-10, 400),
       raw=st.one_of(st.none(), st.integers(-20, 40), st.text(max_size=8)))
def test_generated_getter_projection_depends_on_clock_availability(daylength, quarters, raw):
    _, stats = observe(dict(world_daylength=daylength, quarters=quarters, hour=raw))
    assert ('hour' in stats) == (daylength <= 0 and raw is not None)
    if daylength > 0:
        minutes = abs(daylength - quarters) * 15
        duration = ('%dh ' % (minutes // 60) if minutes >= 60 else '')
        duration += ('%dm' % (minutes % 60) if minutes % 60 or not minutes else '')
        expected = 'dusk' if daylength == quarters else '%s %s dusk' % (
            duration.strip(), 'before' if quarters < daylength else 'after')
        assert stats['_time_display'] == expected
    else:
        assert '_time_display' not in stats


def test_live_getter_valid_missing_valid_transition_changes_only_time_membership():
    store = SimpleNamespace(**dict(BASE, hour=0, world_daylength=84, quarters=83))
    read = getter(store)
    before = read()
    del store.quarters
    unavailable = read()
    store.quarters = 85
    after = read()
    assert 'hour' not in before[1] and unavailable[1]['hour'] == 0 and 'hour' not in after[1]
    assert [row[1].get('_time_display') for row in (before, unavailable, after)] == [
        '15m before dusk', None, '15m after dusk']
    normalized = [{key: value for key, value in stats.items()
                   if key not in ('hour', '_time_display', '_summary')} for _, stats in (before, unavailable, after)]
    assert normalized[0] == normalized[1] == normalized[2]
    assert before[0] == unavailable[0] == after[0]
