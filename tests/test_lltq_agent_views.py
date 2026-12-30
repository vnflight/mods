"""Long Live the Queen: what the class chooser, a panel or a help button shows.

- The class chooser lists plain names under headers that say how to act;
  the period-qualified names stay aliases.
- The Mood screen summary names all four axes.
- The skill counter says it counts skills above zero.
- The bare "?" help button is hidden.
- The outfit menu says that picking an outfit closes it.
- A Skills screen bar fed by a known skill variable is named after it.
- The Skills and Mood buttons keep their names while their page is open,
  and opening a page tells what it shows.
- The status line names every skill that moved this week; an outfit change
  is not a skill change, and the line names the groups the outfit boosts.
- The Skills info block lists each skill group's bonus first.
- Skip Ahead is listed as UI, not as a numbered option.
- Done names the classes it keeps from last week.
- Replies on the weekend map read on for its question, which follows the
  activities by about 1.5 s.
"""
from pathlib import Path
import textwrap
from types import SimpleNamespace as NS

import pytest

SOURCE = (Path(__file__).resolve().parents[1] / 'long_live_the_queen'
          / 'long_live_the_queen.rpy').read_text(encoding='utf-8')


def load(store=None, screens=(), input_hook=True, layer=None):
    """Run the adapter's init block against recording stubs."""
    layer = [] if layer is None else layer
    registered = dict(screen=[], action=[], categories={}, labels=[], inputs=[], events=[], narration=[],
                      info={}, periodic=[], text_follows=[])
    shown = set(screens)
    ns = dict(
        renpy=NS(store=store or NS(), get_screen=lambda tag: tag in shown,
                 game=NS(context=lambda: NS(scene_lists=NS(layers={'master': layer})))),
        _vnf_register_periodic=lambda fn, interval: registered['periodic'].append(fn),
        _vnf_is_sequence=lambda value: isinstance(value, (list, tuple)),
        _vnf_text=str,
        _VNF_NATIVE_DICT_TYPE=dict,
        _VNF_NATIVE_LIST_TYPE=list,
        _VNF_NATIVE_SET_TYPE=set,
        _vnf_require_shim_api=lambda *args: True,
        _vnf_get_inventory_stats=lambda: ([], {}),
        _vnf_is_mapping=lambda value: isinstance(value, dict),
        _vnf_add_screen_transform=lambda fn, priority=50: registered['screen'].append((priority, fn.__name__)),
        _vnf_add_action_transform=lambda fn, priority=50: registered['action'].append((priority, fn.__name__)),
        _vnf_register_button_category=lambda name, header, compact=False, collapse='open': registered[
            'categories'].__setitem__(name, (header, compact) if collapse == 'open' else (header, compact, collapse)),
        _vnf_add_alias_provider=lambda fn, priority=50: None,
        _vnf_add_progress_checker=lambda fn: None,
        _vnf_register_label_callback=lambda fn: registered['labels'].append(fn),
        _vnf_add_event_hook=lambda fn: registered['events'].append(fn),
        _vnf_publish_narration=lambda text: registered['narration'].append(text) or True,
        _vnf_register_info_block=lambda name, header, **kwargs: registered['info'].__setitem__(
            name, dict(kwargs, header=header)) or True,
        _vnf_expect_text_after=lambda target, seconds: registered['text_follows'].append(
            (target, seconds)) or True,
    )
    if input_hook:
        ns['_vnf_add_input_control_transform'] = lambda fn, priority=50: registered['inputs'].append(fn)
    exec(textwrap.dedent(SOURCE.split('init -989 python:\n', 1)[1]), ns)
    ns['_registered'] = registered
    return ns


GROUPS = ['Royal Demeanor', 'Faith']


