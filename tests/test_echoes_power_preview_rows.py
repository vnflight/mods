"""Power routing preview rows keep each label with its value."""
from pathlib import Path
import textwrap

SOURCE = (Path(__file__).resolve().parents[1] / "echoes_of_tomorrow" / "echoes_of_tomorrow.rpy").read_text(encoding="utf-8")


def _transform():
    start = SOURCE.index("        def _vnf_eot_power_preview_rows(per_screen):")
    end = SOURCE.index("        _vnf_add_screen_transform(_vnf_eot_power_preview_rows", start)
    namespace = {}
    exec(textwrap.dedent(SOURCE[start:end]), namespace)
    return namespace["_vnf_eot_power_preview_rows"]


def _preview(thermal):
    texts = ["POWER ROUTING", "LIVE BUS PREVIEW", "CURRENT ROUTE", "MAIN BUS", "BALANCED",
             "ROUTING EFFECT // OTHER LOADS EXCLUDED",
             "ARRAY SIGNAL", "90%", "steady", "ARIA CORE", "29%", "-36/h cold"] + thermal
    screen = {"_tag": "power_allocation_screen", "texts": texts}
    return _transform()([screen])[0]["texts"]


def test_the_thermal_row_names_the_task_its_grade_is_for():
    texts = _preview(["THERMAL MARGIN", "15 MIN TASK", "cold-taxed", "AUX RESERVE  EMPTY"])
    assert "THERMAL MARGIN for a 15 min task: cold-taxed" in texts
    assert "AUX RESERVE  EMPTY" in texts
    assert "ARIA CORE 29% -36/h cold" in texts
    assert "15 MIN TASK" not in texts and "cold-taxed" not in texts


def test_a_thermal_row_without_its_grade_is_left_alone():
    texts = _preview(["THERMAL MARGIN", "15 MIN TASK", "AUX RESERVE  44 MIN"])
    assert texts[-3:] == ["THERMAL MARGIN", "15 MIN TASK", "AUX RESERVE  44 MIN"]
