"""Python 2.7 (Ren'Py 7.5.2 unicode_literals) and Python 3 string compatibility tests for official adapters.

Run under both Python 3 (`pytest tests/test_py27_string_compat.py`) and
Ren'Py 7.5.2's Python 2.7 (`python2 tests/test_py27_string_compat.py`).
Uses explicit checks instead of bare `assert` because Ren'Py 7.5.2's bundled
Python 2.7 interpreter defaults to `optimize=2` (`__debug__ == False`).
"""
from __future__ import unicode_literals

import __future__
import ast
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_UNICODE_FLAGS = __future__.unicode_literals.compiler_flag
try:
    _BASESTRING = basestring
except NameError:
    _BASESTRING = str


class _NS(object):
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _check(cond, msg="check failed"):
    if not cond:
        raise AssertionError(msg)


def _check_eq(actual, expected, label=""):
    if actual != expected:
        prefix = (label + ": ") if label else ""
        raise AssertionError("%s%r != %r" % (prefix, actual, expected))


def _extract_rpy_python(rel_path):
    path = os.path.join(ROOT, *rel_path.split("/"))
    lines = io.open(path, "r", encoding="utf-8").readlines()
    blocks = []
    i = 0
    while i < len(lines):
        if re.match(r"^init\s+(-?\d+\s+)?python\s*:\s*$", lines[i]):
            i += 1
            body = []
            while i < len(lines):
                ln = lines[i]
                if ln.strip() == "" or ln.startswith("    "):
                    body.append(ln[4:] if ln.startswith("    ") else "\n")
                    i += 1
                else:
                    break
            blocks.append("".join(body))
        else:
            i += 1
    return "\n".join(blocks)


def _load_rpy_funcs(rel_path, names, ns):
    source = _extract_rpy_python(rel_path)
    tree = compile(source, "<" + rel_path + ">", "exec", _UNICODE_FLAGS | ast.PyCF_ONLY_AST)
    selected = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    found = set(node.name for node in selected)
    missing = set(names) - found
    _check(not missing, "Missing functions in %s: %r" % (rel_path, sorted(missing)))
    mod = ast.Module(body=selected)
    if sys.version_info[0] >= 3:
        mod = ast.Module(body=selected, type_ignores=[])
    ns.setdefault("basestring", _BASESTRING)
    exec(compile(mod, "<" + rel_path + ">", "exec", _UNICODE_FLAGS), ns)
    return ns


def test_m1_roadwarden_condition_values_under_unicode_literals():
    if sys.version_info[0] == 2:
        # Confirm Ren'Py 7.5.2's unicode_literals environment is truly active.
        _check(isinstance("friendly", unicode) and not isinstance("friendly", str),
               "unicode_literals not active on Python 2")
    ns = _load_rpy_funcs(
        "roadwarden/roadwarden.rpy",
        {"_vnf_roadwarden_condition_values"},
        {"ast": ast},
    )
    fn = ns["_vnf_roadwarden_condition_values"]
    _check_eq(fn("at == 'friendly' and pc_class == 'scholar'"), {"friendly"}, "and")
    _check_eq(fn("at == 'knowledge' or at == 'playful'"), {"knowledge", "playful"}, "or")
    _check_eq(fn("at == 'friendly' or other", required=True), set(), "required or")
    _check_eq(fn("at == 'friendly' and other", required=True), {"friendly"}, "required and")


def test_m1_roadwarden_inv_scan_views_accepts_bytes_and_unicode_item_key():
    class _SetField(object):
        def __init__(self, obj, field, value):
            self.object = obj
            self.field = field
            self.value = value

    store = _NS(SetField=_SetField)
    item_key = b"rations" if sys.version_info[0] == 2 else "rations"
    btn_bytes = {
        "_action_obj": [
            _SetField(store, "inventoryscreenmode", "details"),
            _SetField(store, "item_detailedmenu", item_key),
        ]
    }
    btn_uni = {
        "_action_obj": [
            _SetField(store, "inventoryscreenmode", "details"),
            _SetField(store, "item_detailedmenu", "herbs"),
        ]
    }
    btn_list = {
        "_action_obj": _SetField(store, "inventoryscreenmode", "list"),
    }
    root = _NS(tag="menu")

    def _walk(r, data):
        data["buttons"].extend([btn_bytes, btn_uni, btn_list])

    ns = _load_rpy_funcs(
        "roadwarden/roadwarden.rpy",
        {"_vnf_inv_scan_views"},
        {
            "_VNF_NATIVE_LIST_TYPE": list,
            "_VNF_NATIVE_DICT_TYPE": dict,
            "_vnf_get_showing_screens": lambda strict=False: [("inventory", root)],
            "_vnf_walk_screen": _walk,
            "_vnf_is_sequence": lambda v: isinstance(v, (list, tuple)),
            "renpy": _NS(store=store),
        },
    )
    rows = ns["_vnf_inv_scan_views"]()
    _check_eq(
        [(r[0], r[1]) for r in rows],
        [("item", item_key), ("item", "herbs"), ("list", None)],
        "inv_scan_views",
    )


