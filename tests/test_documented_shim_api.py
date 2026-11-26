"""Official adapters and documentation share the paired core's actual API."""
import ast
import json
from pathlib import Path
import re
import textwrap

import pytest

from paired_core import core_root


CORE = Path(core_root())
ROOT = Path(__file__).resolve().parents[1]


def init_trees(path):
    lines = path.read_text(encoding="utf-8").splitlines(True)
    trees = []
    for index, line in enumerate(lines):
        if not re.match(r"^(?:init .*python|python early):\s*$", line):
            continue
        end = index + 1
        while end < len(lines) and (not lines[end].strip() or lines[end].startswith((" ", "\t"))):
            end += 1
        trees.append(ast.parse(textwrap.dedent("".join(lines[index + 1:end]))))
    return trees


def module_names(trees):
    """Names in the shared Ren'Py store, excluding function/class locals."""
    names = set()
    class Visitor(ast.NodeVisitor):
        def visit_FunctionDef(self, node):
            names.add(node.name)
        def visit_ClassDef(self, node):
            names.add(node.name)
        def visit_Name(self, node):
            if isinstance(node.ctx, ast.Store):
                names.add(node.id)
    for tree in trees:
        Visitor().visit(tree)
    return names


def api_contract():
    return json.loads((CORE / "docs/shim_adapter_api.json").read_text(encoding="utf-8"))


def private_references(trees, shim, contract):
    public = set(contract['calls'] + contract['overrides'] + contract['values'])
    shared = {name for name in shim if name.startswith(('_vnf_', '_VNF_', '_register_', '_VISIBLE_'))
              or name in ('_CONTROL_EXCEPTIONS', '_time_monotonic', 'vnf_player')}
    used = set()
    for tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                used.add(node.id)
            elif isinstance(node, ast.Attribute):
                used.add(node.attr)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                # Includes globals().get/getattr and aliases, not just calls.
                used.add(node.value)
    replaced = module_names(trees) & shared
    return ((used & shared) - public) | (replaced - set(contract['overrides']))


def test_official_references_use_only_the_declared_adapter_api():
    shim = module_names(init_trees(CORE / "vnflight.rpy"))
    for path in sorted(ROOT.glob("*/*.rpy")):
        assert not private_references(init_trees(path), shim, api_contract()), path


@pytest.mark.parametrize('source', [
    '_vnf_client.push_event({})',
    'client = globals().get("_vnf_client")',
    'client = getattr(renpy.store, "_vnf_client")',
    'client = renpy.store._vnf_client',
    '_vnf_autoskip.pause_reasons.append("hold")',
    '_VISIBLE_SCRAPE_SKIP.discard("hud")',
    '_register_periodic(callback, .1)',
    '_time_monotonic()',
    '_vnf_progress_graph["ending"] = {}',
    'def _vnf_text(value): return "replacement"',
])
def test_contract_guard_catches_each_old_bypass(source):
    shim = module_names(init_trees(CORE / "vnflight.rpy")) | {'_VISIBLE_SCRAPE_SKIP'}
    assert private_references([ast.parse(source)], shim, api_contract())


def test_contract_names_exist_and_are_documented():
    trees = init_trees(CORE / 'vnflight.rpy')
    shim = module_names(trees)
    contract = api_contract()
    public = contract['calls'] + contract['overrides'] + contract['values']
    assert len(set(public)) == len(public)
    assert set(public) <= shim
    source = (CORE / 'vnflight.rpy').read_text(encoding='utf-8')
    assert int(re.search(r'^    _vnf_shim_api = (\d+)$', source, re.M)[1]) == contract['revision']
    docs = (CORE / 'docs/DEVELOPER.md').read_text(encoding='utf-8')
    assert not {name for name in public if name not in docs}


def test_documented_keyword_names_exist_in_the_paired_shim():
    definitions = {n.name: n.args for tree in init_trees(CORE / "vnflight.rpy")
                   for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    docs = (CORE / "docs/DEVELOPER.md").read_text(encoding="utf-8")
    checked = set()
    for name, arguments in re.findall(r"`(_vnf_\w+)\(([^`\n]*)\)`", docs):
        if name not in definitions:
            continue
        # Prose call examples are not declarations; declarations name only
        # parameters/defaults. **fields is a variadic label, not a keyword.
        try:
            signature = ast.parse("def api(" + arguments + "): pass").body[0].args
        except SyntaxError:
            continue
        actual = definitions[name]
        names = {arg.arg for arg in actual.posonlyargs + actual.args + actual.kwonlyargs}
        documented = {arg.arg for arg in signature.posonlyargs + signature.args + signature.kwonlyargs}
        assert documented <= names, (name, documented - names)
        checked.add(name)
    assert {"_vnf_require_shim_api", "_vnf_register_label_callback",
            "_vnf_register_overlay_screen", "_vnf_set_screen_section_depth"} <= checked
