## Long Live the Queen helpers for vnflight.
##
## Keep this file runtime-driven.  The initial transforms are based on bridge
## screen/action metadata, not game source inspection.

init -989 python:
    if globals().get("_vnf_require_shim_api", lambda *args: False)(1, "Long Live the Queen"):

        def _vnf_lltq_action_field(action_str):
            """Extract a SetField field name from a rendered action string."""
            if "field=" not in action_str:
                return None
            raw = action_str.split("field=", 1)[1]
            return raw.split()[0].strip()

        def _vnf_lltq_action_value(action_str):
            """Extract a SetField value from a rendered action string."""
            if "value=" not in action_str:
                return None
            raw = action_str.split("value=", 1)[1]
            return raw.strip()

        def _vnf_lltq_class_choice_context(action_strs):
            """Return label prefix/category implied by LLtQ class chooser actions."""
            for action_str in action_strs:
                field = _vnf_lltq_action_field(action_str)
                if field == "current_morning_activity_group":
                    return ("Morning category", "lltq_morning_groups", field,
                            _vnf_lltq_action_value(action_str))
                if field == "current_evening_activity_group":
                    return ("Evening category", "lltq_evening_groups", field,
                            _vnf_lltq_action_value(action_str))
                if field == "current_morning_activity":
                    return ("Morning", "lltq_morning_classes", field,
                            _vnf_lltq_action_value(action_str))
                if field == "current_evening_activity":
                    return ("Evening", "lltq_evening_classes", field,
                            _vnf_lltq_action_value(action_str))
            return None

        def _vnf_lltq_class_choice_prefix(action_strs):
            context = _vnf_lltq_class_choice_context(action_strs)
            return context[0] if context else None

        def _vnf_lltq_class_choice_is_active(field, label, value):
            active_value = value if value is not None else label
            current = getattr(renpy.store, field, None)
            if active_value is not None and str(current) == str(active_value):
                return True
            if field.startswith("current_morning_"):
                lesson = _vnf_lltq_current_lesson("morning")
            elif field.startswith("current_evening_"):
                lesson = _vnf_lltq_current_lesson("evening")
            else:
                return False
            if field.endswith("_group"):
                return lesson == "not selected (category: {})".format(label)
            return lesson == label

        def _vnf_lltq_jump_label(action_str):
            """Extract a Jump label from a rendered action string."""
            if "Jump label=" not in action_str:
                return None
            raw = action_str.split("Jump label=", 1)[1]
            return raw.split()[0].strip()

        _VNF_LLTQ_SIDEBAR_LABELS = {
            "skills_page": "Skills",
            "mood_page": "Mood",
            "room_nofade_page": "Room",
            "outfit_page": "Outfit",
            "outfit_nofade_page": "Outfit",
            "schedule_page": "Classes",
            "log_page": "Log",
        }

        # While the Skills or Mood page is open, its own button jumps back to
        # the room; it keeps its name (the game's text) and says so.
        _VNF_LLTQ_OPEN_PAGE_NOTE = "open; clicking it returns to the room"

        def _vnf_lltq_sidebar_label(action_strs, label, label_source=None):
            """Return the destination label for an LLtQ sidebar button."""
            for action_str in action_strs:
                jump_label = _vnf_lltq_jump_label(action_str)
                mapped = _VNF_LLTQ_SIDEBAR_LABELS.get(jump_label)
                if mapped == "Room" and hasattr(label, "strip"):
                    for name in ("Skills", "Mood"):
                        if label.strip().lower() == name.lower():
                            return name
                if mapped:
                    return mapped
            if (label == "[unlabelled]" or label_source == "image") and "function" in action_strs:
                return "Menu"
            return None

        # The screen each page draws.  The game can leave a page's button
        # pointing at the room under another panel (the class chooser), so
        # "open" needs the page's own screen and no chooser over it.
        _VNF_LLTQ_PAGE_SCREENS = {"Skills": "stats", "Mood": "moods"}

        def _vnf_lltq_label_sidebar(per_screen):
            """Label LLtQ sidebar buttons by destination rather than current text."""
            shown = set([scr.get("_tag") for scr in per_screen])
            for scr in per_screen:
                if scr.get("_tag") != "sidebar":
                    continue
                for btn in scr.get("buttons", []):
                    btn["_category"] = "lltq_week_menu"
                    label = btn.get("label", "")
                    action_strs = btn.get("action_strs", [])
                    mapped = _vnf_lltq_sidebar_label(action_strs, label, btn.get("_label_source"))
                    if (mapped in _VNF_LLTQ_PAGE_SCREENS and not btn.get("annotation")
                            and "Jump label=room_nofade_page" in action_strs
                            and _VNF_LLTQ_PAGE_SCREENS[mapped] in shown
                            and "class_chooser" not in shown):
                        btn["annotation"] = _VNF_LLTQ_OPEN_PAGE_NOTE
                    if not mapped or label == mapped:
                        continue
                    btn["original_label"] = label
                    btn["label"] = mapped
                    btn["_label_source"] = "adapter"
            return per_screen

        def _vnf_lltq_label_class_chooser(per_screen):
            """Group class chooser buttons by period and list.

            Rows keep the game's plain name; the period-qualified name
            ("Morning category: Faith", as each list's header says) is an
            alias, since both periods offer the same names.
            """
            for scr in per_screen:
                if scr.get("_tag") != "class_chooser":
                    continue
                for btn in scr.get("buttons", []):
                    label = btn.get("label", "")
                    if label == "Done":
                        # Confirming the week's classes runs script: the day
                        # plays out before the next decision.  _story_entry says
                        # so; _wait_after_action stays for the UI rebuild.
                        btn["_wait_after_action"] = True
                        btn["_story_entry"] = True
                        # The week's classes are picked in place; Done
                        # commits them, so a rewind to a choice returns here.
                        btn["_decision_point"] = True
                        btn["_category"] = "lltq_ui"
                        note = _vnf_lltq_done_note()
                        if note and not btn.get("annotation"):
                            btn["annotation"] = note
                        continue
                    if not label:
                        continue
                    context = _vnf_lltq_class_choice_context(
                        btn.get("action_strs", []))
                    if not context:
                        continue
                    prefix, category, field, value = context
                    btn["_category"] = category
                    # The game marks the pick selected; where it does not,
                    # the store's current value does.  Act replies name the
                    # selected row of a closed list.
                    if (btn.get("is_selected") is not True
                            and _vnf_lltq_class_choice_is_active(field, label, value)):
                        btn["is_selected"] = True
                    if label.startswith(prefix + ": "):
                        continue
                    # The game's own description repeats the row
                    # ("morning: Faith" beside "Faith" under MORNING CATEGORIES).
                    repeat = "{}: {}".format(prefix.split()[0], label).lower()
                    for key in ("description", "tooltip", "group_description"):
                        text = btn.get(key)
                        if hasattr(text, "strip") and text.strip().lower() == repeat:
                            btn.pop(key)
                    btn["original_label"] = "{}: {}".format(prefix, label)
            return per_screen

        _VNF_LLTQ_CLASS_LISTS = (
            ("lltq_morning_groups", "MORNING CATEGORIES", "Morning category"),
            ("lltq_morning_classes", "MORNING CLASSES", "Morning"),
            ("lltq_evening_groups", "EVENING CATEGORIES", "Evening category"),
            ("lltq_evening_classes", "EVENING CLASSES", "Evening"),
        )

        _VNF_LLTQ_TUTORIAL_CHOICES = set([
            "Tell me more",
            "I've played this before",
        ])

        def _vnf_lltq_current_week():
            week = getattr(renpy.store, "weeknum_shown", None)
            if isinstance(week, (int, float)) and week >= 1:
                return week
            week = getattr(renpy.store, "week", None)
            try:
                if float(week) >= 1:
                    return week
            except Exception:
                pass
            weeknum = getattr(renpy.store, "weeknum", None)
            if isinstance(weeknum, (int, float)):
                return weeknum + 1
            return None

        def _vnf_lltq_is_late_week():
            try:
                return float(_vnf_lltq_current_week()) > 1
            except Exception:
                return False

        _VNF_LLTQ_WEEKEND_MAP_LABELS = {
            "toys": "Play with Toys",
            "sneak": "Sneak Out",
            "garden": "Walk in the Gardens",
            "court": "Attend Court",
            "treasury": "Visit Treasury",
            "sports": "Play Sports",
            "barracks": "Tour Barracks",
            "sabine": "Talk to Sabine",
            "father": "Talk to Father",
            "service": "Attend Service",
            "tomb": "Visit Tomb",
            "dungeons": "Visit Dungeons",
            "explore": "Explore Castle",
            "ursul": "Visit Julianna of Ursul",
            "charlotte": "Visit Charlotte, Lady Merva",
        }

        def _vnf_lltq_weekend_label(name, label):
            """One activity's name with the mood effects the game shows now.

            The effects depend on the current mood, so they are only ever
            read from the drawn label. A label without any gets the name.
            """
            import re
            effects = re.findall(r"([+-]\d+)\s*([A-Za-z]+)", label)
            if effects:
                return "{} ({})".format(name, ", ".join(" ".join(effect) for effect in effects))
            if "no effect" in label.lower():
                return name + " (No Effect)"
            if "???" in label or "unknown effect" in label:
                return name + " (unknown effect)"
            return name

        def _vnf_lltq_partial_value(action_strs):
            for action_str in action_strs:
                if not action_str.startswith("Partial value="):
                    continue
                return action_str.split("=", 1)[1].strip()
            return None

        def _vnf_lltq_annotate_weekend_rows(rows):
            """Label one list of weekend map rows (screen buttons or actions).

            Each activity keeps the mood effects the game shows and is the weekend's
            decision: a rewind to a choice returns to this map. The tooltip
            and Mood toggles beside it are options. Returns whether the list
            had map activities.
            """
            has_map_actions = False
            for row in rows:
                value = _vnf_lltq_partial_value(row.get("action_strs", []))
                name = _VNF_LLTQ_WEEKEND_MAP_LABELS.get(value)
                if not name:
                    continue
                has_map_actions = True
                row["_category"] = "castle"
                row["_decision_point"] = True
                label = row.get("label") or ""
                mapped = _vnf_lltq_weekend_label(name, label)
                if label != mapped:
                    row["original_label"] = label
                    row["label"] = mapped
            if has_map_actions:
                for row in rows:
                    if row.get("label", "") in ("Hide Tooltips", "Show Tooltips", "Mood"):
                        row["_category"] = "options"
            return has_map_actions

        def _vnf_lltq_label_weekend_map(per_screen):
            """Expose LLtQ weekend map mood effects from stable action values."""
            for scr in per_screen:
                _vnf_lltq_annotate_weekend_rows(scr.get("buttons", []))
            return per_screen

        def _vnf_lltq_is_weekend_map(rows):
            """Whether the published decision rows are the weekend map.

            The map's activities are drawn one interaction before the
            weekend question (seen ~1.5 s apart in a run's bridge log).
            """
            return any(_vnf_lltq_partial_value(row.get("action_strs", [])) in _VNF_LLTQ_WEEKEND_MAP_LABELS
                       for row in rows)

        def _vnf_lltq_label_weekend_map_actions(actions, context):
            """Relabel fallback focus-list map actions after action collection."""
            _vnf_lltq_annotate_weekend_rows(actions)
            return actions

        _VNF_LLTQ_OUTFIT_LABELS = set(["outfit_page", "outfit_nofade_page"])

        # The last label entered, outside rollback.  The week menu's Outfit
        # button jumps to one of the labels above, whose menu is the outfit
        # choice; any later label ends it.
        _vnf_lltq_last_label = _VNF_NATIVE_LIST_TYPE([None])

        def _vnf_lltq_on_label(label, abnormal=False):
            _vnf_lltq_last_label[0] = label
            # The Skills and Mood pages draw bars and pictures only; say what
            # they show where the page opens.
            if label == "skills_page":
                _vnf_publish_narration("Skills screen: " + _vnf_lltq_skill_summary())
            elif label in ("mood_page", "mood_weekend_page"):
                _vnf_publish_narration(_vnf_lltq_mood_summary())

        def _vnf_lltq_label_outfit_menu(actions, context):
            """Say that picking an outfit closes the outfit menu.

            Picking an outfit wears it and returns to the week menu at once,
            so a "Done" sent after it finds nothing to click.
            """
            if _vnf_lltq_last_label[0] not in _VNF_LLTQ_OUTFIT_LABELS:
                return actions
            if "Done" not in set(context.get("choice_labels", [])):
                return actions
            for action in actions:
                if action.get("source") != "choice" or action.get("annotation"):
                    continue
                if action.get("label") == "Done":
                    action["annotation"] = "closes the outfit menu, keeping the current outfit"
                else:
                    action["annotation"] = "wears it and closes the outfit menu"
            return actions

        def _vnf_lltq_hide_help_chrome(actions, context):
            """Hide LLtQ's bare "?" help button.

            Its label tells an agent nothing, and while story runs (after a
            class scene, say) acting on it only refuses.
            """
            for action in actions:
                if action.get("source") == "button" and action.get("label") == "?":
                    action["hidden"] = True
            return actions

        def _vnf_lltq_skip_ahead_chrome(actions, context):
            """List the intro's Skip Ahead button as UI, not a story option.

            It is the game's control for skipping the introduction, so it is
            listed beside Done, unnumbered.  It is hidden once stale: when a
            real non-tutorial choice is live, or after the first week.
            """
            choice_labels = set(context.get("choice_labels", []))
            stale = _vnf_lltq_is_late_week() or (
                choice_labels and choice_labels != _VNF_LLTQ_TUTORIAL_CHOICES)
            for action in actions:
                if action.get("label") != "Skip Ahead":
                    continue
                if stale:
                    action["hidden"] = True
                    action["_suppress_pending_action"] = True
                elif action.get("source") == "button":
                    action["_category"] = "lltq_ui"
            return actions

        def _vnf_lltq_hide_stale_tutorial_choices(actions, context):
            """Hide tutorial choices once the live weekly UI is visible."""
            choice_labels = set(context.get("choice_labels", []))
            if choice_labels != _VNF_LLTQ_TUTORIAL_CHOICES:
                return actions
            live_screens = set([
                a.get("screen", "") for a in actions
                if a.get("source") == "button"
            ])
            if not live_screens.intersection(set(["sidebar", "class_chooser"])):
                return actions
            for action in actions:
                if (
                    action.get("source") == "choice"
                    and action.get("label") in _VNF_LLTQ_TUTORIAL_CHOICES
                ):
                    action["hidden"] = True
            return actions

        def _vnf_lltq_clean_value(value):
            if value in (None, "", "None"):
                return None
            return str(value)

        def _vnf_lltq_current_lesson(period):
            activity = _vnf_lltq_clean_value(getattr(
                renpy.store, "current_{}_activity".format(period), None))
            group = _vnf_lltq_clean_value(getattr(
                renpy.store, "current_{}_activity_group".format(period), None))
            if activity:
                return activity
            if group:
                return "not selected (category: {})".format(group)
            return "not selected"

        def _vnf_lltq_skill_table():
            """Yield (skillset name or None, skill name, store variable)."""
            groups = [
                "social_skills",
                "intellectual_skills",
                "physical_skills",
                "mystical_skills",
            ]
            for group_name in groups:
                group = getattr(renpy.store, group_name, None)
                for subgroup in getattr(group, "groups", []) or []:
                    subgroup_name = getattr(subgroup, "name", None)
                    for stat in getattr(subgroup, "stats", []) or []:
                        label = getattr(stat, "name", None)
                        varname = getattr(stat, "varname", None)
                        if label and varname:
                            yield (str(subgroup_name) if subgroup_name else None,
                                   str(label), str(varname))

        def _vnf_lltq_skill_values():
            """Return visible LLtQ skill values keyed by readable skill name."""
            result = {}
            for _subgroup, label, varname in _vnf_lltq_skill_table():
                value = getattr(renpy.store, varname, None)
                if isinstance(value, (int, float)):
                    result[label] = value
            return result

        # The current week's record, outside rollback: the skills as it
        # began, the class picks last seen in it ("latest") and, when the
        # week before was seen here too, the picks last seen in that week
        # ("picks").  The week number moves on after the weekend, before the
        # next schedule.
        _vnf_lltq_week_start = _VNF_NATIVE_DICT_TYPE()

        def _vnf_lltq_current_picks():
            return dict(
                (period, _vnf_lltq_clean_value(getattr(
                    renpy.store, "current_{}_activity".format(period), None)))
                for period in ("morning", "evening"))

        def _vnf_lltq_note_week():
            """Return the record for the current week, starting it if new.

            Last week's picks are the ones last seen in that week, never the
            first ones seen in this week (a pick may already have changed).
            Without the week before (a load, a jump of weeks) they are unknown.
            """
            week = _vnf_lltq_current_week()
            start = _vnf_lltq_week_start
            if week is None:
                return start
            if start.get("week") != week:
                previous = start.get("week")
                try:
                    follows = previous is not None and float(week) == float(previous) + 1
                except Exception:
                    follows = False
                last_week = start.get("latest") if follows else None
                start.clear()
                start["week"] = week
                start["skills"] = _vnf_lltq_skill_values()
                # Read with the skills: the worn outfit's boost is in them.
                start["outfit"] = _vnf_lltq_clean_value(getattr(renpy.store, "current_outfit", None))
                if last_week is not None:
                    start["picks"] = last_week
            start["latest"] = _vnf_lltq_current_picks()
            return start

        _VNF_LLTQ_TIMELINE_EVENTS = set(["game_started", "game_resumed", "left_to_title"])

        def _vnf_lltq_forget_timeline(event):
            """A new game, load, rollback or return to the title ends what
            the adapter saw: the week record and the last label entered."""
            if event.get("type") in _VNF_LLTQ_TIMELINE_EVENTS:
                _vnf_lltq_week_start.clear()
                _vnf_lltq_last_label[0] = None
                _vnf_lltq_layer_text_seen.clear()

        # Skill checks and mood changes, and the defeat page, are text the
        # game shows on the master layer, under tags bubble<N> and epitext,
        # inside a window or box: the shim reads only bare layer text, so
        # players saw them and agents did not.
        # (tag, text) published for an occurrence still on the layer. A pair
        # leaves once a tick passes without it, so a later showing publishes
        # again; a hide animation keeps the same pair.
        _vnf_lltq_layer_text_seen = _VNF_NATIVE_SET_TYPE()
        import re as _vnf_lltq_re

        def _vnf_lltq_text_in(node):
            """Every native Text string under a shown displayable, in order.

            Depth-first in display order. A container keeps its last child in
            both children and child, so child is read only when children is
            empty; reading both repeated and reordered a page's lines.
            """
            # Only skip ancestors. A shared child can appear again in a
            # later row, and both occurrences belong to the page.
            pending, ancestors, texts = [(node, False)], set(), []
            while pending:
                node, leaving = pending.pop()
                if leaving:
                    ancestors.remove(id(node))
                    continue
                if id(node) in ancestors:
                    continue
                if type(node).__name__ == "Text":
                    # The engine keeps its pieces in a (revertable) list.
                    pieces = node.text if _vnf_is_sequence(node.text) else [node.text]
                    text = u"".join(_vnf_text(piece) for piece in pieces if piece is not None)
                    text = _vnf_lltq_re.sub(r"\{[^{}]*\}", u"", text).strip()
                    if text:
                        texts.append(text)
                    continue
                children = getattr(node, "children", None)
                if not (_vnf_is_sequence(children) and children):
                    children = [getattr(node, "child", None)]
                ancestors.add(id(node))
                pending.append((node, True))
                for child in reversed(children):
                    if child is not None:
                        pending.append((child, False))
            return u"\n".join(texts)

        def _vnf_lltq_publish_layer_text():
            try:
                entries = renpy.game.context().scene_lists.layers.get("master") or []
            except Exception:
                return
            active = set()
            for entry in list(entries):
                # A hiding bubble keeps its text under "hide$bubble<N>".
                tag = (entry.tag or "").split("$")[-1]
                bubble = tag.startswith("bubble") and tag[6:].isdigit()
                if not bubble and tag != "epitext":
                    continue
                text = _vnf_lltq_text_in(entry.displayable)
                if not text:
                    continue
                active.add((tag, text))
                if (tag, text) in _vnf_lltq_layer_text_seen:
                    continue
                # Seen only once the narration queue took it: a refused
                # publish is tried again next tick while it is still shown.
                if _vnf_publish_narration(u"[{}]".format(text) if bubble else text):
                    _vnf_lltq_layer_text_seen.add((tag, text))
            _vnf_lltq_layer_text_seen.intersection_update(active)

        def _vnf_lltq_subgroups():
            """Yield (skill group name, store variable of its bonus)."""
            for group_name in ("social_skills", "intellectual_skills",
                               "physical_skills", "mystical_skills"):
                group = getattr(renpy.store, group_name, None)
                for subgroup in getattr(group, "groups", []) or []:
                    name = getattr(subgroup, "name", None)
                    varname = getattr(subgroup, "varname", None)
                    if name and varname:
                        yield str(name), str(varname)

        def _vnf_lltq_outfit_groups(outfit):
            """The skill groups an outfit boosts, from the game's own table."""
            if not outfit:
                return []  # No outfit worn boosts nothing, whatever the table leaves unset.
            table = getattr(renpy.store, "outfit_for_statgroup", None) or {}
            try:
                return [str(group) for group, name in table.items()
                        if _vnf_lltq_clean_value(name) == outfit]
            except Exception:
                return []

        # What wearing an outfit adds to each skill in the groups it boosts,
        # as the game applies it when the outfit is put on.
        _VNF_LLTQ_OUTFIT_BOOST = 10

        def _vnf_lltq_outfit_adjusted(before, start_outfit):
            """The week's starting skills as they would read in today's outfit.

            The worn outfit's boost is part of its skills' values, so a change
            of outfit moves them with nothing learnt. The starting values move
            by the boost the current outfit adds and the starting one did not.
            """
            outfit = _vnf_lltq_clean_value(getattr(renpy.store, "current_outfit", None))
            if outfit == start_outfit:
                return before
            worn = set(_vnf_lltq_outfit_groups(outfit))
            was = set(_vnf_lltq_outfit_groups(start_outfit))
            adjusted = dict(before)
            for subgroup, label, _varname in _vnf_lltq_skill_table():
                old = adjusted.get(label)
                if isinstance(old, (int, float)):
                    adjusted[label] = old + _VNF_LLTQ_OUTFIT_BOOST * (
                        (subgroup in worn) - (subgroup in was))
            return adjusted

        def _vnf_lltq_week_skill_changes(skills):
            """Say which skills moved since this week began ("Poison 0->10")."""
            record = _vnf_lltq_note_week()
            before = _vnf_lltq_outfit_adjusted(record.get("skills") or {}, record.get("outfit"))
            changes = []
            for name, value in skills.items():
                old = before.get(name)
                if old is None:
                    continue
                old_text = _vnf_lltq_format_skill_value(old)
                new_text = _vnf_lltq_format_skill_value(value)
                if old_text != new_text:
                    changes.append((value - old, name, old_text, new_text))
            changes.sort(key=lambda item: (-item[0], item[1]))
            return ", ".join([
                "{} {}->{}".format(name, old_text, new_text)
                for _gain, name, old_text, new_text in changes
            ])

        def _vnf_lltq_done_note():
            """Say what Done keeps.

            With last week known: the classes still selected from it.
            Without: only the current picks, with no claim about last week.
            """
            start = _vnf_lltq_note_week()
            current = start.get("latest") or _vnf_lltq_current_picks()
            picks = start.get("picks")
            named = []
            for period in ("morning", "evening"):
                pick = current.get(period)
                if pick and (picks is None or picks.get(period) == pick):
                    named.append("{}: {}".format(period.capitalize(), pick))
            if not named:
                return None
            if picks is None:
                return "keeps " + ", ".join(named)
            return "keeps last week's " + ", ".join(named)

        def _vnf_lltq_name_skill_bars(rows):
            """Name a Skills screen bar after the skill whose store variable feeds it.

            Only a bar on the Skills screen (stats) whose value provider reads
            the store itself is renamed (grouped under its skillset): a
            VariableValue, or a FieldValue the shim says is on the store.  A
            screen variable or another object's field of the same name keeps
            the name the shim gave it.
            """
            skills = None
            for row in rows:
                if row.get("kind") != "bar":
                    continue
                locator = row.get("_locator") or {}
                if (locator.get("screen") or row.get("screen")) != "stats":
                    continue
                source = locator.get("value_source") or {}
                if source.get("type") == "VariableValue":
                    varname = source.get("variable")
                elif source.get("type") == "FieldValue" and source.get("owner") == "store":
                    varname = source.get("field")
                else:
                    continue
                if not varname:
                    continue
                if skills is None:
                    skills = dict((var, (subgroup, label))
                                  for subgroup, label, var in _vnf_lltq_skill_table())
                entry = skills.get(varname)
                if not entry:
                    continue
                row["label"] = entry[1]
                if entry[0]:
                    row["group_description"] = entry[0]
            return rows

        def _vnf_lltq_format_skill_value(value):
            if isinstance(value, int):
                return str(value)
            if isinstance(value, float):
                if abs(value - round(value)) < 0.0001:
                    return str(int(round(value)))
                return "{:.1f}".format(value)
            return str(value)

        def _vnf_lltq_state_stats():
            """Build a compact LLtQ state header from runtime store variables."""
            week = _vnf_lltq_current_week()
            mood = _vnf_lltq_clean_value(getattr(renpy.store, "mood", None))
            morning = _vnf_lltq_current_lesson("morning")
            evening = _vnf_lltq_current_lesson("evening")
            skills = _vnf_lltq_skill_values()
            trained = {
                name: value for name, value in skills.items()
                if isinstance(value, (int, float)) and value
            }
            top_skills = sorted(
                trained.items(), key=lambda item: (-item[1], item[0]))[:5]
            stats = {
                "week": week,
                "mood": mood,
                "morning": morning,
                "evening": evening,
                # Skills above zero, not classes taken: a class in a skill
                # that already has points adds nothing here.
                "skills_above_zero": len(trained),
            }
            # The worn outfit's boost is in its skills' values.
            boosts = _vnf_lltq_outfit_groups(_vnf_lltq_clean_value(
                getattr(renpy.store, "current_outfit", None)))
            if boosts:
                stats["outfit_boosts"] = ", ".join(sorted(boosts))
            if top_skills:
                stats["top_skills"] = ", ".join([
                    "{} {}".format(name, _vnf_lltq_format_skill_value(value))
                    for name, value in top_skills
                ])
            # Every skill that moved, not only the top five.
            changes = _vnf_lltq_week_skill_changes(skills)
            if changes:
                stats["skills_this_week"] = changes
            summary = (
                "Week {week} | Mood: {mood} | Morning: {morning} | "
                "Evening: {evening}"
            ).format(
                week=week if week is not None else "?",
                mood=mood or "unknown",
                morning=morning,
                evening=evening,
            )
            if boosts:
                summary += " | Outfit boosts: " + stats["outfit_boosts"]
            if top_skills:
                summary += " | Top skills: " + stats["top_skills"]
            if changes:
                summary += " | This week: " + changes
            stats["_summary"] = summary
            return stats

        # The skill keys the info tool's Skills block was last given.
        _vnf_lltq_info_keys = _VNF_NATIVE_LIST_TYPE()

        def _vnf_lltq_skill_stats():
            """Every skill's value as an info-only stat, keyed _skill_<variable>.

            The "_" prefix keeps them out of change notices (the summary's
            "This week" reports skill changes); info(node="STATS/Skills")
            lists the whole table in the game's skill order. The table
            exists only once the game has built it, so the block is
            registered here, when its keys change.
            """
            stats = {}
            keys = []
            labels = {}
            # Each skill group's current bonus (the mood's effect on its
            # classes), as the Skills screen shows it next to the group.
            for name, varname in _vnf_lltq_subgroups():
                value = getattr(renpy.store, varname, None)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                key = "_groupbonus_" + varname
                stats[key] = round(value, 2) if isinstance(value, float) else value
                if key not in labels:
                    keys.append(key)
                    labels[key] = name + " bonus"
            for _subgroup, label, varname in _vnf_lltq_skill_table():
                value = getattr(renpy.store, varname, None)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                key = "_skill_" + varname
                stats[key] = value
                if key not in labels:
                    keys.append(key)
                    labels[key] = label
            if keys and keys != list(_vnf_lltq_info_keys):
                # Closed: info() shows a count line for the ~36 skills;
                # info(node="STATS/Skills") lists them.
                if _vnf_register_info_block("lltq_skills", "Skills", parent="STATS",
                                            keys=keys, labels=labels, collapse="closed"):
                    _vnf_lltq_info_keys[:] = keys
            return stats

        _vnf_lltq_base_get_inventory_stats = _vnf_get_inventory_stats

        def _vnf_get_inventory_stats():
            if getattr(renpy.store, "main_menu", False):
                return [], {}
            inventory, stats = _vnf_lltq_base_get_inventory_stats()
            if not _vnf_is_mapping(stats):
                stats = {}
            stats.update(_vnf_lltq_state_stats())
            stats.update(_vnf_lltq_skill_stats())
            return inventory, stats

        def _vnf_lltq_progress():
            if getattr(renpy.store, "main_menu", False):
                return {"phase": "title"}  # No run: the store holds the last one's values.
            stats = _vnf_lltq_state_stats()
            return {
                "phase": "week_{}".format(stats.get("week") or "?"),
                "stats": stats,
            }

        def _vnf_lltq_skill_summary(limit=None):
            trained = [
                (name, value) for name, value in _vnf_lltq_skill_values().items()
                if isinstance(value, (int, float)) and value
            ]
            trained = sorted(trained, key=lambda item: (-item[1], item[0]))
            if limit:
                trained = trained[:limit]
            if not trained:
                return "No trained skills yet."
            return ", ".join([
                "{} {}".format(name, _vnf_lltq_format_skill_value(value))
                for name, value in trained
            ])

        _VNF_LLTQ_MOOD_AXES = (
            ("Willful/Yielding", "willful"),
            ("Cheerful/Depressed", "cheerfulness"),
            ("Angry/Afraid", "anger"),
            ("Pressured/Lonely", "crowded"),
        )

        def _vnf_lltq_mood_summary():
            mood = _vnf_lltq_clean_value(getattr(
                renpy.store, "mood", None)) or "unknown"
            parts = ["Mood screen: current mood is " + mood]
            axes = []
            for axis, varname in _VNF_LLTQ_MOOD_AXES:
                value = getattr(renpy.store, varname, None)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    axes.append("{} {}".format(axis, _vnf_lltq_format_skill_value(value)))
            if axes:
                parts.append("axes (positive leans to the first word): " + ", ".join(axes))
            bonuses = getattr(renpy.store, "mood_bonuses", {}) or {}
            penalties = getattr(renpy.store, "mood_penalties", {}) or {}
            bonus = bonuses.get(mood) or ()
            penalty = penalties.get(mood) or ()
            if bonus:
                parts.append("bonuses: " + ", ".join([str(item) for item in bonus]))
            if penalty:
                parts.append("penalties: " + ", ".join([str(item) for item in penalty]))
            return "; ".join(parts)

        def _vnf_lltq_original_label_aliases(interactions):
            for interaction in interactions:
                original = interaction.get("original_label")
                if not original:
                    continue
                aliases = interaction.setdefault("aliases", [])
                if original not in aliases:
                    aliases.append(original)
            return interactions

        _vnf_add_screen_transform(_vnf_lltq_label_sidebar, priority=9)
        _vnf_add_screen_transform(_vnf_lltq_label_class_chooser, priority=10)
        _vnf_add_screen_transform(_vnf_lltq_label_weekend_map, priority=11)
        # Closed in every reply that shows the screen: one line with the count
        # and the pick, unless the list changed since the reader last saw it.
        # sections(show=NAME) lists one once; sections(open=NAME) keeps it open.
        for _vnf_lltq_name, _vnf_lltq_header, _vnf_lltq_prefix in _VNF_LLTQ_CLASS_LISTS:
            _vnf_register_button_category(
                _vnf_lltq_name,
                '{} (act "{}: <name>")'.format(_vnf_lltq_header, _vnf_lltq_prefix),
                compact=True, collapse="closed")
        _vnf_register_button_category("lltq_ui", "UI", compact=True)
        _vnf_register_button_category("lltq_week_menu", "WEEK MENU", compact=True)
        _vnf_register_button_category("castle", "CASTLE")
        _vnf_register_button_category("options", "OPTIONS")
        _vnf_register_info_block("STATS", "STATS", labels={
            "week": "Week", "mood": "Mood", "morning": "Morning class", "evening": "Evening class",
            "skills_above_zero": "Skills above zero", "top_skills": "Top skills",
            "skills_this_week": "This week"})
        _vnf_add_alias_provider(_vnf_lltq_original_label_aliases, priority=50)
        _vnf_add_action_transform(_vnf_lltq_label_weekend_map_actions, priority=20)
        # Act and wait replies on the weekend map read on for its question
        # (up to 3 s) instead of showing the activities without it.
        _vnf_expect_text_after(_vnf_lltq_is_weekend_map, 3)
        _vnf_add_action_transform(_vnf_lltq_label_outfit_menu, priority=21)
        _vnf_register_label_callback(_vnf_lltq_on_label)
        _vnf_add_action_transform(_vnf_lltq_hide_help_chrome, priority=24)
        _vnf_add_action_transform(_vnf_lltq_skip_ahead_chrome, priority=24)
        _vnf_add_action_transform(_vnf_lltq_hide_stale_tutorial_choices, priority=25)
        _vnf_add_progress_checker(_vnf_lltq_progress)
        _vnf_add_event_hook(_vnf_lltq_forget_timeline)
        _vnf_register_periodic(_vnf_lltq_publish_layer_text, 0.1)
        # Older shims of the same API revision lack this hook; the bars then
        # keep the names the shim gives them.
        _vnf_lltq_add_input_transform = globals().get("_vnf_add_input_control_transform")
        if _vnf_lltq_add_input_transform is not None:
            _vnf_lltq_add_input_transform(_vnf_lltq_name_skill_bars)
