"""Roadwarden difficulty buttons that close their own screen are not "selected"."""
import ast

from test_roadwarden_shim_api import module, SOURCE


def transform():
    nodes = [node for node in module().body
             if (isinstance(node, ast.FunctionDef) and node.name == '_vnf_roadwarden_self_toggle_unselected')
             or (isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == '_VNF_RW_SELF_TOGGLE_SCREENS'
                                                      for t in node.targets))]
    assert len(nodes) == 2
    ns = {}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns['_vnf_roadwarden_self_toggle_unselected']


def _button(label, *action_strs):
    return {'label': label, 'is_selected': True, 'action_strs': list(action_strs)}


def test_difficulty_buttons_closing_their_screen_are_not_selected():
    screens = [{'_tag': 'difficultypick', 'buttons': [
        _button('Casual', 'SetField field=difficulty value=1', 'ToggleScreen screen=difficultypick',
                'Start label=start'),
        _button('Standard', 'SetField field=difficulty value=2', 'ToggleScreen screen=difficultypick',
                'Start label=start')]}]
    assert transform()(screens) is screens
    assert [b['is_selected'] for b in screens[0]['buttons']] == [False, False]


def test_a_button_toggling_another_screen_keeps_its_selection():
    screens = [{'_tag': 'difficultypick', 'buttons': [
        _button('Options', 'ToggleScreen screen=preferences')]}]
    transform()(screens)
    assert screens[0]['buttons'][0]['is_selected'] is True


def test_an_unselected_button_is_untouched():
    row = {'label': 'Casual', 'is_selected': False, 'action_strs': ['ToggleScreen screen=difficultypick']}
    screens = [{'_tag': 'difficultypick', 'buttons': [row]}]
    transform()(screens)
    assert row == {'label': 'Casual', 'is_selected': False, 'action_strs': ['ToggleScreen screen=difficultypick']}


def test_other_screens_keep_a_self_toggle_selection():
    screens = [{'_tag': 'journal', 'buttons': [
        _button('Quests', 'SetField field=journal_tab value=1', 'ToggleScreen screen=journal')]}]
    transform()(screens)
    assert screens[0]['buttons'][0]['is_selected'] is True


def test_an_unrelated_settings_screen_keeps_a_real_selection():
    # A probe showed SetField plus ToggleScreen(own screen) may be a genuine selection.
    for tag in ('unrelated_settings', 'journal'):
        screens = [{'_tag': tag, 'buttons': [
            _button('Sound on', 'SetField field=sound value=1', 'ToggleScreen screen=' + tag)]}]
        transform()(screens)
        assert screens[0]['buttons'][0]['is_selected'] is True