def chooser(morning_classes, evening_classes, groups=GROUPS):
    def rows(field, labels):
        return [dict(label=label, action_strs=['SetField field={} value={}'.format(field, label)])
                for label in labels]
    buttons = (rows('current_morning_activity_group', groups)
               + rows('current_morning_activity', morning_classes)
               + rows('current_evening_activity_group', groups)
               + rows('current_evening_activity', evening_classes)
               + [dict(label='Done', action_strs=['Function'])])
    return [dict(_tag='class_chooser', buttons=buttons, texts=[])]


def store(morning=None, evening=None, morning_group=None, evening_group=None):
    return NS(current_morning_activity=morning, current_evening_activity=evening,
              current_morning_activity_group=morning_group, current_evening_activity_group=evening_group)


def test_the_chooser_lists_plain_names_with_qualified_aliases():
    ns = load(store(evening_group='Faith'))
    rows = ns['_vnf_lltq_label_class_chooser'](chooser(['Swords'], ['Swords', 'Lore']))[0]['buttons']
    shown = [(b['label'], b.get('original_label'), b.get('_category'), b.get('is_selected', False))
             for b in rows]
    # The store's pick is marked selected like the game's own mark, so a
    # closed list's one-line summary still names it.
    assert shown == [
        ('Royal Demeanor', 'Morning category: Royal Demeanor', 'lltq_morning_groups', False),
        ('Faith', 'Morning category: Faith', 'lltq_morning_groups', False),
        ('Swords', 'Morning: Swords', 'lltq_morning_classes', False),
        ('Royal Demeanor', 'Evening category: Royal Demeanor', 'lltq_evening_groups', False),
        ('Faith', 'Evening category: Faith', 'lltq_evening_groups', True),
        ('Swords', 'Evening: Swords', 'lltq_evening_classes', False),
        ('Lore', 'Evening: Lore', 'lltq_evening_classes', False),
        ('Done', None, 'lltq_ui', False),
    ]
    assert not any(b.get('annotation') for b in rows)
    # Done commits the in-place picks: a rewind to a choice returns to it.
    assert [b['label'] for b in rows if b.get('_decision_point') is True] == ['Done']
    # The same view always reads the same way, however it was reached.
    again = ns['_vnf_lltq_label_class_chooser'](chooser(['Swords'], ['Swords', 'Lore']))[0]['buttons']
    assert [(b['label'], b.get('_category')) for b in again] == [(s[0], s[2]) for s in shown]


@pytest.mark.parametrize('value, drawn, shown', [
    ('dungeons', 'Visit Dungeons\n+1 Willful +1 Angry', 'Visit Dungeons (+1 Willful, +1 Angry)'),
    ('dungeons', 'Visit Dungeons No Effect', 'Visit Dungeons (No Effect)'),
    ('service', 'Attend Service -1 Afraid', 'Attend Service (-1 Afraid)'),
    ('garden', 'Walk in the Gardens +1 Lonely +1Cheerful', 'Walk in the Gardens (+1 Lonely, +1 Cheerful)'),
    ('sports', 'Sports +1 Angry -1 Lonely', 'Play Sports (+1 Angry, -1 Lonely)'),
    ('treasury', 'Visit the Treasury ???', 'Visit Treasury (unknown effect)'),
    ('court', 'Court', 'Attend Court'),
    ('court', None, 'Attend Court'),
])
def test_a_weekend_activity_shows_the_effects_the_game_draws(value, drawn, shown):
    # They change with the mood: a fixed table told an agent the wrong ones.
    ns = load()
    row = dict(label=drawn, action_strs=['Partial value=' + value])
    for _ in range(2):  # The screen transform and the action transform both run.
        ns['_vnf_lltq_annotate_weekend_rows']([row])
        assert row['label'] == shown


