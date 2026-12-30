"""Marcus's schedule is available on the map, not as continuous telemetry."""
from pathlib import Path
from types import SimpleNamespace
import textwrap


def test_marcus_location_follows_map_visibility_without_stale_state():
    source = (Path(__file__).resolve().parents[1] / "echoes_of_tomorrow" / "echoes_of_tomorrow.rpy").read_text(encoding="utf-8")
    start = source.index("\n        _VNF_EOT_LOCATION_LABELS =") + 1
    end = source.index("\n        def _vnf_apply_inventory_changes", start) + 1
    screens = set()
    calls = []
    store = SimpleNamespace(long_night_active=True, current_location="lab",
                            evidence_log=["An observed clue"])
    def location():
        calls.append(True)
        return "lab"
    store.eot_marcus_location = location
    renpy = SimpleNamespace(store=store, get_screen=lambda name: object() if name in screens else None)
    namespace = {"renpy": renpy, "basestring": str}
    exec(textwrap.dedent(source[start:end]), namespace)
    read = namespace["_vnf_get_inventory_stats"]
    for visible, expected in [
        (set(), False),
        ({"echo_terminal_live"}, False),
        ({"echo_terminal_choice"}, False),
        ({"observatory_map"}, True),
        ({"observatory_map", "echo_terminal_live"}, False),
        ({"observatory_map", "echo_terminal_choice"}, False),
        (set(), False),
    ]:
        screens.clear()
        screens.update(visible)
        before = len(calls)
        inventory, stats = read()
        assert ("marcus_location" in stats) == expected
        assert len(calls) - before == int(expected)
        assert stats["location"] == "Lab"
        assert inventory[0]["name"] == "An observed clue"
        # The header names his tile only while the map shows it; otherwise
        # it leaves him out, never a stale position or a "?".
        assert ("Marcus: LAB" in stats["_summary"]) == expected
        assert expected or "Marcus:" not in stats["_summary"]
        if expected:
            assert stats["marcus_location"] == "Lab (map: LAB)"
    screens.add("observatory_map")
    store.long_night_active = False
    assert "marcus_location" not in read()[1]
    store.long_night_active = True
    def unavailable(name):
        raise RuntimeError("screen lookup unavailable")
    renpy.get_screen = unavailable
    inventory, stats = read()
    assert "marcus_location" not in stats
    assert inventory and stats["location"] == "Lab"
    store.current_location = "corridor"
    inventory, stats = read()
    assert stats["location"] == "Central Corridor"
    assert "Central Corridor" in stats["_summary"]


def test_main_menu_suppresses_echoes_inventory_and_stats():
    source = (Path(__file__).resolve().parents[1] / "echoes_of_tomorrow" / "echoes_of_tomorrow.rpy").read_text(encoding="utf-8")
    start = source.index("\n        _VNF_EOT_LOCATION_LABELS =") + 1
    end = source.index("\n        def _vnf_apply_inventory_changes", start) + 1
    store = SimpleNamespace(main_menu=False, long_night_active=True, current_location="lab",
                            evidence_log=["An observed clue"], signal_strength=60)
    renpy = SimpleNamespace(store=store, get_screen=lambda name: None)
    namespace = {"renpy": renpy, "basestring": str}
    exec(textwrap.dedent(source[start:end]), namespace)
    read = namespace["_vnf_get_inventory_stats"]
    before = read()
    assert before[0] and before[1]["signal_strength"] == 60
    store.main_menu = True
    assert read() == ([], {})
    store.main_menu = False
    assert read() == before

    class TitleStore:
        main_menu = True
        def __getattr__(self, name):
            raise AssertionError("No character observation on title: " + name)

    renpy.store = TitleStore()
    assert read() == ([], {})
