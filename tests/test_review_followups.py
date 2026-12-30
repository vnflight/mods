"""Evidence batches, repeated terminal rows, scan failures and the quest chronicle."""
import ast
import copy
import textwrap

import pytest

from test_adapter_refusals_and_labels import NS, ROOT, echoes, function_node, parse_shim_python, refused
from test_inventory_scan_registration import scan_pipeline, scan_receipts


@pytest.mark.parametrize("bad", [
    dict(action="ad", item="B lead"), dict(item="B lead"), "B lead", None,
    dict(action="add", item=["B lead"]), dict(action="add"), dict(action="add", item=dict(name=3)),
    dict(action="remove", item=None)])
def test_a_malformed_evidence_change_keeps_the_whole_log(bad):
    store = NS(evidence_log=["A lead"])
    ns = echoes(["_vnf_apply_inventory_changes"], renpy=NS(store=store),
                _vnf_is_mapping=lambda v: isinstance(v, dict), _vnf_operator_debug_enabled=lambda: True)
    change = ns["_vnf_apply_inventory_changes"]
    refused(change([dict(action="clear"), bad]), "invalid_arguments")
    assert store.evidence_log == ["A lead"]
    assert change([dict(action="clear"), dict(action="add", item=dict(name="C"))])["success"]
    assert store.evidence_log == ["C"]


@pytest.mark.parametrize("widgets", range(5))
@pytest.mark.parametrize("choice", [False, True])
def test_repeated_terminal_rows_survive_any_number_of_drawn_widgets(widgets, choice):
    store = NS(echo_terminal_rows=[dict(who="A", text=text) for text in ("OK", "OK", "Wait")])
    ns = echoes(["_vnf_eot_terminal_choice_scrape", "_vnf_eot_set_terminal_rows", "_vnf_eot_terminal_store_rows",
                 "_vnf_eot_terminal_row_text", "_vnf_eot_terminal_stable_rows",
                 "_vnf_eot_terminal_complete_last_row", "_vnf_eot_text_dedup", "_vnf_eot_keep_rows"],
                renpy=NS(store=store), _vnf_is_mapping=lambda v: isinstance(v, dict), _vnf_substitute=lambda s: s)
    ns.update(_vnf_is_list=lambda v: isinstance(v, list), _vnf_copy_transform_data=copy.deepcopy,
              _VNF_NATIVE_SET_TYPE=set, _vnf_bi_all=all, _vnf_bi_type=type,
              _VNF_CONTROL_EXCEPTIONS=(KeyboardInterrupt,), _vnf_log=pytest.fail)
    names = ["_vnf_apply_screen_transforms", "_vnf_transform_drop_duplicate_texts"]
    exec(compile(ast.Module(body=[function_node(parse_shim_python(), name) for name in names], type_ignores=[]),
                 "vnflight.rpy", "exec"), ns)
    ns["_vnf_screen_transforms"] = [(2, ns["_vnf_eot_terminal_choice_scrape"]), (15, ns["_vnf_eot_text_dedup"]),
                                    (20, ns["_vnf_transform_drop_duplicate_texts"])]
    rows = [dict(_tag="echo_terminal_live", texts=["widget"] * widgets, _text_ids=list(range(widgets)), buttons=[])]
    if choice:
        rows.append(dict(_tag="echo_terminal_choice", texts=["widget"] * widgets, buttons=[]))
    live = ns["_vnf_apply_screen_transforms"](rows)[0]
    assert live["texts"] == ns["_vnf_eot_terminal_store_rows"]()
    assert len(live["texts"]) == len(live["_text_sections"]) == len(live["_text_paths"]) == 3


def test_an_unknown_scan_action_starts_nothing(monkeypatch):
    pipeline = scan_pipeline(monkeypatch)
    before = pipeline.ns["_vnf_inv_scan_active"][0]
    refused(pipeline.ns["_vnf_rw_cmd_inventory_scan"]("inventory_scan", dict(action="stop")), "invalid_arguments")
    assert pipeline.ns["_vnf_inv_scan_active"][0] is before is False


def test_a_failed_description_read_ends_the_scan(monkeypatch):
    """The shim's screen list hides a failed snapshot unless asked not to."""
    pipeline = scan_pipeline(monkeypatch)
    ns = pipeline.ns
    shim = ns["_vnf_get_showing_screens"].__globals__
    snapshot, faults = shim["_vnf_screen_input_snapshot"], []

    def failing(*args, **kw):
        if (not faults and ns["_vnf_inv_scan_phase"][0] == "return_to_list"
                and ns["_vnf_inv_scan_completion"][0]._step is not None):
            faults.append(pipeline.store.item_detailedmenu)
            raise RuntimeError("no screens")
        return snapshot(*args, **kw)
    monkeypatch.setitem(shim, "_vnf_screen_input_snapshot", failing)
    pipeline.dispatch("scan")
    pipeline.finish()
    receipt = scan_receipts(pipeline, "scan")[-1]
    assert faults and receipt["success"] is False
    assert "Failed to read the item's description" in str(receipt)


def chronicle(**state):
    store = NS(main_menu=False, **state)

    def ignore(*args, **kw):
        pass
    ns = dict(renpy=NS(store=store), _vnf_require_shim_api=lambda *args: True, _vnf_set_progress_graph=ignore,
              _vnf_add_progress_checker=ignore, _vnf_register_label_callback=ignore, _vnf_add_event_hook=ignore,
              _vnf_add_screen_transform=ignore, _VNF_NATIVE_DICT_TYPE=dict, _VNF_NATIVE_LIST_TYPE=list,
              _VNF_NATIVE_SET_TYPE=set, _vnf_call_adapter_observer=lambda name, fn: fn())
    source = (ROOT / "roadwarden/roadwarden_progress.rpy").read_text(encoding="utf-8")
    exec(textwrap.dedent(source.split("init -989 python:", 1)[1]), ns)

    def read():
        kept = ns["_vnf_rw_chronicle_checker"]()["_chronicle"]
        return ({row["node"]: row["day"] for row in kept["milestones"]}, [row["id"] for row in kept["achievements"]])
    return ns, store, read


def test_a_completed_quest_keeps_its_start_through_a_rollback():
    ns, store, read = chronicle(day=4, quest_runaway=1)
    rollback = dict(type="game_resumed", reason="rollback")
    assert read()[0]["quest_runaway_started"] == 4
    store.day, store.quest_runaway = 6, 2
    read()
    ns["_vnf_rw_chronicle_on_event"](rollback)
    assert read()[0]["quest_runaway_started"] == 4 and read()[0]["quest_runaway_complete"] == 6
    store.quest_runaway = 1
    ns["_vnf_rw_chronicle_on_event"](rollback)
    assert "quest_runaway_complete" not in read()[0] and read()[0]["quest_runaway_started"] == 4
    store.quest_runaway = 0
    ns["_vnf_rw_chronicle_on_event"](rollback)
    assert "quest_runaway_started" not in read()[0]


def test_the_title_keeps_the_chronicle_until_another_run_begins():
    ns, store, read = chronicle(day=6, quest_runaway=2)
    ns["_vnf_rw_chronicle_achievement"]("owned", "Owned")
    before = read()
    assert before[0] and before[1] == ["owned"]
    store.main_menu = True
    del store.day, store.quest_runaway
    assert read() == before
    store.main_menu, store.day = False, 1
    ns["_vnf_rw_chronicle_on_label"]("start")
    assert "quest_runaway_started" not in read()[0] and read()[1] == []
