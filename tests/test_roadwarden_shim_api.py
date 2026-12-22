"""The adapter calls the supported shim API, never a partial queue write."""
import ast
import functools
import json
from pathlib import Path
import textwrap
import types
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'roadwarden/roadwarden.rpy'


@functools.lru_cache(maxsize=None)
def module(guarded=False):
    """The adapter's syntax tree, parsed once: callers read it, never edit it."""
    source = SOURCE.read_text(encoding='utf-8')
    block = source.split('init -989 python:\n', 1)[1].split('\ninit ', 1)[0]
    tree = ast.parse('\n'.join(line[4:] if line.startswith('    ') else line
                              for line in block.splitlines()))
    return tree if guarded else ast.Module(body=tree.body[0].body, type_ignores=[])


class RoadwardenShimApiTests(unittest.TestCase):
    def test_unavailable_or_disabled_adapter_skips_every_actual_init_body(self):
        import re
        blocks = []
        root = SOURCE.parent.parent
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        required = {entry["file"]: entry["requires_shim_api"]
                    for game in manifest["games"].values() for entry in game["mods"]}
        for name in sorted(required):
            path = root / name
            source = path.read_text(encoding='utf-8')
            for block in re.split(r'^init [^\n]+python:\n', source, flags=re.MULTILINE)[1:]:
                tree = ast.parse('\n'.join(line[4:] if line.startswith('    ') else line
                                          for line in block.splitlines()))
                self.assertEqual(len(tree.body), 1)
                guard = tree.body[0]
                self.assertIsInstance(guard, ast.If)
                # The runtime guard asks for exactly the API the manifest declares.
                self.assertEqual(guard.test.args[0].value, required[name])
                blocks.append(compile(tree, str(path), 'exec'))
        self.assertEqual(len(blocks), 8)
        for available in (False, True):
            calls = []
            namespace = ({'_vnf_require_shim_api': lambda version, name:
                          calls.append((version, name)) or False} if available else {})
            before = set(namespace)
            for code in blocks:
                exec(code, namespace)
            self.assertEqual(set(namespace) - before, {'__builtins__'})
            self.assertEqual(len(calls), 8 if available else 0)

    def test_augmented_attitudes_keep_direct_setup_value(self):
        fn = next(node for node in module().body if isinstance(node, ast.FunctionDef)
                  and node.name == '_vnf_roadwarden_promote_attitudes')
        ns = {'_ROADWARDEN_ATTITUDES': ['friendly', 'vanity'],
              '_vnf_extract_at_value': lambda row: row.get('attitude'),
              '_vnf_log': lambda text: None}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(SOURCE), 'exec'), ns)
        choices = [dict(source='choice', label='Tell him.', _attitude=value)
                   for value in ['friendly', 'vanity']]
        buttons = [dict(source='button', attitude=value) for value in ['friendly', 'vanity']]
        result = ns[fn.name](choices + buttons, {'has_choices': True})
        for row, value in zip([r for r in result if r['source']=='choice'], ['friendly', 'vanity']):
            self.assertEqual(row['id'], value)
            self.assertEqual(row['pre_set'], [('at', value)])
            self.assertEqual(row['pre_resolve_steps'][0]['match_action_value'], value)

    def test_augmented_attitude_without_viewer_button_uses_direct_setup(self):
        fn = next(node for node in module().body if isinstance(node, ast.FunctionDef)
                  and node.name == '_vnf_roadwarden_promote_attitudes')
        ns = {'_ROADWARDEN_ATTITUDES': ['friendly', 'vanity'],
              '_vnf_extract_at_value': lambda row: row.get('attitude'),
              '_vnf_log': lambda text: None}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(SOURCE), 'exec'), ns)
        for buttons in ([], [dict(source='button', attitude='friendly')]):
            choice = dict(source='choice', label='Tell him.', _attitude='vanity')
            result = ns[fn.name]([choice] + buttons, {'has_choices': True})
            self.assertEqual(result[0]['id'], 'vanity')
            self.assertEqual(result[0]['pre_set'], [('at', 'vanity')])
            self.assertNotIn('pre_resolve_steps', result[0])

    def test_scan_has_no_independent_receipt_publisher(self):
        calls = [node for node in ast.walk(module()) if isinstance(node, ast.Call)]
        receipts = [node for node in calls if isinstance(node.func, ast.Name)
                    and node.func.id == '_vnf_receipt']
        self.assertEqual(len(receipts), 0)
        for node in calls:
            self.assertFalse(any(kw.arg == 'type' and isinstance(kw.value, ast.Constant)
                                and kw.value.value == 'command_result' for kw in node.keywords))


    def test_scan_timeout_uses_the_declared_clock(self):
        fn = next(node for node in module().body if isinstance(node, ast.FunctionDef)
                  and node.name == '_vnf_periodic_inventory_scan')
        aborted = []
        ns = {'_vnf_inv_scan_active': [True], '_vnf_inv_scan_phase': ['click_item'],
              '_vnf_inv_scan_deadline': [0], '_vnf_inv_scan_abort': aborted.append,
              '_vnf_clock': lambda: 100.0,
              '_vnf_inv_scan_completion': [types.SimpleNamespace(is_current=lambda: True, step_result=None)]}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(SOURCE), 'exec'), ns)
        ns[fn.name]()
        self.assertEqual(aborted, ['Timeout in phase: click_item'])
        self.assertNotIn('_vnf_time_mod', SOURCE.read_text(encoding='utf-8'))


    def test_inventory_scan_command_starts_and_reports_before_periodic_timeout(self):
        functions = [node for node in module().body if isinstance(node, ast.FunctionDef)
                     and node.name in ('_vnf_rw_cmd_inventory_scan', '_vnf_periodic_inventory_scan')]
        events, aborted = [], []
        completion = types.SimpleNamespace(is_current=lambda: True, step_result=None)
        def defer(command, args, expected_duration=45, scoped=False):
            self.assertTrue(scoped)
            events.append((command, args))
            return completion
        ns = {'_VNF_NATIVE_LIST_TYPE': list, '_CONTROL_EXCEPTIONS': (), '_vnf_inv_scan_active': [False],
              '_vnf_inv_scan_phase': ['idle'], '_vnf_inv_scan_deadline': [0],
              '_vnf_inv_scan_queue': [[]], '_vnf_inv_scan_results': [[]],
              '_vnf_inv_scan_current': [''], '_vnf_inv_scan_total': [0],
              '_vnf_inv_scan_completion': [None], '_vnf_defer_command': defer,
              '_VNF_INV_SCAN_TIMEOUT': 10, '_VNF_RW_ITEM_NAMES': {'sword': 'Sword'},
              '_vnf_inv_scan_abort': aborted.append,
              '_vnf_client': types.SimpleNamespace(push_event=events.append),
              '_vnf_receipt': lambda **kwargs: kwargs, '_vnf_clock': lambda: 100.0,
              '_vnf_inv_scan_views': lambda: [('item', 'sword', 'menu', None, {})]}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(SOURCE), 'exec'), ns)
        ns['_vnf_rw_cmd_inventory_scan']('inventory_scan', {'nonce': 'scan'})
        self.assertTrue(ns['_vnf_inv_scan_active'][0])
        self.assertGreater(ns['_vnf_inv_scan_deadline'][0], 0)
        self.assertEqual(events, [('inventory_scan', {'nonce': 'scan'})])
        self.assertIs(ns['_vnf_inv_scan_completion'][0], completion)
        ns['_vnf_inv_scan_deadline'][0] = 0
        ns['_vnf_periodic_inventory_scan']()
        self.assertEqual(aborted, ['Timeout in phase: click_item'])


