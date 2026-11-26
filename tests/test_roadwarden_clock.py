"""Read-only clock observations agree on both sides of native dusk."""
import ast
import re
from functools import lru_cache
from types import SimpleNamespace

import pytest
from hypothesis import given, strategies as st
from test_roadwarden_shim_api import module, SOURCE


@lru_cache(maxsize=1)
def clock_code():
    names = {'_vnf_rw_fmt_quarters', '_vnf_rw_daylight_delta',
             '_vnf_rw_daylight_left', '_vnf_rw_time_display'}
    nodes = [node for node in module().body
             if isinstance(node, ast.FunctionDef) and node.name in names]
    return compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec')


def clock(store):
    # Code is immutable; each generated example still gets fresh game state.
    ns = {'renpy': SimpleNamespace(store=store)}
    exec(clock_code(), ns)
    return ns


@given(daylength=st.integers(1, 200), elapsed=st.integers(0, 1000),
       step=st.integers(1, 200))
def test_clock_direction_duration_and_travel_budget(daylength, elapsed, step):
    store = SimpleNamespace(world_daylength=daylength, quarters=elapsed)
    ns = clock(store)
    before = vars(store).copy()
    text = ns['_vnf_rw_time_display']()
    available = ns['_vnf_rw_daylight_left']()
    assert ('before dusk' in text) == (elapsed < daylength)
    assert ('after dusk' in text) == (elapsed > daylength)
    assert (text == 'dusk') == (elapsed == daylength)
    assert available == max(0, daylength - elapsed)
    units = dict((unit, int(value)) for value, unit in re.findall(r'(\d+)(h|m)', text))
    assert units.get('h', 0) * 60 + units.get('m', 0) == abs(daylength - elapsed) * 15
    assert units.get('m', 0) in (0, 15, 30, 45)
    assert '-' not in text
    assert vars(store) == before
    store.quarters += step
    assert ns['_vnf_rw_daylight_left']() <= available
    if elapsed >= daylength:
        assert 'before dusk' not in ns['_vnf_rw_time_display']()


@pytest.mark.parametrize('elapsed,expected', [
    (83, '15m before dusk'), (84, 'dusk'), (85, '15m after dusk'),
    (88, '1h after dusk'), (89, '1h 15m after dusk'),
])
def test_native_quarter_boundaries(elapsed, expected):
    ns = clock(SimpleNamespace(world_daylength=84, quarters=elapsed))
    assert ns['_vnf_rw_time_display']() == expected


@pytest.mark.parametrize('values', [{}, {'world_daylength': 84},
    {'world_daylength': 0, 'quarters': 1},
    {'world_daylength': 84, 'quarters': None},
    {'world_daylength': 'bad', 'quarters': 1}])
def test_unknown_clock_is_not_invented(values):
    store = SimpleNamespace(**values)
    ns = clock(store)
    assert ns['_vnf_rw_time_display']() is None
    assert ns['_vnf_rw_daylight_left']() is None
    assert vars(store) == values


def test_footer_and_map_read_the_shared_clock_helpers():
    tree = module()
    getter = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == '_vnf_get_inventory_stats')
    assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == '_vnf_rw_time_display' for n in ast.walk(getter))
    map_functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
        and any(isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                and c.func.id == '_vnf_rw_daylight_left' for c in ast.walk(n))]
    assert map_functions