def test_weekend_activities_are_castle_decisions_however_labelled():
    ns = load()
    mapped = 'Attend Court'
    buttons = [dict(label='Court', action_strs=['Partial value=court']),
               dict(label=mapped, action_strs=['Partial value=court']),
               dict(label='Mood', action_strs=['Function'])]
    rows = ns['_vnf_lltq_label_weekend_map']([dict(_tag='map', buttons=buttons, texts=[])])[0]['buttons']
    assert [(b['label'], b.get('_category'), b.get('_decision_point')) for b in rows] == [
        (mapped, 'castle', True), (mapped, 'castle', True), ('Mood', 'options', None)]
    actions = ns['_vnf_lltq_label_weekend_map_actions'](
        [dict(label='Court', action_strs=['Partial value=court'])], {})
    assert actions[0]['_category'] == 'castle' and actions[0]['_decision_point'] is True


def test_the_weekend_map_waits_for_its_question():
    """The activities are drawn one interaction before the weekend question
    (about 1.5 s apart in a run's bridge log): the map is declared, with a
    3 s bound, and nothing else is."""
    ns = load()
    [(predicate, seconds)] = ns['_registered']['text_follows']
    assert seconds == 3
    weekend = [dict(id='_focus_list:Garden', screen='_focus_list', action_strs=['Partial value=garden']),
               dict(id='_focus_list:Mood', screen='_focus_list', action_strs=['Function'])]
    assert predicate(weekend) is True
    assert predicate(weekend[1:]) is False
    assert predicate([dict(id='class_chooser:Done', screen='class_chooser', action_strs=['Return'])]) is False
    assert predicate([dict(id='x', screen='x')]) is False


def test_chooser_lists_are_compact_and_say_how_to_act():
    reg = load()['_registered']
    for name, header, prefix in (
            ('lltq_morning_groups', 'MORNING CATEGORIES', 'Morning category'),
            ('lltq_morning_classes', 'MORNING CLASSES', 'Morning'),
            ('lltq_evening_groups', 'EVENING CATEGORIES', 'Evening category'),
            ('lltq_evening_classes', 'EVENING CLASSES', 'Evening')):
        assert reg['categories'][name] == ('{} (act "{}: <name>")'.format(header, prefix), True, 'closed')
    assert not any(name.endswith('_unchanged') for name in reg['categories'])


def test_chooser_rows_drop_a_description_that_repeats_them():
    ns = load(store(morning_group='Faith'))
    screens = chooser([], [], groups=['Faith', 'Lore'])
    buttons = screens[0]['buttons']
    buttons[0].update(tooltip='morning: Faith', is_selected=True)
    buttons[1]['description'] = 'Old tales and older songs'
    buttons[2]['tooltip'] = 'evening: Faith'
    out = ns['_vnf_lltq_label_class_chooser'](screens)[0]['buttons']
    assert 'tooltip' not in out[0] and 'tooltip' not in out[2]
    assert out[1]['description'] == 'Old tales and older songs'
    # The game's own selection mark is kept as it is.
    assert out[0]['is_selected'] is True and 'annotation' not in out[0]


def outfit_actions():
    return [dict(source='choice', screen='choice', label='Boarding School Uniform'),
            dict(source='choice', screen='choice', label='Done'),
            dict(source='button', screen='sidebar', label='Mood')]


def test_the_outfit_menu_says_a_pick_closes_it():
    ns = load()
    [on_label] = ns['_registered']['labels']
    context = dict(choice_labels=['Boarding School Uniform', 'Done'])
    on_label('outfit_page', False)
    out = ns['_vnf_lltq_label_outfit_menu'](outfit_actions(), context)
    assert out[0]['annotation'] == 'wears it and closes the outfit menu'
    assert out[1]['annotation'] == 'closes the outfit menu, keeping the current outfit'
    assert 'annotation' not in out[2]
    # Any other menu with a Done, the week menu beside it or not, is left alone.
    for label in ('week_events', None):
        on_label(label, False)
        out = ns['_vnf_lltq_label_outfit_menu'](outfit_actions(), context)
        assert not any('annotation' in a for a in out)