class ChronicleRuntimeTests(unittest.TestCase):
    def test_day_rewind_and_new_game_keep_explicit_cache_reset_rules(self):
        path = SOURCE.with_name('roadwarden_progress.rpy')
        block = path.read_text(encoding='utf-8').split('init -989 python:\n', 1)[1]
        tree = ast.parse(textwrap.dedent(block))
        names = {'_vnf_rw_chronicle_reset_if_rewound', '_vnf_rw_chronicle_reset',
                 '_vnf_rw_chronicle_on_label'}
        nodes = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in names]
        day = [12]
        ns = {'_vnf_rw_chronicle': {'milestones': ['camp'], 'achievements': ['quest']},
              '_vnf_rw_chronicle_seen': {'camp'}, '_vnf_rw_chronicle_last_day': [12],
              '_vnf_rw_chronicle_day': lambda: day[0]}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ns)
        ns['_vnf_rw_chronicle_reset_if_rewound']()
        self.assertEqual(ns['_vnf_rw_chronicle']['milestones'], ['camp'])
        day[0] = 3
        ns['_vnf_rw_chronicle_reset_if_rewound']()
        self.assertEqual(ns['_vnf_rw_chronicle'], {'milestones': [], 'achievements': []})
        self.assertEqual(ns['_vnf_rw_chronicle_seen'], set())
        ns['_vnf_rw_chronicle']['milestones'].append('new camp')
        ns['_vnf_rw_chronicle_on_label']('start')
        self.assertEqual(ns['_vnf_rw_chronicle']['milestones'], [])
        self.assertEqual(ns['_vnf_rw_chronicle_last_day'], [3])

    def resumed(self, event):
        """The chronicle after this event: one milestone still true, one undone."""
        path = SOURCE.with_name('roadwarden_progress.rpy')
        block = path.read_text(encoding='utf-8').split('init -989 python:\n', 1)[1]
        names = {'_vnf_rw_chronicle_reset', '_vnf_rw_chronicle_on_event'}
        nodes = [n for n in ast.walk(ast.parse(textwrap.dedent(block)))
                 if isinstance(n, ast.FunctionDef) and n.name in names]
        camp, banished = ({'node': name, 'day': day} for name, day in (('camp', 4), ('banished', 9)))
        ns = {'_vnf_rw_chronicle': {'milestones': [camp, banished], 'achievements': ['quest']},
              '_vnf_rw_chronicle_seen': {'camp', 'banished'}, '_vnf_rw_chronicle_last_day': [9],
              '_vnf_rw_chronicle_day': lambda: 9,
              '_vnf_rw_progress_graph': {'camp': {'check': lambda: True}, 'banished': {'check': lambda: False}}}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ns)
        ns['_vnf_rw_chronicle_on_event'](event)
        return ns['_vnf_rw_chronicle'], ns['_vnf_rw_chronicle_seen'], camp, banished

    def test_a_load_on_the_same_day_starts_the_chronicle_again(self):
        chronicle, seen, _, _ = self.resumed({'type': 'game_resumed', 'reason': 'load'})
        self.assertEqual((chronicle, seen), ({'milestones': [], 'achievements': []}, set()))

    def test_a_rollback_drops_only_the_milestones_it_undid(self):
        chronicle, seen, camp, _ = self.resumed({'type': 'game_resumed', 'reason': 'rollback'})
        self.assertEqual((chronicle, seen), ({'milestones': [camp], 'achievements': ['quest']}, {'camp'}))

    def test_a_finished_run_keeps_its_chronicle_at_the_title(self):
        chronicle, seen, camp, banished = self.resumed({'type': 'left_to_title'})
        self.assertEqual((chronicle, seen), ({'milestones': [camp, banished], 'achievements': ['quest']},
                                             {'camp', 'banished'}))
