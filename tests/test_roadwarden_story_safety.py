"""The adapter cannot invent an attitude or rewrite the game's saved story."""
import ast
import copy
from types import SimpleNamespace

from hypothesis import given, settings, strategies as st

from test_roadwarden_shim_api import module, SOURCE


ATTITUDES = ('friendly', 'playful', 'distanced', 'intimidating', 'vulnerable')


def transform():
    names = ('_vnf_extract_at_value', '_vnf_roadwarden_promote_attitudes')
    nodes = [n for n in module().body if isinstance(n, ast.FunctionDef) and n.name in names]
    store = SimpleNamespace(nvl_list=[object(), object()], _history_list=[object(), object()])
    ns = {'_ROADWARDEN_ATTITUDES': ATTITUDES, 'renpy': SimpleNamespace(store=store)}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns[names[1]], store


@settings(max_examples=80, deadline=None)
@given(st.permutations(ATTITUDES), st.permutations(ATTITUDES), st.booleans(),
       st.sets(st.sampled_from(ATTITUDES)))
def test_only_explicit_attitude_evidence_can_attach_setup(choice_order, button_order, annotated, missing):
    apply, store = transform()
    history, nvl = store._history_list[:], store.nvl_list[:]
    choices = [dict(source='choice', index=i+1, label='Same reply',
                    **({'_attitude': attitude} if annotated else {}))
               for i, attitude in enumerate(choice_order)]
    buttons = [dict(source='button', label=attitude,
                    action_strs=['SetField field=at value=' + attitude])
               for attitude in button_order if attitude not in missing]
    actions = choices + buttons
    before = copy.deepcopy(actions)
    result = apply(actions, {'has_choices': True})
    assert store._history_list == history and store.nvl_list == nvl
    if not annotated:
        assert result == before
    else:
        for choice, expected in zip(result[:len(choices)], choice_order):
            assert choice['id'] == expected
            assert choice['annotation'] == expected
            assert choice['pre_set'] == [('at', expected)]
            if expected in missing:
                assert 'pre_resolve_steps' not in choice
            else:
                assert choice['pre_resolve_steps'][0]['match_action_value'] == expected


def test_adapter_has_no_observer_that_replaces_or_mutates_native_history():
    tree = module()
    assert not any(isinstance(n, ast.FunctionDef) and n.name == '_vnf_roadwarden_nvl_dedup'
                   for n in tree.body)
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)):
            root = node.value
            while isinstance(root, ast.Subscript):
                root = root.value
            assert not (isinstance(root, ast.Attribute) and root.attr in ('nvl_list', '_history_list'))
        if isinstance(node, ast.Attribute) and node.attr in ('nvl_list', '_history_list'):
            assert isinstance(node.ctx, ast.Load)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            # Direct and indexed mutations are forbidden, while read-only access
            # for presentation is allowed. No current command owns Archive edits.
            root = node.func.value
            while isinstance(root, ast.Subscript):
                root = root.value
            if isinstance(root, ast.Attribute) and root.attr in ('nvl_list', '_history_list'):
                assert node.func.attr not in ('append', 'extend', 'pop', 'remove', 'clear',
                                              '__setitem__', '__delitem__', 'insert', 'sort', 'reverse')