@pytest.mark.parametrize('event', [
    dict(type='game_resumed', reason='load'), dict(type='game_resumed', reason='rollback'),
    dict(type='game_started'), dict(type='left_to_title')])
def test_outfit_notes_do_not_cross_into_another_timeline(event):
    ns = load()
    [on_label] = ns['_registered']['labels']
    [hook] = ns['_registered']['events']
    on_label('outfit_page', False)
    hook(event)
    rows = [dict(source='choice', label='Read'), dict(source='choice', label='Done')]
    out = ns['_vnf_lltq_label_outfit_menu'](rows, dict(choice_labels=['Read', 'Done']))
    assert not any('annotation' in a for a in out)


def skills_store():
    skill = lambda name, var: NS(name=name, varname=var)
    demeanor = NS(name='Royal Demeanor', stats=[skill('Composure', 'composure'), skill('Elegance', 'elegance')])
    return NS(social_skills=NS(groups=[demeanor]), composure=5.0, elegance=0)


def bar(id, label, screen='stats', **source):
    return dict(id=id, kind='bar', label=label, screen=screen,
                _locator=dict(screen=screen, value_source=source))


def test_a_skill_bar_is_named_from_its_store_variable():
    ns = load(skills_store())
    [hook] = ns['_registered']['inputs']
    rows = [bar('a', '5.0', type='VariableValue', variable='composure'),
            bar('b', '0.0', type='FieldValue', field='elegance', owner='store'),
            bar('c', '0.0', type='StaticValue'),
            bar('d', 'Volume', type='FieldValue', field='composure', owner='preferences'),
            dict(id='e', kind='bar', label='0.0', screen='stats')]
    out = hook(rows)
    assert [(r['id'], r['label'], r.get('group_description')) for r in out] == [
        ('a', 'Composure', 'Royal Demeanor'), ('b', 'Elegance', 'Royal Demeanor'),
        ('c', '0.0', None), ('d', 'Volume', None), ('e', '0.0', None)]


def test_a_bar_named_like_a_skill_without_store_evidence_keeps_its_name():
    [hook] = load(skills_store())['_registered']['inputs']
    rows = [
        # A screen variable, and a field of some other object, named composure.
        bar('local', 'Meter', type='ScreenVariableValue', variable='composure'),
        bar('object', 'Meter', type='FieldValue', field='composure'),
        bar('dict', 'Meter', type='DictValue', key='composure'),
        # The store's own variable, drawn on another screen.
        bar('elsewhere', 'Meter', screen='hud', type='VariableValue', variable='composure')]
    assert [r['label'] for r in hook(rows)] == ['Meter'] * 4


def test_an_older_shim_without_the_input_hook_still_loads():
    ns = load(skills_store(), input_hook=False)
    assert ns['_registered']['inputs'] == []


def test_the_mood_screen_names_all_four_axes():
    ns = load(NS(mood='Lonely', willful=1, cheerfulness=-2, anger=3.5, crowded=-4))
    summary = ns['_vnf_lltq_mood_summary']()
    assert ('Willful/Yielding 1, Cheerful/Depressed -2, Angry/Afraid 3.5, Pressured/Lonely -4') in summary
    assert summary.startswith('Mood screen: current mood is Lonely')


def test_the_skill_counter_says_what_it_counts():
    skill = lambda name, var: NS(name=name, varname=var)
    group = NS(groups=[NS(stats=[skill('Herbs', 'herbs'), skill('Poison', 'poison'), skill('Lore', 'lore')])])
    st = NS(herbs=12.0, poison=3, lore=0, social_skills=group, weeknum_shown=4, mood='Cheerful')
    stats = load(st)['_vnf_lltq_state_stats']()
    assert stats['skills_above_zero'] == 2 and 'trained_skills' not in stats


