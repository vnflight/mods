"""Roadwarden: "Travel" never names the read-only Map button.

The HUD slot reads Travel when the map can be travelled from, and Map while
a conversation is open, when the map is read-only. Asking to travel from a
conversation is refused with Map listed, rather than opening a map that
cannot travel.
"""
from pathlib import Path
import textwrap

SOURCE = (Path(__file__).resolve().parents[1] / "roadwarden" / "roadwarden.rpy").read_text(encoding="utf-8")


def aliases():
    start = SOURCE.index("        def _vnf_roadwarden_aliases(interactions):")
    end = SOURCE.index("        _vnf_add_alias_provider(_vnf_roadwarden_aliases", start)
    namespace = {}
    exec(textwrap.dedent(SOURCE[start:end]), namespace)
    return namespace["_vnf_roadwarden_aliases"]


def test_travel_answers_to_map_but_map_not_to_travel():
    rows = aliases()([dict(display_label=label) for label in ("Travel", "Map", "Sleep", "Seek Shelter")])
    assert [row.get("aliases") for row in rows] == [["Map"], None, ["Seek Shelter"], ["Sleep"]]
