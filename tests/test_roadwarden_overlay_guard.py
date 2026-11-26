"""Roadwarden's overlay guard pauses auto-skip on live overlays only.

The selling screen is a passive overlay (its trader menu must be
presented), so back no longer clears an empty 'selling' shell that Ren'Py can
leave after a shop closes; that shell must not hold auto-skip.
"""
import ast

from test_roadwarden_shim_api import module


def guard():
    node = next(n for n in module().body
                if isinstance(n, ast.FunctionDef) and n.name == "_vnf_roadwarden_overlay_guard")
    paused = []
    ns = {"_VNF_RW_OVERLAY_SCREENS": {"shopscreen", "selling", "restscreen"},
          "_vnf_pause_autoskip": paused.append}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "roadwarden", "exec"), ns)
    return ns["_vnf_roadwarden_overlay_guard"], paused


def test_a_live_sell_list_pauses_auto_skip():
    run, paused = guard()
    run([{"_tag": "selling", "buttons": [{"label": "A Raw Fish"}], "texts": []}])
    assert paused == ["overlay_screen"]


def test_an_empty_selling_shell_does_not():
    run, paused = guard()
    run([{"_tag": "selling", "buttons": [], "texts": []}, {"_tag": "nvl", "buttons": []}])
    assert paused == []


def test_other_overlays_pause_even_when_empty():
    run, paused = guard()
    run([{"_tag": "restscreen", "buttons": [], "texts": []}])
    assert paused == ["overlay_screen"]