@pytest.mark.parametrize('screen', ['_focus_list', 'say', 'sidebar'])
def test_the_bare_help_button_is_hidden(screen):
    ns = load()
    actions = [dict(source='button', screen=screen, label='?'), dict(source='button', screen=screen, label='Log'),
               dict(source='choice', screen='choice', label='?')]
    out = ns['_vnf_lltq_hide_help_chrome'](actions, {})
    assert [bool(a.get('hidden')) for a in out] == [True, False, False]


def sidebar(*rows, **kw):
    pages = [dict(_tag=tag, texts=[], buttons=[]) for tag in kw.get('pages', ())]
    return [dict(_tag='sidebar', texts=[], buttons=[
        dict(label=label, action_strs=['Hide screen=stats', 'Jump label={}'.format(target)])
        for label, target in rows])] + pages


ROWS = (('skills', 'skills_page'), ('mood', 'room_nofade_page'), ('outfit', 'outfit_page'),
        ('[unlabelled]', 'room_nofade_page'))


def test_an_open_page_keeps_its_button_name():
    ns = load()
    # On the Mood page the game points its Mood button back at the room.
    out = ns['_vnf_lltq_label_sidebar'](sidebar(*ROWS, pages=['moods']))[0]['buttons']
    assert [(b['label'], b.get('annotation')) for b in out] == [
        ('Skills', None), ('Mood', 'open; clicking it returns to the room'),
        ('Outfit', None), ('Room', None)]


@pytest.mark.parametrize('pages', [[], ['stats'], ['moods', 'class_chooser']])
def test_a_page_not_shown_is_not_called_open(pages):
    # The game can leave the button pointing at the room under the class
    # chooser; the name stays, the note does not.
    out = load()['_vnf_lltq_label_sidebar'](sidebar(*ROWS, pages=pages))[0]['buttons']
    assert [(b['label'], b.get('annotation')) for b in out] == [
        ('Skills', None), ('Mood', None), ('Outfit', None), ('Room', None)]


def test_opening_a_page_tells_what_it_shows():
    skill = lambda name, var: NS(name=name, varname=var)
    group = NS(groups=[NS(stats=[skill('Herbs', 'herbs'), skill('Poison', 'poison')])])
    ns = load(NS(herbs=12.0, poison=0, social_skills=group, mood='Lonely', willful=1,
                 cheerfulness=0, anger=0, crowded=0))
    [on_label] = ns['_registered']['labels']
    for label in ('skills_page', 'mood_page', 'mood_weekend_page', 'room_nofade_page', 'week_events'):
        on_label(label, True)
    told = ns['_registered']['narration']
    assert told[0] == 'Skills screen: Herbs 12'
    assert told[1] == told[2] and told[1].startswith('Mood screen: current mood is Lonely')
    assert len(told) == 3
    # The status line no longer repeats an open page.
    assert 'screen' not in ns['_vnf_lltq_state_stats']()['_summary']


def week_store(week, **skills):
    skill = lambda name: NS(name=name.capitalize(), varname=name)
    names = ['composure', 'herbs', 'lore', 'poison', 'swords', 'voice']
    group = NS(groups=[NS(stats=[skill(name) for name in names])])
    values = dict((name, 0) for name in names)
    values.update(skills)
    return NS(weeknum_shown=week, mood='Cheerful', social_skills=group,
              current_morning_activity='Poison', current_evening_activity='Lore',
              current_morning_activity_group=None, current_evening_activity_group=None, **values)


def test_the_status_line_names_every_skill_that_moved_this_week():
    st = week_store(2, composure=40, herbs=30, lore=20, swords=15, voice=12)
    ns = load(st)
    stats = ns['_vnf_lltq_state_stats']
    assert 'skills_this_week' not in stats()
    st.poison, st.lore = 10, 25.5
    out = stats()
    # Poison is not in the top five, and still told.
    assert 'Poison' not in out['top_skills']
    assert out['skills_this_week'] == 'Poison 0->10, Lore 20->25.5'
    assert out['_summary'].endswith(' | This week: Poison 0->10, Lore 20->25.5')
    # A new week starts from the values it begins with.
    st.weeknum_shown = 3
    assert 'skills_this_week' not in stats()


