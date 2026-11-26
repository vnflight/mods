"""Roadwarden's "(disabled)" hint rows are disabled by the adapter.

The hints reach the menu as sensitive ChoiceReturns. The shim used to list
any row ending in "(disabled)" as disabled; that rule moves here. These rows
must stay disabled and unselectable, keep across scrape ticks, and leave the
selectable rows numbered 1..n. Labels are invented.
"""
import pytest

from test_image_label_provenance import transforms

FN = '_vnf_roadwarden_disable_hint_rows'


def augmenter():
    return transforms('roadwarden', [FN])[FN]


def menu_ctx():
    # What the shim builds when it no longer reads the label suffix: every
    # sensitive row is selectable and numbered.
    rows = [
        dict(index=None, label=u'The road forks.', caption=True, disabled=False),
        dict(index=1, label=u'Take the left path.', caption=False, disabled=False),
        dict(index=2, label=u'Too tired to climb. (disabled)', caption=False, disabled=False,
             _native_choice_ordinal=2),
        dict(index=3, label=u'Take the right path.', caption=False, disabled=False),
        dict(index=4, label=u'It is too dark to forage. (disabled) ', caption=False,
             disabled=False),
        dict(index=None, label=u'Locked door.', caption=False, disabled=True),
    ]
    return dict(choices=rows, value_map={1: 'left', 2: 'tired', 3: 'right', 4: 'dark'},
                next_idx=5, pre_sets={3: [('at', 'friendly')]},
                pre_resolve_steps={2: [{'step': 1}]}, shared={})


def test_hint_rows_are_disabled_unselectable_and_kept():
    out = augmenter()(menu_ctx())
    rows = out['choices']
    hints = [r for r in rows if r['label'].strip().endswith('(disabled)')]
    assert [r['index'] for r in hints] == [None, None]
    assert all(r['disabled'] and r['_keep_stale'] for r in hints)
    # The return value stays on the row for matching, never in value_map.
    assert [r['_choice_value'] for r in hints] == ['tired', 'dark']
    assert 'tired' not in out['value_map'].values()
    assert 'dark' not in out['value_map'].values()
    assert hints[0]['_native_choice_ordinal'] == 2


def test_selectable_rows_are_renumbered_with_their_values_and_steps():
    out = augmenter()(menu_ctx())
    selectable = [(r['index'], r['label']) for r in out['choices']
                  if not r.get('caption') and not r.get('disabled')]
    assert selectable == [(1, u'Take the left path.'), (2, u'Take the right path.')]
    assert out['value_map'] == {1: 'left', 2: 'right'}
    assert out['next_idx'] == 3
    # Steps follow their row; a hint's steps go with it.
    assert out['pre_sets'] == {2: [('at', 'friendly')]}
    assert out['pre_resolve_steps'] == {}


def test_menus_without_hint_rows_are_left_alone():
    ctx = menu_ctx()
    ctx['choices'] = [r for r in ctx['choices'] if '(disabled)' not in r['label']]
    assert augmenter()(ctx) is None


def test_rows_the_engine_already_disabled_keep_their_shape():
    # An insensitive hint row the shim already lists as disabled only gains
    # _keep_stale, as under the old shim rule; other disabled rows are left.
    row = dict(index=None, label=u'No coins. (disabled)', caption=False, disabled=True,
               _choice_value='coins')
    other = dict(index=None, label=u'Locked door.', caption=False, disabled=True)
    ctx = dict(choices=[dict(row), dict(other)], value_map={}, next_idx=1, pre_sets={},
               pre_resolve_steps={}, shared={})
    out = augmenter()(ctx)
    assert out['choices'] == [dict(row, _keep_stale=True, _rw_hint=True), other]
    assert (out['value_map'], out['next_idx']) == ({}, 1)
    # Already kept: nothing left to do.
    assert augmenter()(out) is None


def test_engine_disabled_hints_alone_leave_numbering_and_steps_as_they_are():
    # Not renumbered: index, value_map and steps stay exactly as the shim
    # built them (here deliberately not 1..n, which a renumber would change).
    rows = [dict(index=2, label=u'Go on.', caption=False, disabled=False),
            dict(index=None, label=u'No coins. (disabled)', caption=False, disabled=True)]
    ctx = dict(choices=rows, value_map={2: 'go'}, next_idx=3, pre_sets={2: [('at', 'x')]},
               pre_resolve_steps={}, shared={})
    out = augmenter()(ctx)
    assert out['choices'][0]['index'] == 2 and out['choices'][1]['_keep_stale']
    assert (out['value_map'], out['next_idx'], out['pre_sets']) == (
        {2: 'go'}, 3, {2: [('at', 'x')]})


def test_registered_before_the_dice_and_stale_hint_augmenters():
    import re
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / 'roadwarden' / 'roadwarden.rpy').read_text(encoding='utf-8')
    priorities = dict(re.findall(r'_vnf_add_menu_augmenter\((\w+), priority=(\d+)\)', source))
    assert int(priorities[FN]) < int(priorities['_vnf_roadwarden_augment_dice']) == 20
    assert int(priorities[FN]) < int(priorities['_vnf_roadwarden_drop_stale_hints'])


def test_result_passes_the_paired_core_augmenter_contract():
    # With a core checkout, run the row edit through the shim's own
    # augmenter pipeline: an invalid result would be discarded there.
    from paired_core import core_root
    import sys
    from pathlib import Path
    core = Path(core_root())
    sys.path[:0] = [str(core / 'tests'), str(core / 'src')]
    from test_shim_static import load_shim_functions
    try:
        ns = load_shim_functions('_vnf_apply_menu_augmenters')
    except Exception as exc:  # pragma: no cover - older core layouts
        pytest.skip('core augmenter pipeline not loadable: %s' % exc)
    ns['_vnf_menu_augmenters'] = [(10, augmenter())]
    logged = []
    ns['_vnf_log'] = logged.append
    out = ns['_vnf_apply_menu_augmenters'](menu_ctx())
    assert out['value_map'] == {1: 'left', 2: 'right'}
    assert not logged
    assert [r['index'] for r in out['choices']
            if r['label'].strip().endswith('(disabled)')] == [None, None]
