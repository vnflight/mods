"""Slay the Princess offers a forced single option instead of taking it."""
from pathlib import Path
from types import SimpleNamespace
import textwrap

SOURCE = (Path(__file__).resolve().parents[1] / "slay_the_princess" / "slay_the_princess.rpy").read_text(encoding="utf-8")


def _run(api_ok):
    body = SOURCE.split("init -989 python:\n", 1)[1]
    player = SimpleNamespace(auto_skip_single_choice=True)
    namespace = {"vnf_player": player, "_vnf_require_shim_api": lambda *args: api_ok}
    exec(textwrap.dedent(body), namespace)
    return player


def test_the_adapter_turns_single_choice_auto_skip_off():
    assert _run(True).auto_skip_single_choice is False


def test_an_incompatible_shim_leaves_the_default():
    assert _run(False).auto_skip_single_choice is True


def test_the_adapter_reads_no_game_state():
    code = [line for line in SOURCE.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    assert not any("renpy.store" in line or "store." in line for line in code)