def outfit_store(week=5, outfit='quill', **skills):
    skill = lambda name: NS(name=name.capitalize(), varname=name)
    scribes = NS(name='Scribes', varname='scribes_bonus', stats=[skill('ink'), skill('seals')])
    riders = NS(name='Riders', varname='riders_bonus', stats=[skill('saddle')])
    values = dict(ink=40, seals=30, saddle=20)
    values.update(skills)
    return NS(weeknum_shown=week, mood='Cheerful', social_skills=NS(groups=[scribes, riders]),
              current_morning_activity='Ink', current_evening_activity=None,
              current_morning_activity_group=None, current_evening_activity_group=None,
              outfit_for_statgroup={'Scribes': 'quill', 'Riders': 'spurs'}, current_outfit=outfit,
              scribes_bonus=-1.375, riders_bonus=1.0, **values)


def test_an_outfit_change_is_not_a_skill_change():
    st = outfit_store()
    stats = load(st)['_vnf_lltq_state_stats']
    out = stats()
    assert 'skills_this_week' not in out and out['outfit_boosts'] == 'Scribes'
    assert ' | Outfit boosts: Scribes | ' in out['_summary']
    # Changing outfits moves the boosted groups' values; nothing was learnt.
    st.current_outfit, st.ink, st.seals, st.saddle = 'spurs', 30, 20, 30
    out = stats()
    assert 'skills_this_week' not in out and out['outfit_boosts'] == 'Riders'
    # Learning after the change is still told, from the new values.
    st.saddle = 35
    assert stats()['skills_this_week'] == 'Saddle 30->35'
    # A plain outfit boosts nothing.
    st.current_outfit = 'plain'
    assert 'outfit_boosts' not in stats()


def test_an_outfit_change_with_a_new_week_starts_from_the_new_values():
    st = outfit_store()
    stats = load(st)['_vnf_lltq_state_stats']
    stats()
    st.weeknum_shown, st.current_outfit, st.ink = 6, 'spurs', 30
    assert 'skills_this_week' not in stats()
    st.ink = 33
    assert stats()['skills_this_week'] == 'Ink 30->33'


def test_learning_and_an_outfit_change_between_two_reads_keeps_the_learning():
    st = outfit_store()
    stats = load(st)['_vnf_lltq_state_stats']
    stats()
    st.saddle += 5
    st.current_outfit, st.saddle, st.ink, st.seals = 'spurs', st.saddle + 10, st.ink - 10, st.seals - 10
    assert stats()['skills_this_week'] == 'Saddle 30->35'


def test_a_week_begun_by_the_class_chooser_keeps_its_outfit():
    st = outfit_store()
    ns = load(st)
    ns['_vnf_lltq_done_note']()
    st.current_outfit, st.saddle, st.ink, st.seals = 'spurs', 30, 30, 20
    assert 'skills_this_week' not in ns['_vnf_lltq_state_stats']()


def test_no_outfit_matches_no_unset_table_entry():
    st = outfit_store(outfit=None)
    st.outfit_for_statgroup = {'Scribes': None, 'Riders': 'spurs'}
    stats = load(st)['_vnf_lltq_state_stats']
    assert 'outfit_boosts' not in stats()
    # Putting on the spurs from no outfit adds only the Riders boost.
    st.current_outfit, st.saddle = 'spurs', 30
    assert 'skills_this_week' not in stats()


def test_the_skills_block_lists_each_groups_bonus_first():
    ns = load(outfit_store())
    stats = ns['_vnf_lltq_skill_stats']()
    assert stats['_groupbonus_scribes_bonus'] == -1.38 and stats['_groupbonus_riders_bonus'] == 1.0
    block = ns['_registered']['info']['lltq_skills']
    keys, labels = block['keys'], block['labels']
    assert keys[:2] == ['_groupbonus_scribes_bonus', '_groupbonus_riders_bonus']
    assert labels['_groupbonus_scribes_bonus'] == 'Scribes bonus'
    assert keys[2:] == ['_skill_ink', '_skill_seals', '_skill_saddle']


