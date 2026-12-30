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


def test_overlay_guard_runs_after_screen_tag_renaming_transforms():
    priorities = {}
    for node in module().body:
        if (isinstance(node, ast.Expr)
                and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "_vnf_add_screen_transform"
                and node.value.args
                and isinstance(node.value.args[0], ast.Name)):
            name = node.value.args[0].id
            prio = next(
                (ast.literal_eval(kw.value) for kw in node.value.keywords if kw.arg == "priority"),
                50,
            )
            priorities[name] = prio

    guard_prio = priorities["_vnf_roadwarden_overlay_guard"]
    for renamer in (
        "_vnf_roadwarden_character_transform",
        "_vnf_roadwarden_inventory_transform",
        "_vnf_roadwarden_journal_transform",
        "_vnf_roadwarden_archive_transform",
    ):
        assert guard_prio > priorities[renamer], (
            "_vnf_roadwarden_overlay_guard (priority={}) must run after {} (priority={})".format(
                guard_prio, renamer, priorities[renamer]
            )
        )

    # Load the real _VNF_RW_OVERLAY_SCREENS and _vnf_roadwarden_overlay_guard.
    overlay_set = next(
        ast.literal_eval(node.value)
        for node in module().body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "_VNF_RW_OVERLAY_SCREENS" for t in node.targets)
    )
    guard_node = next(
        n for n in module().body
        if isinstance(n, ast.FunctionDef) and n.name == "_vnf_roadwarden_overlay_guard"
    )
    paused = []
    ns = {"_VNF_RW_OVERLAY_SCREENS": overlay_set, "_vnf_pause_autoskip": paused.append}
    exec(compile(ast.Module(body=[guard_node], type_ignores=[]), "roadwarden", "exec"), ns)
    run = ns["_vnf_roadwarden_overlay_guard"]

    # Simulate ordered pipeline: a menu screen renamed to charactersheet/inventory/history pauses auto-skip.
    for target_tag, renamer in (
        ("charactersheet", "_vnf_roadwarden_character_transform"),
        ("inventory", "_vnf_roadwarden_inventory_transform"),
        ("history", "_vnf_roadwarden_archive_transform"),
    ):
        paused.clear()
        def fake_rename(per_screen, _target=target_tag):
            for scr in per_screen:
                if scr.get("_tag") == "menu":
                    scr["_tag"] = _target
            return per_screen

        pipeline = sorted(
            [(priorities[renamer], fake_rename),
             (guard_prio, run)],
            key=lambda item: item[0],
        )
        screens = [{"_tag": "menu", "buttons": [], "texts": [target_tag]}]
        for _, fn in pipeline:
            screens = fn(screens)
        assert screens[0]["_tag"] == target_tag
        assert paused == ["overlay_screen"]