def test_m2_roadwarden_drop_stale_hints_drops_unicode_condition():
    store = _NS(at=0, has_lantern=False, knows_lore=False)
    renpy = _NS(
        store=store,
        python=_NS(py_eval=lambda expr: eval(expr, {}, store.__dict__)),
    )
    ns = _load_rpy_funcs(
        "roadwarden/roadwarden.rpy",
        {"_vnf_roadwarden_drop_stale_hints", "_vnf_roadwarden_condition_values"},
        {
            "ast": ast,
            "renpy": renpy,
            "_vnf_is_mapping": lambda v: isinstance(v, dict),
        },
    )
    ctx = {
        "raw_ast_items": [
            {"ast_index": 0, "label": "Stale if hint (disabled)", "condition": "has_lantern", "item_kwargs": {}},
            {"ast_index": 1, "label": "Stale kwarg hint (disabled)", "condition": "True",
             "item_kwargs": {"condition": "at == 'knowledge' and knows_lore"}},
            {"ast_index": 2, "label": "Live toggle hint (disabled)", "condition": "True",
             "item_kwargs": {"condition": "at == 'knowledge'"}},
            {"ast_index": 3, "label": "Keep me", "condition": "True", "item_kwargs": {}},
        ],
        "choices": [
            {"index": None, "label": "Stale if hint (disabled)", "_choice_value": 0, "disabled": True, "caption": False, "_rw_hint": True},
            {"index": None, "label": "Stale kwarg hint (disabled)", "_choice_value": 1, "disabled": True, "caption": False, "_rw_hint": True},
            {"index": None, "label": "Live toggle hint (disabled)", "_choice_value": 2, "disabled": True, "caption": False, "_rw_hint": True},
            {"index": 1, "label": "Keep me", "disabled": False, "caption": False},
        ],
    }
    out = ns["_vnf_roadwarden_drop_stale_hints"](ctx)
    _check(out is not None, "drop_stale_hints returned None")
    _check_eq(
        [c["label"] for c in out["choices"]],
        ["Live toggle hint (disabled)", "Keep me"],
        "remaining choices",
    )


def test_m2_roadwarden_inventory_stats_includes_unicode_pc_class():
    store = _NS(
        main_menu=False,
        pc_class="scholar",
        pc_hp=3,
        pc_food=2,
        day=1,
        coins=10,
    )
    ns = _load_rpy_funcs(
        "roadwarden/roadwarden.rpy",
        {"_vnf_get_inventory_stats"},
        {
            "renpy": _NS(store=store),
            "_vnf_roadwarden_inventory_snapshot": lambda: [],
            "_vnf_rw_time_display": lambda: None,
            "_vnf_rw_area_display": lambda a: a,
        },
    )
    _, stats = ns["_vnf_get_inventory_stats"]()
    _check_eq(stats.get("pc_class"), "scholar", "pc_class")
    _check("Scholar, HP 3/4" in stats.get("_summary", ""), "missing Scholar in summary: %r" % (stats.get("_summary"),))


def test_m2_echoes_inventory_stats_includes_unicode_marcus_summary():
    store = _NS(
        long_night_active=True,
        operational_stats_active=True,
        current_location="lab",
        evidence_log=[],
        signal_strength=50,
        aria_integrity=80,
        storm_intensity=1,
        time_remaining=120,
        power_priority="balanced",
        eot_marcus_location=lambda: "lab",
    )
    renpy = _NS(
        store=store,
        get_screen=lambda name: object() if name == "observatory_map" else None,
    )
    ns = _load_rpy_funcs(
        "echoes_of_tomorrow/echoes_of_tomorrow.rpy",
        {"_vnf_get_inventory_stats"},
        {
            "renpy": renpy,
            "_VNF_EOT_LOCATION_LABELS": {"lab": "Lab"},
            "_VNF_EOT_MARCUS_LOC_LABELS": {"lab": "Lab (map: LAB)"},
        },
    )
    _, stats = ns["_vnf_get_inventory_stats"]()
    _check_eq(stats.get("marcus_location"), "Lab (map: LAB)", "marcus_location")
    _check("Marcus: LAB" in stats.get("_summary", ""), "missing Marcus: LAB in summary: %r" % (stats.get("_summary"),))


if __name__ == "__main__":
    tests = [
        (name, obj)
        for name, obj in sorted(globals().items())
        if name.startswith("test_") and callable(obj)
    ]
    for name, fn in tests:
        fn()
        sys.stdout.write("PASS %s\n" % name)
    sys.stdout.write("OK (%d tests on Python %d.%d.%d, optimize=%d)\n" % (
        len(tests), sys.version_info[0], sys.version_info[1], sys.version_info[2],
        sys.flags.optimize,
    ))