def test_skip_ahead_is_listed_as_ui():
    ns = load(week_store(1))
    actions = [dict(source='button', screen='_focus_list', label='Skip Ahead', actions=['function'])]
    out = ns['_vnf_lltq_skip_ahead_chrome'](actions, dict(choice_labels=[]))
    assert out[0]['_category'] == 'lltq_ui' and not out[0].get('hidden')
    assert ns['_registered']['categories']['lltq_ui'] == ('UI', True)
    # Stale once a real choice is live, or after the first week.
    out = ns['_vnf_lltq_skip_ahead_chrome'](
        [dict(source='button', screen='_focus_list', label='Skip Ahead')], dict(choice_labels=['Let her stay']))
    assert out[0]['hidden'] is True
    late = load(week_store(2))['_vnf_lltq_skip_ahead_chrome'](
        [dict(source='button', screen='_focus_list', label='Skip Ahead')], dict(choice_labels=[]))
    assert late[0]['hidden'] is True


def done_annotation(ns):
    rows = ns['_vnf_lltq_label_class_chooser'](chooser(['Poison'], ['Lore']))[0]['buttons']
    return [b for b in rows if b['label'] == 'Done'][0].get('annotation')


def test_done_names_the_classes_kept_from_last_week():
    st = week_store(1)
    ns = load(st)
    ns['_vnf_lltq_state_stats']()
    st.weeknum_shown = 2
    assert done_annotation(ns) == "keeps last week's Morning: Poison, Evening: Lore"
    st.current_evening_activity = 'Swords'
    assert done_annotation(ns) == "keeps last week's Morning: Poison"
    st.current_morning_activity = 'Herbs'
    assert done_annotation(ns) is None


def test_last_weeks_picks_are_the_ones_last_seen_in_it():
    st = week_store(1)
    ns = load(st)
    ns['_vnf_lltq_state_stats']()
    st.current_morning_activity = 'Swords'
    ns['_vnf_lltq_state_stats']()
    st.current_morning_activity = 'Poison'
    ns['_vnf_lltq_state_stats']()
    # Week 2 is first seen after Morning already changed to Herbs.
    st.weeknum_shown = 2
    st.current_morning_activity = 'Herbs'
    assert done_annotation(ns) == "keeps last week's Evening: Lore"


def test_without_last_week_done_names_only_the_current_picks():
    st = week_store(1)
    ns = load(st)
    ns['_vnf_lltq_state_stats']()
    [forget] = ns['_registered']['events']
    forget(dict(type='game_resumed', reason='load'))
    st.weeknum_shown = 2
    assert done_annotation(ns) == 'keeps Morning: Poison, Evening: Lore'
    # A week first seen after one that was not the week before: the same.
    st.weeknum_shown = 5
    st.current_evening_activity = None
    assert done_annotation(ns) == 'keeps Morning: Poison'
    st.current_morning_activity = None
    assert done_annotation(ns) is None


class Text:
    def __init__(self, *pieces):
        self.text = list(pieces)


class Window:
    def __init__(self, child):
        self.child = child


class MultiBox:
    def __init__(self, *children):
        self.children = list(children)


def shown(tag, displayable):
    return NS(tag=tag, displayable=displayable)


def test_skill_checks_and_the_defeat_page_are_published_once():
    """The game draws them on the master layer inside a window or box; a
    player reads them, so the agent should too."""
    layer = [shown('bubble156', Window(Text('Check: Juggling ', '{b}=>{/b} Missed'))),
             shown('epitext', Window(MultiBox(Text('The heir fell before the crown.')))),
             shown('bg', Window(Text('Not story text')))]
    ns = load(layer=layer)
    [publish] = ns['_registered']['periodic']
    publish()
    # A hiding bubble keeps its text under another tag: still the same check.
    layer[0] = shown('hide$bubble156', layer[0].displayable)
    publish()
    assert ns['_registered']['narration'] == ['[Check: Juggling => Missed]', 'The heir fell before the crown.']


@pytest.mark.parametrize('event', [dict(type='game_resumed', reason='rollback'),
                                   dict(type='game_resumed', reason='load')])
def test_a_rewind_or_load_shows_the_page_again(event):
    layer = [shown('epitext', MultiBox(Text('The heir fell before the crown.')))]
    ns = load(layer=layer)
    [publish] = ns['_registered']['periodic']
    [hook] = ns['_registered']['events']
    publish()
    hook(event)
    publish()
    assert ns['_registered']['narration'] == ['The heir fell before the crown.'] * 2


def test_a_refused_publish_is_tried_again_while_still_shown():
    layer = [shown('bubble7', Window(Text('Check: Juggling => Missed')))]
    ns = load(layer=layer)
    [publish] = ns['_registered']['periodic']
    accepted = [False]
    published = []
    ns['_vnf_publish_narration'] = lambda text: published.append(text) or accepted[0]
    publish()
    accepted[0] = True
    publish()
    publish()
    assert published == ['[Check: Juggling => Missed]'] * 2


def test_a_check_shown_again_after_a_gap_is_published_again():
    layer = [shown('bubble7', Window(Text('Check: Juggling => Missed')))]
    ns = load(layer=layer)
    [publish] = ns['_registered']['periodic']
    publish()
    saved = layer.pop()
    publish()  # A tick without it retires the occurrence.
    layer.append(saved)
    publish()
    assert ns['_registered']['narration'] == ['[Check: Juggling => Missed]'] * 2


def test_every_text_under_a_box_is_read():
    layer = [shown('epitext', MultiBox(Text('First line.'), Window(Text('Second line.'))))]
    ns = load(layer=layer)
    [publish] = ns['_registered']['periodic']
    publish()
    assert ns['_registered']['narration'] == ['First line.\nSecond line.']


class Container:
    """Like the engine's Container.add: the last child is in both places."""
    def __init__(self, *children):
        self.children = []
        self.child = None
        for child in children:
            self.children.append(child)
            self.child = child


def test_a_page_reads_once_in_display_order():
    page = Container(Window(Text('First.')), Text('Second.'))
    ns = load(layer=[shown('epitext', page)])
    [publish] = ns['_registered']['periodic']
    publish()
    assert ns['_registered']['narration'] == ['First.\nSecond.']


def test_main_menu_suppresses_lltq_inventory_and_stats():
    st = NS(main_menu=False, week=3, mood_afraid=1, current_outfit='royal',
            RoyalDemeanor_Composure=15)
    ns = load(store=st)
    before = ns['_vnf_get_inventory_stats']()
    assert before[1].get('week') == 3
    st.main_menu = True
    assert ns['_vnf_get_inventory_stats']() == ([], {})
    st.main_menu = False
    assert ns['_vnf_get_inventory_stats']() == before

    class TitleStore:
        main_menu = True
        def __getattr__(self, name):
            raise AssertionError('No character observation on title: ' + name)

    ns_title = load(store=TitleStore())
    assert ns_title['_vnf_get_inventory_stats']() == ([], {})


def test_wide_defeat_page_follows_all_branches_without_following_a_cycle():
    lines = ['Line %d.' % n for n in range(1, 21)]
    page = MultiBox(*(Window(Text(line)) for line in lines))
    page.children.insert(1, page)
    page.children.append(page.children[0])
    ns = load(layer=[shown('epitext', page)])
    publish, = ns['_registered']['periodic']
    publish()
    publish()
    assert ns['_registered']['narration'] == ['\n'.join(lines + lines[:1])]
