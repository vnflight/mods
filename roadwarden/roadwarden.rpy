################################################################################
## Inventory/Stats Override for LLM Player - Roadwarden
##
## Overrides _vnf_get_inventory_stats() from vnflight.rpy to expose this
## game's player-visible state: inventory items, character stats (vitality,
## mana, food, armor, appearance, cleanliness), class, religion, goal,
## location, coins, and day/time.
##
## Hidden internal state (quest flags, NPC relationships, area unlocks,
## internal counters) is exposed separately via _rw_hidden_stats() in
## roadwarden_progress.rpy.
##
## This runs at init -989 so it executes AFTER vnflight.rpy's default
## definition at init -990, replacing it.
################################################################################

init -989 python:

    if globals().get("_vnf_require_shim_api", lambda *args: False)(1, "Roadwarden"):

        # The quick menu's own timers (0.5 s, one repeating) never end or
        # change a decision: with them running, dialogue menus stay put and
        # accept acts. Holding them only froze the sidebar and made every
        # screen report a countdown with a "Let the time run out" control.
        # Older API-1 shims lack the exemption registry; skip it there
        # rather than fail the adapter at init.
        _vnf_rw_exempt = globals().get("_vnf_exempt_screen_timers")
        if _vnf_rw_exempt is not None:
            _vnf_rw_exempt("quick_menu",
                "Roadwarden's quick-menu timers refresh the sidebar, not decisions")
            # The notification popup's one-shot 4.5 s timer only hides the popup.
            _vnf_rw_exempt("notify",
                "Roadwarden's notification popup timer only hides the popup")
            # The achievements screen's one-shot 0.5 s timer grants and syncs
            # an achievement (arriving at The Pier grants "Sea"). Released
            # live, it only published the unlock: the question, choices and
            # stats were unchanged. Held, it offered "Let the time run out"
            # beside the game's choices as if waiting were a decision.
            _vnf_rw_exempt("achievements",
                "Roadwarden's achievement popup timer only grants the achievement")

        # -- Roadwarden screen transform: label attitude buttons --
        def _vnf_roadwarden_label_attitudes(per_screen):
            """Relabel attitude imagebuttons with ``[attitude: value]``.

            Roadwarden's attitude system uses imagebuttons that set
            ``field=at`` to one of: friendly, playful, distanced,
            intimidating, vulnerable.  The scraper auto-labels them
            ``[value]`` from the action; this transform prefixes with
            ``attitude:`` so they're distinguishable from class actions.
            """
            _att = {"friendly", "playful", "distanced",
                    "intimidating", "vulnerable"}
            _att_upper = {a.upper() for a in _att}
            for scr in per_screen:
                for btn in scr.get("buttons", []):
                    for s in btn.get("action_strs", []):
                        if "field=at " in s and "value=" in s:
                            val = s.split("value=", 1)[1].split()[0]
                            if val in _att:
                                btn["original_label"] = btn.get("label", "")
                                btn["label"] = "[attitude: {}]".format(val)
                            break
                # Clean up ability/attitude description texts that leak
                # from the UI (e.g. "PLAYFUL\nUse a joke or a witty comment."
                # or "KNOWLEDGE\nYour education could be of use here.").
                _class_upper = {"FORCE", "SPELL", "KNOWLEDGE"}
                if scr.get("texts"):
                    _cleaned = []
                    for t in scr["texts"]:
                        _first = t.split("\n", 1)[0].strip()
                        if _first in _att_upper:
                            # Attitude descriptions: drop entirely
                            # (redundant with [attitude: X] buttons).
                            continue
                        if _first in _class_upper:
                            # Class ability descriptions: reformat as
                            # tagged hint (e.g. "[knowledge] desc...").
                            _rest = t.split("\n", 1)[1].strip() if "\n" in t else ""
                            if _rest:
                                _cleaned.append("[{}] {}".format(
                                    _first.lower(), _rest))
                            continue
                        _cleaned.append(t)
                    scr["texts"] = _cleaned
            return per_screen

        _vnf_add_screen_transform(_vnf_roadwarden_label_attitudes, priority=8)

        # -- Roadwarden menu augmenter: tag choices by inline image type --
        _VNF_RW_CHOICE_IMAGE_TAGS = {
            "d6": "[chance]",          # dice = random chance
            "d62": "[chance]",         # dice variant
            "coin": "[cost]",          # coin = costs money
            "cointest": "[cost]",      # coin variant
            "coin3": "[cost]",
            "coinalt": "[cost]",
            "coingray": "[cost]",
            "100coins": "[cost]",
        }

        def _vnf_rw_drop_image_names(label, tags):
            """Remove the "<name>" the shim renders for each inline image.

            The tag prefix ([chance], [cost], [special]) already names the
            icon on these rows; the drawn name would repeat it.
            """
            for tag in tags or ():
                name = tag.strip().replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]
                label = label.replace(u"<" + name + u">", u"", 1)
            return label

        def _vnf_roadwarden_disable_hint_rows(ctx):
            """List "(disabled)"-suffix hint rows as disabled, not selectable.

            Roadwarden writes its hints as menu items ending in "(disabled)"
            that reach the menu as sensitive ChoiceReturns (see
            _vnf_rw_drawn_hints below). Each becomes a disabled row with no
            index, keeps its return value only for row matching, and is
            kept across scrape ticks (_keep_stale) since the screen may not
            draw it as a button. The selectable rows are renumbered 1..n.
            A hint row the engine already lists as disabled (insensitive)
            only gets _keep_stale. This was a shim rule used only by
            Roadwarden.

            Every hint row is marked _rw_hint here, once; the later
            Roadwarden steps read that mark instead of the label suffix,
            and none of them may make a marked row selectable.
            """
            _choices = ctx.get("choices") or []
            _values = ctx.get("value_map") or {}

            def _is_hint(c):
                return (not c.get("caption")
                        and (c.get("label") or u"").strip().endswith(u"(disabled)"))

            if not any(_is_hint(c) and not (c.get("disabled") and c.get("_keep_stale")
                                            and c.get("_rw_hint"))
                       for c in _choices):
                return None
            if not any(_is_hint(c) and not c.get("disabled") for c in _choices):
                # Only engine-disabled hints: no row changes number.
                for c in _choices:
                    if _is_hint(c):
                        c["_keep_stale"] = True
                        c["_rw_hint"] = True
                return ctx
            _renumber = {}
            _new_values = {}
            _next = 1
            for c in _choices:
                if c.get("caption"):
                    continue
                if c.get("disabled"):
                    if _is_hint(c):
                        c["_keep_stale"] = True
                        c["_rw_hint"] = True
                    continue
                _old = c.get("index")
                if _is_hint(c):
                    c["index"] = None
                    c["disabled"] = True
                    c["_keep_stale"] = True
                    c["_rw_hint"] = True
                    if _old in _values:
                        c["_choice_value"] = _values[_old]
                    continue
                c["index"] = _next
                if _old in _values:
                    _new_values[_next] = _values[_old]
                _renumber[_old] = _next
                _next += 1
            ctx["value_map"] = _new_values
            ctx["next_idx"] = _next
            for _field in ("pre_sets", "pre_resolve_steps"):
                _table = ctx.get(_field) or {}
                ctx[_field] = dict((_renumber[_k], _v) for _k, _v in _table.items()
                                   if _k in _renumber)
            return ctx

        # Before the dice/icon tags (20) and the stale-hint filter (22),
        # which both read these rows as disabled.
        _vnf_add_menu_augmenter(_vnf_roadwarden_disable_hint_rows, priority=10)

        def _vnf_roadwarden_augment_dice(ctx):
            """Tag choices by their inline image type (extracted from raw label).

            The shim extracts {image=X} tags from raw choice labels before
            stripping and stores them as _image_tags on the choice dict.
            """
            _filtered = []
            for c in ctx["choices"]:
                label = _vnf_rw_drop_image_names(c.get("label", ""), c.get("_image_tags"))
                _stripped = label.strip()
                # Drop the shim's disabled-placeholder sentinel — it's a
                # slot awaiting class/attitude selection with no useful
                # info for the agent.
                if _stripped in ("(disabled)", ""):
                    if c.get("is_disabled") or c.get("disabled"):
                        continue
                _filtered.append(c)
                if any(label.startswith(p) for p in ("[chance]", "[cost]", "[special]")):
                    continue
                tags = c.get("_image_tags", [])
                if tags:
                    prefix = None
                    for tag in tags:
                        base = tag.rsplit("/", 1)[-1].split(".")[0]
                        if base in _VNF_RW_CHOICE_IMAGE_TAGS:
                            prefix = _VNF_RW_CHOICE_IMAGE_TAGS[base]
                            break
                    if prefix is None:
                        prefix = "[special]"
                    c["label"] = "{} {}".format(prefix, _stripped)
                elif label != label.lstrip():
                    # Fallback: leading space from stripped image tag.
                    c["label"] = "[special] {}".format(_stripped)
            ctx["choices"] = _filtered
            return ctx

        _vnf_add_menu_augmenter(_vnf_roadwarden_augment_dice, priority=20)

        # -- Roadwarden menu augmenter: drop stale "(disabled)" hints --

        def _vnf_roadwarden_drop_stale_hints(ctx):
            """Drop "(disabled)"-suffix hints whose `if` condition has
            become False since Menu.execute.

            Roadwarden uses pattern like:
                'I'm too exhausted... (disabled)' if not pc_hp and scholar:
                    pass

            When Menu.execute captured pc_hp=0, the hint is included and
            surfaced.  After the player drinks a potion, pc_hp>0 and the
            condition is False — but the frozen ctx still shows the hint.
            Re-evaluate live and drop items whose condition no longer
            holds.

            Ren'Py stores the condition "True" for an item without an `if`
            clause, so a hint whose condition is an item argument
            ("(condition=...)") is evaluated from that argument. Such a
            condition may name a toggle (at == 'knowledge'): a hint that
            holds under one of its toggles is not stale. Whether the screen
            draws it now is for the undrawn-hint transform to decide.
            """
            raw = ctx.get("raw_ast_items") or []
            if not raw:
                return None
            # A live and a stale row can have identical labels. Match the native row.
            hint_indices = set(c["_choice_value"] for c in ctx["choices"]
                               if c.get("_rw_hint") and type(c.get("_choice_value"))
                               in (type(0), type(1 << 64)))
            if not hint_indices:
                return None
            _dead = set()
            for ri in raw:
                if ri.get("ast_index") not in hint_indices:
                    continue
                _cond = ri.get("condition")
                _toggles = ()
                if not isinstance(_cond, basestring) or _cond.strip() == "True":
                    _ik = ri.get("item_kwargs", {})
                    if _vnf_is_mapping(_ik) and isinstance(_ik.get("condition"), basestring):
                        _cond = _ik.get("condition")
                        _toggles = _vnf_roadwarden_condition_values(_cond)
                if not isinstance(_cond, basestring):
                    continue
                try:
                    _live = bool(renpy.python.py_eval(_cond))
                except Exception:
                    _live = True
                if not _live and _toggles:
                    _old_at = getattr(renpy.store, "at", 0)
                    try:
                        for _toggle in _toggles:
                            renpy.store.at = _toggle
                            try:
                                if renpy.python.py_eval(_cond):
                                    _live = True
                                    break
                            except Exception:
                                pass
                    finally:
                        renpy.store.at = _old_at
                if not _live and ri.get("ast_index") is not None:
                    _dead.add(ri["ast_index"])
            if not _dead:
                return None
            _kept = []
            for c in ctx["choices"]:
                value = c.get("_choice_value")
                if (c.get("_rw_hint") and type(value) in (type(0), type(1 << 64))
                        and value in _dead):
                    continue
                _kept.append(c)
            if len(_kept) != len(ctx["choices"]):
                ctx["choices"] = _kept
                return ctx
            return None

        _vnf_add_menu_augmenter(_vnf_roadwarden_drop_stale_hints, priority=22)

        # -- Roadwarden screen transform: tag choice buttons by icon --
        # Image tag -> label prefix mapping.
        _VNF_RW_IMAGE_TAGS = {
            "d6": "[chance]",          # dice = random chance
            "d62": "[chance]",         # dice variant
            "coin": "[cost]",          # coin = costs money
            "cointest": "[cost]",      # coin variant
            "coin3": "[cost]",
            "coinalt": "[cost]",
            "coingray": "[cost]",
            "100coins": "[cost]",
        }

        def _vnf_roadwarden_tag_dice(per_screen):
            """Tag ChoiceReturn buttons by their inline icon type.

            Uses _image_tags from the walker to distinguish dice (chance)
            from dragon bones (cost) and other icons.
            """
            for scr in per_screen:
                for btn in scr.get("buttons", []):
                    if "ChoiceReturn" not in btn.get("actions", []):
                        continue
                    label = btn.get("label", "")
                    if label.startswith("[chance]") or label.startswith("[cost]"):
                        continue
                    tags = btn.get("_image_tags", [])
                    label = _vnf_rw_drop_image_names(label, tags)
                    prefix = None
                    for tag in tags:
                        # Match by basename (tags may include path).
                        base = tag.rsplit("/", 1)[-1].split(".")[0]
                        if base in _VNF_RW_IMAGE_TAGS:
                            prefix = _VNF_RW_IMAGE_TAGS[base]
                            break
                    if prefix:
                        btn["label"] = "{} {}".format(prefix, label.strip())
                    elif btn.get("has_image"):
                        # Unknown image — tag generically.
                        btn["label"] = "[special] {}".format(label.strip())
            return per_screen

        _vnf_add_screen_transform(_vnf_roadwarden_tag_dice, priority=7)

        # -- Roadwarden screen transform: label map destination buttons --
        # Map of internal destination names to user-friendly labels.
        # The local LLM can fill in missing entries by reading the game
        # source; any destination not listed here falls back to the raw
        # internal name (e.g. "[map: southerncrossroads]").
        _VNF_ROADWARDEN_MAP_NAMES = {
            "militarycamp": "Tulia's Camp",
            "southerncrossroads": "Southern Crossroads",
            "peltnorth": "Pelt of the North",
            "ruinedvillage": "Ruined Village",
            "beholder": "The Large Tree",
            "druidcave": "The Elders' Cave",
            "howlersdell": "Howler's Dell",
            "rockslide": "A Rockslide",
            "fishinghamlet": "The Fishing Hamlet",
            "westerncrossroads": "The Western Crossroads",
            "oldpagos": "Old Pagos",
            "monastery": "The Monastery",
            "westgate": "The Gate",
            "ford": "A Ford",
            "bogentrance": "The Old Forest Garden",
            "bogcrossroads": "Bog Crossroads",
            "bogroad": "Bog Road",
            "peatfield": "The Peat Fields",
            "vines": "The Creepers",
            "whitemarshes": "White Marshes",
            "ruinedshelter": "Ruined Shelter",
            "northernroad": "The Northern Road",
            "foggylake": "Foggy Lake",
            "howlerslair": "The Lair of Howlers",
            "oldtunnel": "The Old Tunnel",
            "galerocks": "Gale Rocks",
            "beach": "The Pier",
            "dolmen": "The Dolmen",
            "fallentree": "A Fallen Tree",
            "watchtower": "The Abandoned Watchtower",
            "eudociahouse": "The Secluded Residence",
            "stonebridge": "The Old Bridge",
            "stonesign": "A Woodland Edge",
            "ghoulcave": "A Small Cave",
            "giantstatue": "The Giant",
            "mountainroad": "A Nest",
            "greenmountaintribe": "The Tribe of the Green Mountain",
            "huntercabin": "The Cabin",
            "foragingground": "Foraging Ground",
            "wanderer": "The Wanderer",
            "creeks": "Creeks",
        }

        # Area ids the name table above does not carry, because they are not
        # map destinations: the sea legs, path segments between roads, and
        # numbered/suffixed variants of a named place.  Resolved by rule rather
        # than by listing every one, so a variant we have never stood in still
        # comes out readable instead of as a raw id.
        _VNF_ROADWARDEN_EXTRA_AREA_NAMES = {
            "banditshideout": "Bandits Hideout",
            "beforebeach": "Towards the beach",
            "cairn": "Cairn",
            "griffonsroad": "Griffons Road",
            "herbalmeadow": "Herbal Meadow",
        }

        # The seven shortcut segments run their words together in the id.
        # Spell them out; an unlisted one keeps its suffix verbatim.
        _VNF_ROADWARDEN_SHORTCUT_NAMES = {
            "westernentrance": "western entrance",
            "easternentrance": "eastern entrance",
            "deepforest": "deep forest",
            "darkforest": "dark forest",
            "woodenroad": "wooden road",
            "banditshideoutroad": "bandits hideout road",
            "cairn": "cairn",
            "herbalmeadow": "herbal meadow",
        }

        def _vnf_rw_area_display(area):
            """Return a readable name for a pc_area id.

            Order: the map table, then our extras, then the shapes the game
            uses for non-destination areas -- a "sea_north<n>" crossing, a
            "shortcut-<where>" segment, a "<place>_<variant>" blockade, a
            "<place><nn>" numbered stretch.  Anything still unrecognised is
            returned verbatim: a raw id is stable, journallable and usually
            self-describing, and it keeps the gap visible instead of silent.
            """
            if not area:
                return None
            # No shim helpers here: this runs inside slices of the mod that the
            # tests exec against a bare namespace, and area ids are plain
            # identifiers on both Python 2 and 3.
            _key = area if hasattr(area, "startswith") else "%s" % (area,)
            _named = _VNF_ROADWARDEN_MAP_NAMES.get(_key)
            if _named:
                return _named
            _named = _VNF_ROADWARDEN_EXTRA_AREA_NAMES.get(_key)
            if _named:
                return _named
            if _key.startswith("sea_south"):
                return "Voyage back from High Island"
            if _key.startswith("sea_"):
                return "Voyage to High Island"
            if _key.startswith("shortcut-"):
                _raw = _key[len("shortcut-"):]
                _where = _VNF_ROADWARDEN_SHORTCUT_NAMES.get(
                    _raw, _raw.replace("-", " ").replace("_", " "))
                return "Shortcut ({})".format(_where) if _where else "Shortcut"
            # "<place>_<variant>" and "<place><nn>": fall back to the place.
            _base = _key.split("_")[0]
            _stripped = _base.rstrip("0123456789")
            for _candidate in (_base, _stripped):
                if _candidate and _candidate != _key:
                    _named = (_VNF_ROADWARDEN_MAP_NAMES.get(_candidate)
                              or _VNF_ROADWARDEN_EXTRA_AREA_NAMES.get(_candidate))
                    if _named:
                        return _named
            # "<place><suffix>" with no separator (eudociahouseinside): the
            # longest named place the id starts with.
            _prefix = ""
            for _table in (_VNF_ROADWARDEN_MAP_NAMES,
                           _VNF_ROADWARDEN_EXTRA_AREA_NAMES):
                for _place in _table:
                    if (len(_place) > len(_prefix) and len(_place) >= 4
                            and _key.startswith(_place)):
                        _prefix = _place
            if _prefix:
                return (_VNF_ROADWARDEN_MAP_NAMES.get(_prefix)
                        or _VNF_ROADWARDEN_EXTRA_AREA_NAMES.get(_prefix))
            return _key

        # Map destination IDs whose _firsttime variable prefix differs
        # from the destination ID used in SetField actions.
        _VNF_ROADWARDEN_VARPREFIX = {
            "eudociahouse": "eudocia",
            "militarycamp": "prologuemilitarycamp",
        }

        # Locations that have no _firsttime variable — treat as visited
        # whenever their _unlocked flag is set.  The prologue camp is the
        # starting area and never gets a _firsttime counter.
        _VNF_ROADWARDEN_ALWAYS_VISITED = {"militarycamp"}

        # (screen tag, place id) -> marker centre, learned from routable
        # markers; a place's marker never moves.
        _VNF_RW_PLACE_MARKER_XY = _VNF_NATIVE_DICT_TYPE()
        # place id -> last arrow-rects debug line logged there.
        _VNF_RW_ARROW_RECTS_LOGGED = _VNF_NATIVE_DICT_TYPE()

        # High Island expedition: departure-point IDs -> friendly names.
        # Mined from bridge/logs/playthrough_20260817_091448.jsonl: the only
        # non-destination gameplay button on map_display carries
        #   SetField field=world_popupnarration_name value=highislandprep
        #   SetField field=highisland_journey_startingpoint value=hamlet
        # and scrapes with the bare label "[hamlet]" (a raw Ren'Py-style
        # token, not a sentence), which made the finale departure screen
        # effectively undiscoverable.  Only "hamlet" has ever been observed;
        # unknown IDs fall through to the raw value.
        _VNF_ROADWARDEN_DEPARTURE_POINTS = {
            "hamlet": "The Fishing Hamlet",
        }

        def _vnf_rw_fmt_quarters(q, spaced=False):
            """Format a Roadwarden travel time (quarter-hours) as "3h15m"."""
            try:
                q = max(0, int(q))
            except Exception:
                return None
            _h = q // 4
            _m = (q % 4) * 15
            if _h and _m:
                return ("{}h {}m" if spaced else "{}h{:02d}m").format(_h, _m)
            if _h:
                return "{}h".format(_h)
            return "{}m".format(_m)

        def _vnf_rw_daylight_delta():
            """Signed quarters until dusk; negative values mean after dusk."""
            _wdl = getattr(renpy.store, "world_daylength", None)
            _q = getattr(renpy.store, "quarters", None)
            if _wdl is None or _q is None:
                return None
            try:
                if int(_wdl) <= 0:
                    return None
                return int(_wdl) - int(_q)
            except Exception:
                return None

        def _vnf_rw_daylight_left():
            """Nonnegative daylight available for travel, or None if unknown."""
            delta = _vnf_rw_daylight_delta()
            return None if delta is None else max(0, delta)

        def _vnf_rw_time_display():
            delta = _vnf_rw_daylight_delta()
            if delta is None:
                return None
            if delta == 0:
                return "dusk"
            return "{} {} dusk".format(
                _vnf_rw_fmt_quarters(abs(delta), spaced=True),
                "before" if delta > 0 else "after")

        # Per-location facility data extracted from map.rpy.
        # Each entry: (condition_string_or_None, short_label).
        # None = always available when the location is explored.
        _VNF_ROADWARDEN_FACILITIES = {
            "militarycamp": [
                (None, "shelter"),
            ],
            "southerncrossroads": [
                ("day >= southerncrossroads_wildplants_start "
                 "and southerncrossroads_wildplants_left", "food"),
            ],
            "peltnorth": [
                ("peltnorth_resting", "shelter"),
                ("peltnorth_resting", "rest"),
                ("iason_shop or iason_food_berries == 2", "food"),
                ("iason_shop or peltnorth_selling", "trader"),
                ("peltnorth_armorer_abouttrade", "tailor"),
                (None, "water"),
            ],
            "ruinedvillage": [
                ("ruinedvillage_part_river", "water"),
                ("ruinedvillage_part_river", "fishing"),
            ],
            "druidcave": [
                ("druidcave_cave_open", "shelter"),
            ],
            "howlersdell": [
                ("howlersdell_eryx_about_room", "shelter"),
                ("howlersdell_eryx_about_room", "rest"),
                ("howlersdell_eryx_about_shop", "food"),
                ("akakios_shop_firsttime", "trader"),
                ("howlersdell_bion_shop", "tailor"),
                ("howlersdell_mundanework_available "
                 "and not howlersdell_mundanework_blocked", "work"),
            ],
            "fishinghamlet": [
                ("fishinghamlet_areas_seen_07", "water"),
            ],
            "monastery": [
                ("monastery_sleep_unlocked", "shelter"),
            ],
            "bogentrance": [
                ("day >= 5", "food"),
            ],
            "peatfield": [
                ("thyrsus_shop", "trader"),
            ],
            "whitemarshes": [
                ("whitemarshes_rest_unlocked "
                 "and not whitemarshes_attacked", "shelter"),
                ("helvius_about_buying "
                 "and not whitemarshes_attacked", "trader"),
            ],
            "galerocks": [
                ("galerocks_fulvia_sleep", "shelter"),
                ("galerocks_porcia_firsttime", "food"),
                ("galerocks_tatius_firsttime", "trader"),
                ("galerocks_rufina_firsttime", "tailor"),
                ("galerocks_aquila_firsttime", "water"),
            ],
            "beach": [
                ("galerocks_photios_about_mundanejob", "work"),
                (None, "water"),
            ],
            "fallentree": [
                (None, "water"),
                (None, "fishing"),
            ],
            "watchtower": [
                ("watchtower_open", "shelter"),
                ("day >= watchtower_wildplants_start "
                 "and watchtower_wildplants_left", "food"),
            ],
            "eudociahouse": [
                ("eudocia_sleep_available", "shelter"),
                ("eudocia_about_selling", "trader"),
            ],
            "ghoulcave": [
                ("ghoulcave_wildplants_left", "food"),
                (None, "water"),
                (None, "fishing"),
            ],
            "greenmountaintribe": [
                ("greenmountaintribe_sleep", "shelter"),
                ("cephasgaiane_shop "
                 "and not cephasgaiane_shop_dragonhorn", "trader"),
            ],
            "foragingground": [
                ("foragingground_foraging_amount < 4", "food"),
            ],
            "wanderer": [
                (None, "water"),
                (None, "fishing"),
            ],
            "foggylake": [
                ("foggy_about_shelter", "shelter"),
                ("foggy_about_shelter", "rest"),
                ("foggy_about_trade", "food"),
                ("foggy_about_trade", "trader"),
            ],
            "creeks": [
                ("creeks_sleep_available", "shelter"),
                ("oldhava_about_trade", "food"),
                ("creeks_mundanework", "work"),
                (None, "water"),
            ],
            "northernroad": [
                (None, "fishing"),
            ],
        }

        def _vnf_get_location_facilities(loc):
            """Return list of active facility short-labels for a location."""
            entries = _VNF_ROADWARDEN_FACILITIES.get(loc)
            if not entries:
                return []
            active = []
            for cond, label in entries:
                if cond is None:
                    active.append(label)
                    continue
                try:
                    if renpy.python.py_eval(cond):
                        active.append(label)
                except Exception:
                    pass
            # Deduplicate while preserving order.
            seen = set()
            result = []
            for f in active:
                if f not in seen:
                    seen.add(f)
                    result.append(f)
            return result

        def _vnf_roadwarden_label_map_buttons(per_screen):
            """Relabel map destination buttons with their destination name.

            Roadwarden's map screens (map_display, map_onlyview) use
            unlabelled imagebuttons whose actions include
            ``SetField field=destination value=<location>`` or
            ``SetField field=travel_destination value=<location>``.
            Without this transform they show as empty or ``[unlabelled]``.

            Also cleans up map-specific UI buttons:
            - Close/dismiss buttons get a ``[close map]`` label
            - Tutorial dismiss buttons (SetField tutorial_*) are prefixed
            """
            # If map_onlyview is showing (modal, read-only), suppress any
            # lingering map_display screen's output — the game layers both
            # when transitioning, and merged texts produce duplicate map
            # headers ("Interactive..." alongside "Read-only...") that
            # confuse agents.
            _has_onlyview = any(
                s.get("_tag", "") == "map_onlyview" for s in per_screen)
            # The High Island departure popup (world_popupnarration_box)
            # opens above the travel map: the map's header and expedition
            # note then read as the popup's text.
            _has_popup = any(
                s.get("_tag", "") == "world_popupnarration_box"
                for s in per_screen)
            for scr in per_screen:
                scr_tag = scr.get("_tag", "")
                if scr_tag == "world_popupnarration_box":
                    # Its image-only close button (only Hide of the popup).
                    for btn in scr.get("buttons", []):
                        if ((btn.get("label", "") in ("", "[unlabelled]")
                                or btn.get("_label_source") == "image")
                                and btn.get("actions") == ["Hide"]):
                            btn["original_label"] = btn.get("label", "")
                            btn["label"] = "[close]"
                            btn["_label_source"] = "adapter"
                    continue
                if "map" not in scr_tag:
                    continue
                if _has_onlyview and scr_tag == "map_display":
                    # Hide stale map_display texts/buttons — map_onlyview
                    # takes precedence.
                    scr["texts"] = []
                    scr["buttons"] = []
                    continue
                # Drop static legend texts (Nighttime shelter, etc.)
                # — they're map key labels, not narrative content.
                # Replace with current location header.
                _cur_area = getattr(renpy.store, "pc_area", None)
                _cur_name = _vnf_rw_area_display(_cur_area) if _cur_area else None
                # map_onlyview is always read-only by definition.  Only
                # trust timescreen for map_display, where it actually
                # distinguishes "travel allowed" from "view only" modes.
                if scr_tag == "map_onlyview":
                    _can_travel = False
                else:
                    _can_travel = getattr(
                        renpy.store, "timescreen", None) == 1
                _header = "Current location: {}".format(
                    _cur_name) if _cur_name else "Map"
                # Row arrows are compass bearings from the "currently here"
                # marker, not the direction a road leaves in (an east road can
                # start out west); say so where the arrows are read.
                _bearing_note = ("Arrows give each place's compass bearing from your "
                                 "current position, not the road's direction.")
                if _can_travel:
                    _header = ("[Interactive travel map — pick a destination "
                               "to travel. Takes in-game time. " + _bearing_note
                               + "]\n" + _header)
                else:
                    _header = ("[Read-only map — cannot travel from here. "
                               "Close to continue. " + _bearing_note + "]\n" + _header)
                def _is_travel_notice_path(_path, _button_paths):
                    """Return True for map notice text rendered after map buttons."""
                    try:
                        _p = tuple(_path or ())
                    except Exception:
                        return False
                    if len(_p) < 3:
                        return False
                    # The travel notice is rendered as a Window/Text sibling after
                    # the map buttons. Use the text path relative to button paths
                    # instead of preserving arbitrary non-static map text.
                    _container = _p[:-2]
                    _sibling = _p[-2]
                    _max_button_sibling = None
                    for _bp in _button_paths:
                        try:
                            _bt = tuple(_bp or ())
                        except Exception:
                            continue
                        if len(_bt) <= len(_container):
                            continue
                        if _bt[:len(_container)] != _container:
                            continue
                        _bi = _bt[len(_container)]
                        if not isinstance(_bi, int):
                            continue
                        if (_max_button_sibling is None
                                or _bi > _max_button_sibling):
                            _max_button_sibling = _bi
                    return (
                        _max_button_sibling is not None
                        and isinstance(_sibling, int)
                        and _sibling > _max_button_sibling)

                _travel_notice_texts = []
                _travel_notice_paths = []
                if scr_tag == "map_display" and _can_travel:
                    # Only the map's own travel buttons (Jump, or Hide for
                    # the current location) mark where notices follow. The
                    # icon legend is a separate box whose 'Map Key' toggle is
                    # a plain button; counting it made every legend label a
                    # "notice" shown under Current location.
                    _button_paths = [
                        _btn.get("_path", ()) for _btn in scr.get("buttons", [])
                        if any(_a in ("Jump", "Hide") for _a in (_btn.get("actions") or []))
                    ]
                    _text_paths = scr.get("_text_paths", [])
                    for _ti, _raw_text in enumerate(scr.get("texts", [])):
                        _raw_text_s = str(_raw_text).strip()
                        if not _raw_text_s:
                            continue
                        _raw_path = (
                            _text_paths[_ti] if _ti < len(_text_paths) else ())
                        _raw_text_l = _raw_text_s.lower()
                        _is_notice = _is_travel_notice_path(
                            _raw_path, _button_paths)
                        # Fallback for older shim snapshots without text paths.
                        if not _is_notice and not _raw_path:
                            _is_notice = "muddy roads" in _raw_text_l
                        if _is_notice:
                            _travel_notice_texts.append(_raw_text_s)
                            _travel_notice_paths.append(_raw_path)
                if _has_popup:
                    scr["texts"] = list(_travel_notice_texts)
                    scr["_text_paths"] = list(_travel_notice_paths)
                else:
                    scr["texts"] = [_header] + _travel_notice_texts
                    scr["_text_paths"] = [()] + _travel_notice_paths
                scr["_text_sections"] = [0] * len(scr["texts"])

                # Build focus_list coordinate lookup for this screen.
                # Maps destination ID -> (x, y) from rendered button
                # positions, used for compass direction calculation.
                _dest_coords = {}
                _cur_loc_xy = None
                _named_xy = None
                _hide_only_xy = []

                def _is_place_name(_line):
                    """A place name has no end punctuation and its longer
                    words are all capitalized ("Pelt of the North");
                    notices ("It’d be too late to explore") are not."""
                    return bool(_line) and _line[-1:] not in ".!?,:;" and all(
                        len(_w) <= 3 or _w[:1].isupper() for _w in _line.split())

                def _tip_text(_value):
                    """Tooltip text with ’ read as ' (the game writes
                    "Howler’s Dell"; our names use "Howler's Dell")."""
                    try:
                        if not hasattr(_value, "replace"):
                            _value = u"%s" % (_value,)
                        return _value.replace(u"’", u"'")
                    except Exception:
                        return u""

                _cur_key = _tip_text(_cur_name) if _cur_name else u""
                # Marker positions are static per place: a locked place's
                # marker keeps the spot it had while routable. Learn them
                # from routable markers to tie a locked marker's notice to
                # its place.
                _place_xy = globals().get("_VNF_RW_PLACE_MARKER_XY")
                if _place_xy is None:
                    _place_xy = {}
                _widget_xy = []
                # Marker centre -> focus rect, for the arrow debug line below.
                _rect_at = {}
                try:
                    for _f in renpy.display.focus.focus_list:
                        if _f.x is None:
                            continue
                        _fscr = _vnf_get_focus_screen_name(_f)
                        if _fscr != scr_tag:
                            continue
                        _widget_xy.append((_f.widget, (_f.x + _f.w // 2, _f.y + _f.h // 2)))
                        _rect_at[(_f.x + _f.w // 2, _f.y + _f.h // 2)] = (_f.x, _f.y, _f.w, _f.h)
                        _fa = getattr(_f.widget, "action", None)
                        if _fa is None:
                            continue
                        _fa_list = (_fa if _vnf_is_sequence(_fa)
                                    else [_fa])
                        # Current location: the Hide-only marker whose
                        # tooltip says "You’re currently here.", else
                        # the one naming the current area. Player marker
                        # uses Hide (closes map on click); locked places
                        # use NullAction, but a locked place's notice
                        # marker ("It’d be too late to explore") is
                        # Hide-only too and never counts as ours.
                        if (len(_fa_list) == 1
                                and _fa_list[0].__class__.__name__ == "Hide"):
                            _mxy = (_f.x + _f.w // 2, _f.y + _f.h // 2)
                            _hov = getattr(_f.widget, "hovered", None)
                            _hov_list = (_hov if _vnf_is_sequence(_hov) else
                                [_hov] if _hov else [])
                            _tips = [_tip_text(getattr(_ha, "value", u""))
                                     for _ha in _hov_list]
                            _tips = [_t for _t in _tips if _t.strip()]
                            if any(u"currently here" in _t for _t in _tips):
                                if _cur_loc_xy is None:
                                    _cur_loc_xy = _mxy
                            elif _cur_key and any(_cur_key in _t for _t in _tips):
                                if _named_xy is None:
                                    _named_xy = _mxy
                            elif _tips and _is_place_name(
                                    _tips[0].strip().split(u"\n", 1)[0].strip()):
                                _hide_only_xy.append(_mxy)
                        for _a in _fa_list:
                            if _a.__class__.__name__ == "SetField":
                                _fld = getattr(_a, "field", "")
                                if _fld in ("travel_destination",
                                             "destination"):
                                    _val = getattr(_a, "value", "")
                                    _dest_coords[_val] = (
                                        _f.x + _f.w // 2,
                                        _f.y + _f.h // 2)
                                    _place_xy[(scr_tag, _val)] = _dest_coords[_val]
                except Exception:
                    pass

                def _arrow_to(_dxy, _min=3):
                    """Compass arrow from our marker to *_dxy*, or ""."""
                    if not (_cur_loc_xy and _dxy):
                        return ""
                    _dx = _dxy[0] - _cur_loc_xy[0]
                    _dy = _cur_loc_xy[1] - _dxy[1]  # Y inverted
                    # Only a marker on top of ours goes without a
                    # direction; near places still get one.
                    if abs(_dx) <= _min and abs(_dy) <= _min:
                        return ""
                    if abs(_dy) > abs(_dx) * 2:
                        return "↑" if _dy > 0 else "↓"
                    if abs(_dx) > abs(_dy) * 2:
                        return "←" if _dx < 0 else "→"
                    if _dy > 0:
                        return "↖" if _dx < 0 else "↗"
                    return "↙" if _dx < 0 else "↘"

                # The tooltip can name the place differently ("The Ruins" for
                # the Ruined Village); the player marker is still the map's
                # one place-named Hide-only button.
                if _cur_loc_xy is None:
                    _cur_loc_xy = _named_xy
                if _cur_loc_xy is None and len(_hide_only_xy) == 1:
                    _cur_loc_xy = _hide_only_xy[0]
                # No player marker (a crossing like the Bog Crossroads): no
                # arrows. Anchoring on the nearest destination gave every
                # arrow from the wrong spot and that destination none
                # (seen at Howler's Dell).

                _notice_btns = []
                # Entry -> (arrow, marker xy), for the bearings below.
                _entry_marks = []
                for btn in scr.get("buttons", []):
                    lbl = btn.get("label", "")
                    acts_strs = btn.get("action_strs", [])
                    acts = btn.get("actions", [])

                    # High Island expedition: crew-gathering / departure
                    # button.  It is NOT a travel destination (it opens
                    # world_popupnarration_box with the crew roster), and
                    # the game renders it as the bare token "[hamlet]" in
                    # the map's nav strip, which reads as noise.  Relabel it
                    # in the game's own diction: "Once I'm ready, I need to
                    # go to my boat in the early morning hours.  From there,
                    # I'll gather my crew and we'll leave in the evening."
                    # The button only exists once the expedition is
                    # unlocked (absent on days 1-13 of the logged run,
                    # present from day 34), so annotating whenever it is
                    # scraped is already gated on its own availability.
                    if any("field=world_popupnarration_name "
                           "value=highislandprep" in s for s in acts_strs):
                        _dep_id = None
                        for s in acts_strs:
                            if ("field=highisland_journey_startingpoint "
                                    "value=" in s):
                                _dep_id = s.split("value=", 1)[1].split()[0]
                                break
                        _dep_name = _VNF_ROADWARDEN_DEPARTURE_POINTS.get(
                            _dep_id, _dep_id or "your boat")
                        btn["original_label"] = lbl
                        btn["label"] = (
                            "[depart: {}] set sail for the High Island — "
                            "be at the boat in the early morning hours to "
                            "gather your crew (or go alone); "
                            "you leave in the evening".format(_dep_name))
                        btn["_category"] = "map"
                        # Sort ahead of every travel destination: this is
                        # the finale gate and was found by trial and error.
                        btn["_sort_dist"] = -1
                        continue

                    # Destination buttons: unlabelled or raw internal name.
                    _dest_fields = ("field=destination ", "field=travel_destination ")
                    _found_dest = False
                    for s in acts_strs:
                        if not any(df in s for df in _dest_fields):
                            continue
                        if "value=" not in s:
                            continue
                        raw = s.split("value=", 1)[1].split()[0]
                        friendly = _VNF_ROADWARDEN_MAP_NAMES.get(raw, raw)
                        # Check if destination has been visited.
                        # _firsttime >= 1 means physically visited (game
                        # uses 1 for first visit, 2+ for repeat visits).
                        _var_pfx = _VNF_ROADWARDEN_VARPREFIX.get(raw, raw)
                        _ft = getattr(
                            renpy.store, _var_pfx + "_firsttime", None)
                        _explored = (_ft is not None and _ft >= 1) or raw in _VNF_ROADWARDEN_ALWAYS_VISITED
                        # Travel time from to<dest> variable (in quarters).
                        _dist = getattr(renpy.store, "to" + raw, None)
                        _dist_q = int(_dist) if (_dist is not None
                            and isinstance(_dist, (int, float))) else None
                        if _dist_q is not None:
                            _hrs = _dist_q // 4
                            _mins = (_dist_q % 4) * 15
                            _time_str = "{}h{:02d}m".format(
                                _hrs, _mins) if _hrs else "{}m".format(_mins)
                        else:
                            _time_str = None
                        # Compass direction from focus_list coordinates.
                        _arrow = _arrow_to(_dest_coords.get(raw))
                        if _arrow:
                            _entry_marks.append(
                                (btn, _arrow, _dest_coords.get(raw)))
                        # Build label.
                        _prefix = "{} ".format(_arrow) if _arrow else ""
                        if _explored:
                            _facs = _vnf_get_location_facilities(raw)
                            _parts = []
                            if _time_str:
                                _parts.append(_time_str)
                            _parts.extend(_facs)
                            _suffix = (
                                " \u2014 " + ", ".join(_parts)
                                if _parts else "")
                            btn["label"] = "{}[map: {}{}]".format(
                                _prefix, friendly, _suffix)
                        else:
                            # Not yet visited: hide name and facilities
                            # (matches user experience — just an arrow).
                            if _time_str:
                                btn["label"] = "{}[map: unexplored \u2014 {}]".format(
                                    _prefix, _time_str)
                            else:
                                btn["label"] = "{}[map: unexplored]".format(
                                    _prefix)
                        btn["original_label"] = lbl
                        btn["_sort_dist"] = _dist_q if _dist_q is not None else 9999
                        btn["_category"] = "map"
                        # Selecting a destination closes the map immediately, but
                        # Roadwarden may spend several seconds applying travel
                        # before the destination narration is emitted.  Tell the
                        # generic act settle path this button enters story flow;
                        # otherwise it accepts the intermediate location state
                        # and a blind wait-only player misses the arrival prose.
                        # _story_entry is the flag that means that.  Keep
                        # _wait_after_action too: the map closes and the UI
                        # rebuilds, so a post-click re-scrape is expected as well.
                        btn["_wait_after_action"] = True
                        btn["_story_entry"] = True
                        _found_dest = True
                        break
                    if _found_dest:
                        continue

                    # Close/dismiss button: bare Hide with no destination.
                    if (lbl in ("", "[unlabelled]") or btn.get("_label_source") == "image") and acts == ["Hide"]:
                        btn["original_label"] = lbl
                        btn["label"] = "[close map]"
                        btn["_label_source"] = "adapter"
                        continue

                    # Tutorial dismiss buttons on the map.
                    _is_tutorial = any("field=tutorial_" in s for s in acts_strs)
                    if _is_tutorial:
                        # Tutorial tooltip controls are not gameplay/map
                        # actions, and in Roadwarden they also hide the map.
                        # Agents already have [close map], so suppress these
                        # subscreen controls from the actionable map output.
                        btn["_vnf_hide"] = True
                        continue

                    # Place markers (ours is Hide-only, locked ones are
                    # NullAction) are labelled by their tooltip: name line,
                    # icon row, description. The icon row reaches the label
                    # as a run of "0" glued to the description ("Name\n
                    # 000000A massive inn"); a human sees
                    # icons there. Drop that run only when a letter follows,
                    # so numbers in the prose stay, and read "Name: text".
                    # Notices on the same buttons ("You can't currently\n
                    # reach this area.") wrap too; a place name is the line
                    # without end punctuation whose longer words are all
                    # capitalized ("Pelt of the North").
                    # With image naming, the icon row reads as the shim's drawn image
                    # name ("Tulia’s Camp\n<mapkeyx2shelter>\nA military
                    # outpost"): a map-key icon becomes the facility word the
                    # destination entries use ("Tulia’s Camp (shelter): A
                    # military outpost"); an icon without one is dropped.
                    _icon_words = []
                    _text = lbl
                    if u"<" in lbl:
                        import re as _vnf_re_mapkey
                        _tagged = set(
                            _t.strip().replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]
                            for _t in (btn.get("_image_tags") or ()))

                        def _icon_word(_m):
                            _name = _m.group(1)
                            if not (_name.startswith("mapkey") or _name in _tagged):
                                return _m.group(0)
                            _word = _vnf_re_mapkey.sub(r"^mapkey(x\d+)?", "", _name)
                            _known = set(
                                _f for _entries in _VNF_ROADWARDEN_FACILITIES.values()
                                for _c, _f in _entries)
                            if _word in _known and _word not in _icon_words:
                                _icon_words.append(_word)
                            return u""
                        _text = _vnf_re_mapkey.sub(r"<([A-Za-z0-9_]+)>", _icon_word, lbl)
                    _lines = [_l.strip() for _l in _text.split("\n")]
                    _lines = [_l for _l in _lines if _l]
                    if len(_lines) >= 2:
                        _icons_gone = _lines[1].lstrip("0")
                        _had_icons = _icons_gone != _lines[1] and _icons_gone[:1].isalpha()
                        if _had_icons:
                            _lines[1] = _icons_gone
                        if _is_place_name(_lines[0]) or _had_icons or _text != lbl:
                            btn["original_label"] = lbl
                            btn["label"] = u"{}{}: {}".format(
                                _lines[0],
                                u" ({})".format(u", ".join(_icon_words)) if _icon_words else u"",
                                u" ".join(_lines[1:]))
                            continue
                    # A notice on a locked place's marker ("It'd be too
                    # late to explore\nan unfamiliar area."): tied to its
                    # place's entry below.
                    if (_lines and acts in (["Hide"], ["NullAction"])
                            and lbl not in ("", "[unlabelled]")):
                        _notice_btns.append((btn, u" ".join(_lines)))

                scr["buttons"] = [
                    b for b in scr.get("buttons", [])
                    if not b.get("_vnf_hide")
                ]

                # Synthesize unavailable entries for known-but-not-routable
                # destinations on the interactive map.  Without this, agents
                # see only destinations the game currently allows, with no
                # way to tell whether a known-about location is "not unlocked
                # yet" vs "never reachable via map."  Surface the
                # ambiguity-resolver: if the location has *_unlocked set
                # (player has encountered it in dialogue / inventory /
                # read-only map) but isn't on the current travel screen,
                # emit a "[not available now] NAME" (or "[too late today: ...]") non-clickable entry.  Only applied
                # to map_display (interactive); map_onlyview already lists
                # everything agents know about.
                _locked = {}
                if scr_tag == "map_display":
                    _rem_q = _vnf_rw_daylight_left()
                    _reachable_ids = set()
                    for _btn in scr.get("buttons", []):
                        for _s in _btn.get("action_strs", []):
                            if ("field=destination value=" in _s
                                    or "field=travel_destination value=" in _s):
                                _raw = _s.split("value=", 1)[1].split()[0]
                                _reachable_ids.add(_raw)
                                break
                    for _mid, _mname in _VNF_ROADWARDEN_MAP_NAMES.items():
                        # An area variant ("..._night") has its place's name.
                        if _mid == _cur_area or _mname == _cur_name or _mid in _reachable_ids:
                            continue
                        _vpfx = _VNF_ROADWARDEN_VARPREFIX.get(_mid, _mid)
                        _unlocked = getattr(
                            renpy.store, _vpfx + "_unlocked", None)
                        if not _unlocked:
                            continue
                        # Known but not currently routable — emit locked
                        # entry with sort_dist beyond real destinations.
                        # Category "map" groups with reachable
                        # destinations without overloading generic nav.
                        #
                        # Split the observable causes. Mining the logged run
                        # (playthrough_20260817_091448.jsonl) showed the
                        # game's travel list is filtered by BOTH:
                        #   * daylight — at The Woodland Edge the list went
                        #     29 -> 15 entries as the day burned down, and
                        #     every dropped entry cost more than the time
                        #     left (max shown 4h15m vs 4h15m remaining);
                        #   * story gates — at Howler's Dell the mountain
                        #     locations stayed absent on day 34 with 13h15m
                        #     of daylight and only appeared on days 41/42.
                        # So: travel time > daylight left => certainly too late today.
                        # Any other omission (a gate, an extra departure margin, or
                        # Roadwarden's no-route sentinel >= 100) cannot be told apart
                        # in the scrape: the game exposes no per-destination reason and
                        # these entries are synthesized by us. They read
                        # "[not available now]" (owner, Nov 2 2026), as do destinations
                        # whose ``to<dest>`` distance is missing. Time wins when both
                        # apply. ``to<dest>`` is live and area-relative for omitted
                        # destinations too (verified live on day 35).
                        _ldist = getattr(renpy.store, "to" + _mid, None)
                        if not isinstance(_ldist, (int, float)):
                            _ldist = None
                        _lock_tag = "[not available now]"
                        if (_ldist is not None and int(_ldist) < 100
                                and _rem_q is not None and int(_ldist) > _rem_q):
                            _lock_tag = (
                                "[too late today: "
                                "{} travel, {} of daylight left]".format(
                                    _vnf_rw_fmt_quarters(_ldist),
                                    _vnf_rw_fmt_quarters(_rem_q)))
                        # A place the player has not visited stays unnamed,
                        # as its routable marker reads "[map: unexplored]".
                        _lft = getattr(renpy.store, _vpfx + "_firsttime", None)
                        if not ((_lft is not None and _lft >= 1)
                                or _mid in _VNF_ROADWARDEN_ALWAYS_VISITED):
                            _mname = "unexplored"
                        _larrow = _arrow_to(_place_xy.get((scr_tag, _mid)))
                        _locked[_mid] = {
                            "label": "{}{} {}".format(
                                _larrow + " " if _larrow else "", _lock_tag, _mname),
                            "screen": scr_tag,
                            "actions": [],
                            "action_strs": [],
                            "is_disabled": True,
                            "_category": "map",
                            "_sort_dist": 99999,
                        }
                        scr.setdefault("buttons", []).append(_locked[_mid])
                        if _larrow:
                            _entry_marks.append((
                                _locked[_mid], _larrow,
                                _place_xy.get((scr_tag, _mid))))

                # Tie each locked marker's notice to its place by position:
                # the place's entry carries it as its reason, and the raw
                # notice row goes. A notice whose place is unknown stays,
                # once per distinct text.
                _seen_notices = set()
                for _nbtn, _ntext in _notice_btns:
                    _nxy = None
                    for _w, _wxy in _widget_xy:
                        if _w is _nbtn.get("_displayable"):
                            _nxy = _wxy
                            break
                    _entry = None
                    if _nxy is not None and _nxy != _cur_loc_xy:
                        _best = None
                        for (_pscr, _pid), _pxy in _place_xy.items():
                            _off = abs(_pxy[0] - _nxy[0]) + abs(_pxy[1] - _nxy[1])
                            if _pscr == scr_tag and _off <= 6 and (_best is None or _off < _best[0]):
                                _best = (_off, _pid)
                        if _best is not None:
                            _entry = _locked.get(_best[1])
                    if _entry is not None and not _entry.get("_notice"):
                        _entry["_notice"] = _ntext
                        _entry["label"] = u"{}: {}".format(_entry["label"], _ntext)
                        _nbtn["_vnf_hide"] = True
                    elif _ntext in _seen_notices:
                        _nbtn["_vnf_hide"] = True
                    else:
                        _seen_notices.add(_ntext)
                scr["buttons"] = [
                    b for b in scr.get("buttons", [])
                    if not b.get("_vnf_hide")
                ]

                # Entries that read the same ("2: ↖ [map: unexplored — 15m]"
                # and "3: ↖ [map: unexplored — 15m]" at the Bog Crossroads)
                # get the compass bearing of their marker after
                # the arrow: "↖ 300°" / "↖ 325°". In 5° steps, or whole
                # degrees when those still match; unique entries unchanged.
                # Marker spots are static, so the bearing is stable.
                _same_label = {}
                for _ebtn, _earrow, _exy in _entry_marks:
                    if _ebtn.get("_vnf_hide"):
                        continue
                    _same_label.setdefault(_ebtn.get("label", ""), []).append(
                        (_ebtn, _earrow, _exy))
                for _group in _same_label.values():
                    if len(_group) < 2:
                        continue
                    import math as _vnf_math
                    _bearings = []
                    for _ebtn, _earrow, _exy in _group:
                        _bearings.append(_vnf_math.degrees(_vnf_math.atan2(
                            _exy[0] - _cur_loc_xy[0],
                            _cur_loc_xy[1] - _exy[1])) % 360)
                    _degs = [int(round(_b / 5.0)) * 5 % 360 for _b in _bearings]
                    if len(set(_degs)) < len(_degs):
                        _degs = [int(round(_b)) % 360 for _b in _bearings]
                    for (_ebtn, _earrow, _exy), _deg in zip(_group, _degs):
                        _elbl = _ebtn.get("label", "")
                        if _elbl.startswith(_earrow):
                            _ebtn["label"] = u"{} {}°{}".format(
                                _earrow, _deg, _elbl[len(_earrow):])

                # An arrow is drawn from rect centres, and a marker's rect
                # may change size between reads (explored icon), moving its
                # centre. Debug line with the rects each arrow used, logged
                # when they change at this place, so a debug log shows which
                # corner stays put before we anchor on it.
                _arrow_log = globals().get("_VNF_RW_ARROW_RECTS_LOGGED")
                if (_arrow_log is not None and _cur_loc_xy is not None
                        and _dest_coords):
                    try:
                        def _rect_s(_xy):
                            _r = _rect_at.get(_xy)
                            return (u"{},{} {}x{}".format(*_r) if _r
                                    else u"?")
                        _alog = u"RW map arrows at {}: here {} | {}".format(
                            _cur_area, _rect_s(_cur_loc_xy), u"; ".join(
                                u"{} {} {}".format(
                                    _k, _rect_s(_dest_coords[_k]),
                                    _arrow_to(_dest_coords[_k]) or u"-")
                                for _k in sorted(_dest_coords)))
                        if _arrow_log.get(_cur_area) != _alog:
                            _arrow_log[_cur_area] = _alog
                            globals().get("_vnf_log", lambda _m: None)(_alog)
                    except Exception:
                        pass

                # Sort destination buttons by distance (closest first).
                # Non-destination buttons (close, tutorial, Show Map Key)
                # stay at the end.  Unavailable entries sort last among
                # destinations via their 99999 distance.
                _dest_btns = [b for b in scr.get("buttons", [])
                              if "_sort_dist" in b]
                _other_btns = [b for b in scr.get("buttons", [])
                               if "_sort_dist" not in b]
                _dest_btns.sort(key=lambda b: b["_sort_dist"])
                scr["buttons"] = _dest_btns + _other_btns

                _map_key_visible = any(
                    str(b.get("label", "")).strip() == "Show Map Key"
                    for b in scr.get("buttons", []))
                if _map_key_visible:
                    scr["texts"].append(
                        "Map key:\n"
                        "  - Arrows show direction from your current location.\n"
                        "  - Travel times show how long a destination takes to reach.\n"
                        "  - Tags mark known facilities: water, fishing, food, "
                        "shelter, rest, trader, tailor, work.\n"
                        "  - [too late today] means the trip takes longer "
                        "than the daylight left; try earlier.\n"
                        "  - [not available now] means the destination is "
                        "known but cannot be reached at the moment.\n"
                        "  - unexplored means the destination is not identified yet.")
                    scr.setdefault("_text_paths", []).append(())
                    scr.setdefault("_text_sections", []).append(0)

                # Signpost the expedition departure entry.  It is the only
                # map entry that is not a travel destination, and the run
                # debrief reported it as undiscoverable, so name it in the
                # map text as well as in the button label.
                if not _has_popup and any(
                        str(b.get("label", "")).startswith("[depart:")
                        for b in scr.get("buttons", [])):
                    scr["texts"].append(
                        "Expedition: the [depart: ...] entry above is not a "
                        "travel destination — it opens the crew-gathering "
                        "and departure screen for the High Island journey.")
                    scr.setdefault("_text_paths", []).append(())
                    scr.setdefault("_text_sections", []).append(0)

                # View-only map: no destination buttons, so generate a
                # text summary of known locations with facilities and
                # compass directions.
                if scr_tag == "map_onlyview":
                    # Build coordinate lookup from Hide buttons by
                    # matching tooltip text to location names, read
                    # through _tip_text as on the travel map: the game
                    # writes "Howler’s Dell", our names "Howler's Dell"
                    # Each marker is read in its own try, so
                    # one unreadable marker skips only itself.
                    _view_coords = {}
                    try:
                        _view_focus = list(renpy.display.focus.focus_list)
                    except Exception:
                        _view_focus = []
                    for _f in _view_focus:
                        try:
                            if _f.x is None:
                                continue
                            _fscr = _vnf_get_focus_screen_name(_f)
                            if _fscr != scr_tag:
                                continue
                            _hov = getattr(_f.widget, "hovered", None)
                            _hov_list = (_hov if _vnf_is_sequence(_hov) else
                                [_hov] if _hov else [])
                            for _ha in _hov_list:
                                _tt = _tip_text(getattr(_ha, "value", u""))
                                # The marker's own name comes first; its
                                # description may mention other places.
                                _named = [(_tt.find(_tip_text(_mname)), -len(_mname), _mid)
                                    for _mid, _mname in _VNF_ROADWARDEN_MAP_NAMES.items()
                                    if _tip_text(_mname) in _tt]
                                if _named:
                                    _view_coords[min(_named)[2]] = (
                                        _f.x + _f.w // 2,
                                        _f.y + _f.h // 2)
                                break  # only check first hovered action
                        except Exception:
                            continue
                    _visited = []
                    _undiscovered = 0
                    for _mid, _mname in _VNF_ROADWARDEN_MAP_NAMES.items():
                        if _mid == _cur_area or _mname == _cur_name:
                            continue
                        _vpfx = _VNF_ROADWARDEN_VARPREFIX.get(_mid, _mid)
                        _vft = getattr(
                            renpy.store, _vpfx + "_firsttime", None)
                        _unlocked = getattr(
                            renpy.store, _vpfx + "_unlocked", None)
                        if not _unlocked:
                            continue
                        if (_vft is not None and _vft >= 1) or _mid in _VNF_ROADWARDEN_ALWAYS_VISITED:
                            _vfacs = _vnf_get_location_facilities(_mid)
                            # Compass direction
                            _varrow = ""
                            _vdxy = _view_coords.get(_mid)
                            if _cur_loc_xy and _vdxy:
                                _vdx = _vdxy[0] - _cur_loc_xy[0]
                                _vdy = _cur_loc_xy[1] - _vdxy[1]
                                if abs(_vdx) > 20 or abs(_vdy) > 20:
                                    if abs(_vdy) > abs(_vdx) * 2:
                                        _varrow = "\u2191 " if _vdy > 0 else "\u2193 "
                                    elif abs(_vdx) > abs(_vdy) * 2:
                                        _varrow = "\u2190 " if _vdx < 0 else "\u2192 "
                                    elif _vdy > 0:
                                        _varrow = "\u2196 " if _vdx < 0 else "\u2197 "
                                    else:
                                        _varrow = "\u2199 " if _vdx < 0 else "\u2198 "
                            _entry = "{}{}".format(_varrow, _mname)
                            if _vfacs:
                                _entry += " ({})".format(", ".join(_vfacs))
                            _visited.append(_entry)
                        else:
                            _undiscovered += 1
                    if _visited or _undiscovered:
                        # Header already has the read-only marker; just
                        # list visited destinations.
                        _summary_parts = ["Visited locations:"]
                        _summary_parts.extend(
                            "  - {}".format(v) for v in _visited)
                        if _undiscovered:
                            _summary_parts.append(
                                "{} unexplored location{}".format(
                                    _undiscovered,
                                    "s" if _undiscovered != 1 else ""))
                        scr["texts"].append("\n".join(_summary_parts))
            return per_screen

        _vnf_add_screen_transform(_vnf_roadwarden_label_map_buttons, priority=9)

        # -- Roadwarden interaction aliases --
        # Travel and Map share one HUD slot. Travel opens the map to travel;
        # Map, shown while a conversation is open, opens it read-only. So
        # "Map" also names Travel, but "Travel" never names Map: travelling
        # from a conversation is not possible, and the refusal lists Map.
        def _vnf_roadwarden_aliases(interactions):
            for itr in interactions:
                label = itr.get("display_label", "")
                if label == "Travel":
                    itr.setdefault("aliases", []).append("Map")
                elif label == "Sleep":
                    itr.setdefault("aliases", []).append("Seek Shelter")
                elif label == "Seek Shelter":
                    itr.setdefault("aliases", []).append("Sleep")
            return interactions

        _vnf_add_alias_provider(_vnf_roadwarden_aliases, priority=50)

        # -- Fallthrough diagnostics: game variables worth logging when
        # run_context returns unexpectedly (moved here from the shim) --
        _vnf_set_diag_state_vars([
            "pc_area", "day", "pc_class", "pc_goal", "pc_hp",
            "destination", "traveltype", "traveling", "pc_state",
            "returning", "griffonsroad_griffons",
        ])

        # -- Screen display names --
        _vnf_set_screen_display_name("restscreen", "Shelter")
        _vnf_set_screen_display_name("waitscreen", "Wait")
        _vnf_set_screen_display_name("map_display", "Map")
        _vnf_set_screen_display_name("map_onlyview", "Map (view only)")
        _vnf_set_screen_display_name("selling", "Shop")
        _vnf_set_screen_display_name("shopscreen", "Shop")
        _vnf_set_screen_display_name("mundanejob", "Work")
        _vnf_set_screen_display_name("charactersheet", "Character")
        _vnf_set_screen_display_name("inventory", "Inventory")
        _vnf_set_screen_display_name("journal", "Journal")
        _vnf_set_screen_display_name("history", "Archive")
        _vnf_set_screen_display_name("confirm", "Confirm")
        _vnf_set_screen_display_name("world_popupnarration_box", "Quest Info")

        # -- Roadwarden auto-skip pause on navigation availability --
        # When HUD buttons like Travel or Sleep are visible, pause
        # auto-skip so the agent can interact with navigation instead
        # of blazing through single-choice continues.
        # Actions that move the story elsewhere: while one is available, a
        # single in-scene choice is not necessarily the way forward (a
        # location entry going deeper while Travel leads outside). Map
        # (read-only in scenes) and Wait were nearly always available and
        # kept auto-skip off for ~40% of RW menus (116 of 304 in one run).
        # Disabled ones do not count (a disabled Sleep held one lone
        # option back while the next were advanced, which read as random).
        _VNF_RW_NAV_BUTTONS = {"Travel", "Sleep", "Seek Shelter"}

        # -- Roadwarden button categorization --
        # Tag buttons with _category so the formatter groups them properly.
        _VNF_RW_NAV_LABELS = {
            "Character", "Inventory", "Wait", "Travel", "Map",
            "Sleep", "Seek Shelter", "Rest",
            "Settings", "Q. Save", "Q. Load", "Archive", "Journal",
        }

        def _vnf_roadwarden_categorize_buttons(per_screen):
            """Tag buttons with _category for display grouping."""
            for scr in per_screen:
                tag = scr.get("_tag", "")
                _kept = []
                for btn in scr.get("buttons", []):
                    label = btn.get("label", "")
                    _action_names = btn.get("actions", [])

                    if tag == "nvl":
                        if "Jump" in _action_names:
                            btn["_category"] = "topics"
                        elif "ChoiceReturn" in _action_names:
                            btn["_category"] = "choices"
                        elif not _action_names or all(a in ("none", "NullAction") for a in _action_names):
                            # Disabled-contract mechanism 4: Roadwarden renders
                            # some unavailable options as NullAction textbuttons
                            # (not insensitive ChoiceReturns), so they never hit
                            # the menu contract and used to hide as "info" —
                            # an agent's "can't use isn't surfaced" on Day 40.
                            # Promote the ones whose label SAYS they are locked
                            # into listed-disabled choices; leave true captions
                            # as info.
                            if ("(disabled)" in label
                                    or "(Required" in label
                                    or "to unlock" in label):
                                btn["is_disabled"] = True
                                btn["_category"] = "choices"
                            else:
                                btn["_category"] = "info"
                    elif tag == "quick_menu":
                        if label in _VNF_RW_NAV_LABELS:
                            # Hide unavailable nav buttons (NullAction).
                            _acts = btn.get("actions", [])
                            if _acts and all(
                                    a in ("none", "NullAction")
                                    for a in _acts):
                                btn["is_disabled"] = True
                            btn["_category"] = "navigation"
                    elif tag in ("shopscreen", "selling"):
                        btn["_category"] = "shop"
                    elif tag in ("map_display", "map_onlyview"):
                        btn["_category"] = "navigation"
                    elif tag == "tutorialtooltips":
                        btn["_category"] = "info"
                    _kept.append(btn)
                scr["buttons"] = _kept
            return per_screen

        _vnf_add_screen_transform(_vnf_roadwarden_categorize_buttons, priority=0)

        # -- Hint rows the screen does not draw --
        # Roadwarden passes every "(disabled)" hint of a menu to its NVL
        # screen, which draws only those that apply now: as action-less
        # buttons without the suffix. The rest (a closed stall beside the
        # live trader, a later quest stage) are not drawn at all, so listing
        # them contradicted the screen and leaked future threads (seen in a
        # live probe and recording). The drop below removes the drawn hint
        # buttons, so record them first.
        _vnf_rw_drawn_hints = _VNF_NATIVE_DICT_TYPE(renderer=False, keys=_VNF_NATIVE_SET_TYPE())

        def _vnf_rw_hint_key(label):
            # The screen draws a hint without the adapter's prefixes: the
            # icon tag (priority 20) and the class tag the choice filter
            # adds in front of it, as in "[knowledge] [cost] ...".
            text = _vnf_normalize_quotes(label or "").strip()
            for _pfx in ("[force] ", "[spell] ", "[knowledge] "):
                if text.startswith(_pfx):
                    text = text[len(_pfx):]
                    break
            for _pfx in ("[chance] ", "[cost] ", "[special] "):
                if text.startswith(_pfx):
                    text = text[len(_pfx):]
                    break
            if text.endswith("(disabled)"):
                text = text[:-len("(disabled)")]
            return "".join(ch for ch in text.lower() if ch.isalnum())

        def _vnf_roadwarden_record_drawn_hints(per_screen):
            _vnf_rw_drawn_hints["renderer"] = False
            _vnf_rw_drawn_hints["keys"] = _VNF_NATIVE_SET_TYPE()
            if not _vnf_menu_active():
                return per_screen
            _null_actions = {"none", "NullAction"}
            for scr in per_screen:
                if scr.get("_tag") != "nvl":
                    continue
                for b in scr.get("buttons", []):
                    actions = b.get("actions") or []
                    if "ChoiceReturn" in actions:
                        _vnf_rw_drawn_hints["renderer"] = True
                    elif b.get("label") and all(a in _null_actions for a in actions):
                        label = b["label"]
                        if b.get("_image_tags"):
                            label = _vnf_rw_drop_image_names(label, b["_image_tags"])
                        _vnf_rw_drawn_hints["keys"].add(_vnf_rw_hint_key(label))
            return per_screen

        _vnf_add_screen_transform(_vnf_roadwarden_record_drawn_hints, priority=0)

        def _vnf_roadwarden_hide_undrawn_hints(actions, context):
            # Without the menu's own NVL buttons in this scrape there is no
            # evidence either way; keep every row.
            if not _vnf_rw_drawn_hints["renderer"]:
                return actions
            drawn = _vnf_rw_drawn_hints["keys"]
            for action in actions:
                label = action.get("label") or ""
                if (action.get("source") == "choice" and action.get("disabled")
                        and not action.get("caption") and label.rstrip().endswith("(disabled)")
                        and _vnf_rw_hint_key(label) not in drawn):
                    action["hidden"] = True
            return actions

        _vnf_add_action_transform(_vnf_roadwarden_hide_undrawn_hints, priority=15)

        def _vnf_roadwarden_drop_choice_buttons(per_screen):
            """Drop NVL null-button duplicates while a menu is active.
            Categorized disabled options may exist only on the rendered screen,
            so retain them as unavailable information rather than assume they
            duplicate the pending menu."""
            if not _vnf_menu_active():
                return per_screen
            _null_actions = {"none", "NullAction"}
            for scr in per_screen:
                if scr.get("_tag") != "nvl":
                    continue
                scr["buttons"] = [
                    b for b in scr.get("buttons", [])
                    if "ChoiceReturn" not in b.get("action_strs", [])
                    and ((b.get("is_disabled") and b.get("_category") == "choices")
                         or not all(a in _null_actions for a in b.get("actions", ["none"])))
                ]
            return per_screen

        _vnf_add_screen_transform(_vnf_roadwarden_drop_choice_buttons, priority=0)

        def _vnf_roadwarden_nav_guard(per_screen):
            for scr in per_screen:
                for btn in scr.get("buttons", []):
                    if btn.get("label", "") in _VNF_RW_NAV_BUTTONS:
                        # Only pause if the button is actually actionable
                        # (not disabled / NullAction).
                        _astrs = btn.get("action_strs", [])
                        if _astrs and all(a == "NullAction" for a in _astrs):
                            continue
                        if btn.get("is_disabled"):
                            continue
                        _vnf_pause_autoskip(
                            "nav_available")
                        return per_screen
            return per_screen

        _vnf_add_screen_transform(_vnf_roadwarden_nav_guard, priority=1)

        _VNF_RW_SELF_TOGGLE_SCREENS = ("difficultypick",)

        def _vnf_roadwarden_self_toggle_unselected(per_screen):
            """A difficulty button that closes its own screen is not "selected".

            The difficultypick buttons end in ToggleScreen(difficultypick),
            which Ren'Py reports as selected while that screen is showing, so
            every difficulty read "(selected)". Limited to that
            screen: elsewhere a compound action can carry a real
            selection."""
            for scr in per_screen:
                if scr.get("_tag") not in _VNF_RW_SELF_TOGGLE_SCREENS:
                    continue
                own = "ToggleScreen screen={}".format(scr.get("_tag"))
                for btn in scr.get("buttons", []):
                    if btn.get("is_selected") and own in btn.get("action_strs", []):
                        btn["is_selected"] = False
            return per_screen

        _vnf_add_screen_transform(_vnf_roadwarden_self_toggle_unselected, priority=1)

        # -- Roadwarden HUD cleanup --
        # characterstatus is the always-on side HUD. Its tooltip/status text can
        # outlive focus changes and leak stale armor/item descriptions into state
        # and wait output; the stats footer already carries the useful values.
        def _vnf_roadwarden_drop_characterstatus_hud(per_screen):
            for scr in per_screen:
                if scr.get("_tag", "") == "characterstatus":
                    scr["texts"] = []
                    scr["buttons"] = []
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_drop_characterstatus_hud, priority=1)

        # -- Roadwarden auto-skip pause on overlay screens --
        # When modal overlays are visible, pause auto-skip so the agent
        # can interact with them before single-choice menus auto-resolve.
        _VNF_RW_OVERLAY_SCREENS = {
            "shopscreen", "selling", "restscreen", "inventory",
            "waitscreen", "mundanejob", "confirm",
            "world_popupnarration_box", "map_onlyview",
            "map_display", "charactersheet", "preferences", "history",
        }

        # Register overlays so the shim sets overlay_active on screen
        # events and pending requests — consumers can suppress stale
        # pending choices without heuristics.
        for _rw_ovr in _VNF_RW_OVERLAY_SCREENS:
            # The sell list is drawn BESIDE the trader's menu ("Forget it.",
            # then "Deal." / "That's all." after an offer): that menu is
            # current, so a blocking registration hid it. Passive
            # keeps it presented; the guard below still pauses auto-skip.
            _vnf_register_overlay_screen(_rw_ovr, blocking=(_rw_ovr != "selling"))

        # Register game-specific button categories.
        _vnf_register_button_category("topics", "TOPICS")
        _vnf_register_button_category("shop", "SHOP")
        # Numbered like topics: destination labels such as
        # "↖ [map: unexplored — 1h00m]" are long to copy exactly.
        # Travel and navigation are always shown in replies: a reader
        # must not lose the way out of a place by closing them.
        _vnf_register_button_category("map", "MAP", collapse="never")
        _vnf_register_button_category("navigation", "NAVIGATION", collapse="never")
        _vnf_register_button_category("wait_for", "WAIT FOR...")
        _vnf_register_button_category("wait_until", "WAIT UNTIL...")
        _vnf_register_button_category("rest_free", "SLEEP (FREE)")
        _vnf_register_button_category("rest_paid", "RENT A BED")
        _vnf_register_button_category("rest_util", "OPTIONS")

        # The info tool's blocks over the flat stats _vnf_get_inventory_stats()
        # publishes: the character sheet and the day, with display names for
        # the game's variable names. Whatever no block lists stays in STATS.
        _vnf_register_info_block(
            "rw_character", "Character", parent="STATS",
            keys=["pc_class", "pc_hp", "max_hp", "mana", "max_mana", "pc_food", "armor",
                  "appearance", "cleanliness", "pc_religion", "pc_goal", "coins"],
            labels={"pc_class": "Class", "pc_hp": "HP", "max_hp": "Max HP", "mana": "Mana",
                    "max_mana": "Max mana", "pc_food": "Food", "armor": "Armor",
                    "appearance": "Appearance", "cleanliness": "Cleanliness",
                    "pc_religion": "Religion", "pc_goal": "Goal", "coins": "Coins"})
        _vnf_register_info_block(
            "rw_day", "Time and place", parent="STATS",
            keys=["day", "_time_display", "hour", "weather", "location", "pc_area", "timescreen"],
            labels={"day": "Day", "_time_display": "Daylight", "hour": "Hour",
                    "weather": "Weather", "location": "Location", "pc_area": "Area id",
                    "timescreen": "Travel map mode"})
        _vnf_register_info_block("STATS", "STATS", labels={"inventory_count": "Items held"})

        # Register section depths for tree-based grouping.
        # Tree at depth 5: two MultiBoxes (text columns, button columns).
        # Their children at depth 6 are the per-room groups.
        _vnf_set_screen_section_depth("restscreen", 5)

        def _vnf_roadwarden_overlay_guard(per_screen):
            for scr in per_screen:
                if (scr.get("_tag", "") == "selling"
                        and not (scr.get("buttons") or scr.get("texts"))):
                    # Ren'Py can leave an empty 'selling' shell after a shop
                    # closes; passive, back no longer clears it, so it must
                    # not hold auto-skip either.
                    continue
                if scr.get("_tag", "") in _VNF_RW_OVERLAY_SCREENS:
                    _vnf_pause_autoskip(
                        "overlay_screen")
                    return per_screen
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_overlay_guard, priority=15)

        # -- Roadwarden screen transform: label custom input prompts --
        def _vnf_roadwarden_input_prompt_label(prompt, default="", screen="input"):
            if prompt == "[custom1]":
                return "Which place are you asking about?"
            return prompt

        vnf_player.input_prompt_transform = _vnf_roadwarden_input_prompt_label

        def _vnf_roadwarden_input_prompt_transform(per_screen):
            """Replace internal screen-input labels with player-facing prompts."""
            for scr in per_screen:
                if scr.get("_tag", "") != "input":
                    continue
                texts = scr.get("texts", [])
                if "[custom1]" in texts:
                    scr["texts"] = [
                        _vnf_roadwarden_input_prompt_label(t)
                        for t in texts
                    ]
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_input_prompt_transform, priority=9)

        # -- Roadwarden post-input hook --
        # Roadwarden screen inputs expose a separate Confirm button after text is
        # typed. Keep this game-specific quirk in the mod; shared Python handlers
        # only call the generic after_input_text hook when a mod advertises it.
        def _vnf_roadwarden_after_input_text(cmd_name, cmd_args):
            try:
                if _vnf_native_pending():
                    return _vnf_refusal("action_in_flight",
                                        "Confirm was not queued: a native action is pending.")
                candidates = []
                seen_confirm_screen = False
                for tag, scr in _vnf_get_showing_screens(
                        vnf_player.scrape_visible_list, strict=True):
                    if tag != "confirm":
                        continue
                    seen_confirm_screen = True
                    if scr.child is None and hasattr(scr, "update"):
                        try:
                            scr.update()
                        except _CONTROL_EXCEPTIONS:
                            raise
                        except Exception:
                            pass
                    buttons = []
                    _vnf_collect_button_actions(scr, buttons, tag)
                    for disp, action_obj, label, screen_name in buttons:
                        norm = _vnf_normalize_quotes(
                            str(label or "")).lower().strip()
                        if norm != "confirm":
                            continue
                        locator = _vnf_button_locator(disp, screen_name, root=scr)
                        owners = []
                        current = _vnf_live_button_action(
                            action_obj, screen_name, locator, screen_owner=owners)
                        if current is not None and len(owners) == 1:
                            candidates.append((current, label, screen_name, locator))
                if not seen_confirm_screen:
                    return {"success": True, "handled": False,
                            "auto_confirm_skipped": "no_confirm_screen"}
                if len(candidates) != 1:
                    return _vnf_refusal("confirmation_unavailable",
                                        "Confirm was not queued: no unique reachable native button.")
                # Metadata/sensitivity checks may have invoked game callbacks.
                # Never replace work queued while proving this button's identity.
                if _vnf_native_pending():
                    return _vnf_refusal("action_in_flight",
                                        "Confirm was not queued: a native action is pending.")
                action_obj, label, screen_name, locator = candidates[0]
                # The hook command owns the deferred result. The executor reports
                # its actual click or refusal under that nonce, never a parent act.
                return _vnf_queue_command_click(cmd_name, cmd_args, action_obj,
                                               label, screen_name, native_locator=locator)
            except _CONTROL_EXCEPTIONS:
                raise
            except Exception as e:
                # Every step above checks or locates; the queue helper raises
                # before it queues, so nothing ran.
                return _vnf_refusal("precheck_failed", u"Confirm was not queued: {}".format(
                    _vnf_text(e, "unknown error")))

        _vnf_add_command_handler(
            "after_input_text", _vnf_roadwarden_after_input_text)

        # -- Roadwarden screen transform: selling screen --
        # Selling screen buttons are image-only with TooltipAction + Jump.
        # The Jump label encodes the item name (e.g. 'foggylakesellingelkfur').
        # Relabel them so the click handler can find them.
        import re as _vnf_re_sell_scr
        _SELL_SCR_RE = _vnf_re_sell_scr.compile(r'selling(\w+)$')

        def _vnf_roadwarden_sell_transform(per_screen):
            for scr in per_screen:
                if scr.get("_tag", "") != "selling":
                    continue
                for btn in scr.get("buttons", []):
                    lbl = btn.get("label", "")
                    if lbl and lbl not in ("", "[]", "[unlabelled]") and btn.get("_label_source") != "image":
                        continue
                    for s in btn.get("action_strs", []):
                        if not s.startswith("Jump label="):
                            continue
                        target = s.split("label=", 1)[1].split()[0]
                        m = _SELL_SCR_RE.search(target)
                        if m:
                            raw = m.group(1)
                            # Numbered variables feed one catalog row
                            # ('rawfish01' -> 'rawfish', Raw Fish).
                            friendly = (_VNF_RW_ITEM_NAMES.get(raw) or _VNF_RW_ITEM_NAMES.get(
                                raw.rstrip("0123456789"), raw))
                            btn["original_label"] = lbl
                            btn["label"] = "[Sell: {}]".format(friendly)
                            btn["_label_source"] = "adapter"
                        break
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_sell_transform, priority=9)

        # -- Roadwarden screen transform: difficulty selection --

        # Maps SetField field names -> human-readable setting names.
        _VNF_ROADWARDEN_DIFFICULTY_FIELDS = {
            "difficultypick_advanced_world_deadline": "Time limit",
            "difficultypick_advanced_bonusdamage": "Nighttime damage",
            "difficultypick_advanced_questseasier": "Easier quests",
            "difficultypick_advanced_potion": "Healing potion",
            "difficultypick_advanced_coins": "Coins at start",
            "difficultypick_advanced_skip_prologue": "Skip prologue",
        }

        # Fields that are secondary side-effects of another button
        # (e.g. time limit buttons also set questseasier=0).
        # Buttons whose FIRST SetField is one of these get skipped
        # for labelling — the primary field is the one that matters.
        _VNF_ROADWARDEN_DIFFICULTY_SECONDARY = set()

        def _vnf_roadwarden_difficulty_transform(per_screen):
            """Relabel difficulty screen buttons with their setting names.

            Option 2 approach: strip flat setting-name texts, prefix every
            button label with its setting name so the button list is
            self-documenting.  Mark selected buttons.

            For the preset screen, restructure the flat description texts
            to explicitly label each difficulty level.
            """
            for scr in per_screen:
                if scr.get("_tag", "") != "difficultypick":
                    continue
                btn_labels = [b.get("label", "") for b in scr.get("buttons", [])]
                is_preset = any(l == "Casual" for l in btn_labels)

                if is_preset:
                    # Restructure flat texts into labelled blocks.
                    # The texts come in order: header, Casual desc,
                    # Standard desc, Restrictive desc.
                    texts = scr.get("texts", [])
                    presets = ["Casual", "Standard", "Restrictive"]
                    # Find section headers ("For those...")
                    sections = []
                    current = []
                    for t in texts:
                        if t.startswith("For those") or t.startswith("For the"):
                            if current:
                                sections.append(current)
                            current = [t]
                        elif t.startswith("*"):
                            current.append(t.lstrip("* ").rstrip("."))
                        # Skip the header lines
                    if current:
                        sections.append(current)
                    if len(sections) == len(presets):
                        new_texts = [
                            "Pick difficulty mode."
                            " This choice can't be altered later on."
                        ]
                        for name, parts in zip(presets, sections):
                            desc = parts[0]
                            if len(parts) > 1:
                                desc += " " + ", ".join(parts[1:]) + "."
                            new_texts.append("{}: {}".format(name, desc))
                        scr["texts"] = new_texts
                else:
                    # Advanced mode: prefix labels with setting name,
                    # strip texts to just the header.
                    _skip = (
                        "Proceed",
                        "(switch to preset options)",
                        "(switch to advanced options)",
                    )
                    # Track which settings have active buttons so we
                    # can show disabled placeholders for missing ones.
                    _seen_settings = set()
                    for btn in scr.get("buttons", []):
                        lbl = btn.get("label", "")
                        if lbl in _skip:
                            continue
                        # Name the locked setting's hint button. Core adds
                        # the unavailable marker and "(disabled)" itself
                        # ("-: -: ... (disabled)", Nov 4 2026).
                        acts = btn.get("actions", [])
                        if acts == ["NullAction"] and "to unlock" in lbl:
                            btn["label"] = "Easier quests (select no time limit to enable)"
                            continue
                        # Find the primary SetField for this button.
                        for s in btn.get("action_strs", []):
                            if not s.startswith("SetField"):
                                continue
                            if "field=" not in s:
                                continue
                            field = s.split("field=", 1)[1].split()[0]
                            if field in _VNF_ROADWARDEN_DIFFICULTY_SECONDARY:
                                continue
                            setting = _VNF_ROADWARDEN_DIFFICULTY_FIELDS.get(
                                field)
                            if setting:
                                _seen_settings.add(setting)
                                # Core marks the selected button itself
                                # ("(selected) (selected)", Nov 4 2026).
                                btn["original_label"] = lbl
                                btn["label"] = "{}: {}".format(setting, lbl)
                            break
                    # Strip flat setting-name texts — the prefixed
                    # buttons are now self-documenting.
                    scr["texts"] = [
                        "Pick difficulty mode."
                        " This choice can't be altered later on."
                    ]
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_difficulty_transform, priority=9
        )

        # -- Roadwarden screen transform: shop screen --

        def _vnf_roadwarden_shop_rows(scr):
            """[(offer buttons, texts)] per tree row that holds an offer, in row order.

            Offer rows are the children where the offer buttons' paths first
            differ; a row's texts are its non-numeric texts in order (name,
            then description). Fewer than two offers, offers that do not
            split into separate rows, or two offers in one row give []
            (callers fall back to the positional layout).
            """
            offers = [b for b in scr.get("buttons", [])
                      if b.get("label", "").startswith(("Buy", "Pay", "You already"))]
            paths = [tuple(b.get("_path") or ()) for b in offers]
            if len(paths) < 2 or not all(paths):
                return []
            depth = 0
            while (all(len(p) > depth for p in paths)
                    and len(set(p[depth] for p in paths)) == 1):
                depth += 1
            if not all(len(p) > depth for p in paths):
                return []
            rows = [p[depth] for p in paths]
            if len(set(rows)) != len(rows):
                return []  # Two offers in one row: no unambiguous name.
            prefix = paths[0][:depth]
            texts = _VNF_NATIVE_DICT_TYPE((row, []) for row in rows)
            text_paths = scr.get("_text_paths", [])
            for index, text in enumerate(scr.get("texts", [])):
                tp = tuple(text_paths[index]) if index < len(text_paths) else ()
                if len(tp) > depth and tp[:depth] == prefix and tp[depth] in texts:
                    clean = text.replace("\n", " ").strip()
                    if clean and not clean.isdigit():
                        texts[tp[depth]].append(clean)
            # No lambda inside the comprehension: Ren'Py 7 (Python 2) resolved
            # its parameter as a global (a NameError dropped the shop rows).
            order = sorted(range(len(rows)), key=rows.__getitem__)
            return [([offers[i]], texts[rows[i]]) for i in order]

        def _vnf_roadwarden_shop_row_names(rows):
            """{id(button): name}: each offer is named by the first text in its own row."""
            return _VNF_NATIVE_DICT_TYPE(
                (id(b), texts[0]) for buttons, texts in rows for b in buttons if texts)

        def _vnf_roadwarden_shop_row_prices(scr):
            """{id(button): price}: the one number drawn closest to one offer.

            The ingredient shop draws an offer's price beside its button. A
            number equally close to two offers, or two numbers equally close
            to one, belongs to neither for certain.
            """
            def shared(a, b):
                depth = 0
                while depth < min(len(a), len(b)) and a[depth] == b[depth]:
                    depth += 1
                return depth
            offers = [(b, tuple(b.get("_path") or ())) for b in scr.get("buttons", [])
                      if b.get("label", "").startswith("Buy")]
            found = _VNF_NATIVE_DICT_TYPE()
            text_paths = scr.get("_text_paths", [])
            for index, text in enumerate(scr.get("texts", [])):
                path = tuple(text_paths[index]) if index < len(text_paths) else ()
                if not path or not text.strip().isdigit():
                    continue
                depths = [shared(path, offer_path) for b, offer_path in offers]
                deepest = max(depths) if len(depths) > 1 else 0
                if deepest and depths.count(deepest) == 1:
                    button = offers[depths.index(deepest)][0]
                    found.setdefault(id(button), []).append((deepest, text.strip()))
            prices = _VNF_NATIVE_DICT_TYPE()
            for key, numbers in found.items():
                deepest = max(depth for depth, number in numbers)
                closest = [number for depth, number in numbers if depth == deepest]
                if len(closest) == 1:
                    prices[key] = closest[0]
            return prices

        def _vnf_roadwarden_shop_offer_lines(rows, descs, col_major_count):
            """One "Name: description" line per offer, as the shop shows them.

            From the offer rows when the tree gives them; otherwise the texts
            alternate name, description, or (the ingredient shop) list every
            name, a header, then every description. Texts that do not pair up
            are kept as they are rather than guessed.
            """
            def clean(text):
                return text.replace("\n", " ").strip()
            def line(name, rest):
                rest = " ".join(clean(t) for t in rest)
                return "{}: {}".format(clean(name), rest) if rest else clean(name)
            # In a column layout the buttons can share a parent with no text.
            if col_major_count:
                n = col_major_count
                if len(descs) == 2 + 2 * n:
                    return [line(name, [desc]) for name, desc in zip(descs[1:1 + n], descs[2 + n:])]
            elif rows:
                if sum(len(texts) for buttons, texts in rows) == len(descs):
                    return [line(texts[0], texts[1:]) for buttons, texts in rows if texts]
            elif len(descs) % 2 == 0:
                return [line(descs[i], [descs[i + 1]]) for i in range(0, len(descs), 2)]
            return [clean(t) for t in descs]


        def _vnf_rw_unavailable_note(price):
            """Why a shop offer without an action cannot be bought now."""
            try:
                short = int(price) > int(renpy.store.coins)
            except (AttributeError, TypeError, ValueError, OverflowError):
                short = False
            return " (too expensive)" if short else " (unavailable)"

        def _vnf_roadwarden_shop_transform(per_screen):
            """Restructure shop screen texts and filter icon buttons.

            The shopscreen shows bare numeric texts for the player's dragon
            bones and rations (no labels), plus item name/description.
            This transform labels the resources and drops NullAction
            imagebuttons (resource icons with no useful text).
            """
            for scr in per_screen:
                if scr.get("_tag", "") != "shopscreen":
                    continue
                # Product identity comes from the observed action's exact store
                # field, not a suffix that can occur in another item's description.
                _catalog = _VNF_NATIVE_DICT_TYPE(
                    (row["var"], row) for row in _vnf_roadwarden_inventory_catalog())
                # Each offer is one tree row holding its name, icon,
                # description and button (a tree probe at Howler's
                # Dell: a service row between two item rows). Pair a button
                # with the first name in its own row; the positional slicing
                # below remains only as the fallback (once the bath read
                # "Pay for Food Rations: 2").
                _rows = _vnf_roadwarden_shop_rows(scr)
                _row_names = _vnf_roadwarden_shop_row_names(_rows)
                _row_prices = _vnf_roadwarden_shop_row_prices(scr)
                _unpriced = False
                # Separate numeric-only texts (resource indicators)
                # from descriptive texts (item name, description).
                nums = []
                descs = []
                for t in scr.get("texts", []):
                    if t.strip().isdigit():
                        nums.append(t.strip())
                    else:
                        descs.append(t)
                # The resources line, then each offer's name and description
                # (the buttons carry the name and price, not the description).
                _coins = getattr(renpy.store, "coins", 0)
                _rations = getattr(renpy.store, "item_rations", 0)
                scr["texts"] = [
                    "Your resources: {} dragon bones, {} rations".format(
                        _coins, _rations)]
                # Descriptions alternate: name, description, name, …
                # Services come first, then purchasable items.
                _all_names = [descs[i] for i in range(0, len(descs), 2)]

                # Count item buttons (Buy: or disabled Buy or bare "Buy"
                # from the ingredient-shop layout) to separate service
                # names from item names.
                _n_buy = 0
                for b in scr.get("buttons", []):
                    _bl = b.get("label", "")
                    if (_bl.startswith("Buy:") or _bl.startswith("Buy ")
                            or _bl == "Buy"):
                        _n_buy += 1
                    elif _bl.startswith("You already"):
                        _n_buy += 1

                # Detect column-major layout (ingredient shop): descs
                # starts with "An Ingredient" header, followed by N item
                # names, then "Useful for..." header, then N descriptions.
                # The regular shop uses row-major alternating name/desc
                # pairs which _all_names (every-other-from-0) handles.
                _is_col_major = (
                    _n_buy > 0
                    and len(descs) >= 2
                    and descs[0] == "An Ingredient")
                if _is_col_major:
                    # Skip leading "An Ingredient" header; next _n_buy
                    # items are names.  Services (if any) would appear
                    # after the descriptions block; treat none as
                    # services for the ingredient shop.
                    _item_names = descs[1:1 + _n_buy]
                    _service_names = []
                else:
                    _n_services = max(len(_all_names) - _n_buy, 0)
                    _service_names = _all_names[:_n_services]
                    _item_names = _all_names[_n_services:]

                # Clean up buttons: filter NullAction icons (but keep
                # disabled buy buttons), label close, enrich buy and
                # pay buttons with names from display texts.
                cleaned = []
                _buy_idx = 0
                _pay_idx = 0
                has_sales = False
                for b in scr.get("buttons", []):
                    _is_null = b.get("actions", []) == ["NullAction"]
                    lbl = b.get("label", "")
                    # Owned offers occupy a product row. Like sell offers,
                    # their status is useful even when there is no action.
                    if lbl.startswith(("Sell ", "Sell:", "You already")):
                        if lbl.startswith("You already"):
                            _buy_idx += 1
                        else:
                            has_sales = True
                        if all(a in ("NullAction", "None", "none") for a in b.get("actions", [])):
                            b["is_disabled"] = True
                        cleaned.append(b)
                        continue
                    # NullAction icon buttons with no label — pure noise.
                    if (_is_null and not lbl.startswith("Buy")
                            and not lbl.startswith("Pay")):
                        continue
                    # The close button is an unlabelled (image) button
                    # that hides the shop and jumps back to the scene
                    # (Hide + Jump ...afterinteraction, some with a
                    # SetField). Offers hide the shop too before they jump
                    # ("Barter" at the tribe, "Work for 2 hours" at Gale
                    # Rocks) but carry their own label, which they
                    # keep.
                    if ("Hide" in b.get("actions", [])
                            and (lbl in ("", "[unlabelled]")
                                 or b.get("_label_source") == "image")):
                        b["original_label"] = lbl
                        b["label"] = "[close shop]"
                        b["_label_source"] = "adapter"
                    elif lbl.startswith("Pay:"):
                        # Service payment — enrich with service name.
                        _service = _row_names.get(id(b))
                        if _service is None and _pay_idx < len(_service_names):
                            _service = _service_names[_pay_idx]
                        if _service is not None:
                            _price = lbl.split(":", 1)[1].strip()
                            b["original_label"] = lbl
                            b["label"] = "Pay for {}: {}".format(_service, _price)
                        if all(a in ("NullAction", "None", "none") for a in b.get("actions", [])):
                            b["is_disabled"] = True
                            b.setdefault("original_label", lbl)
                            b["label"] += _vnf_rw_unavailable_note(lbl.split(":", 1)[1])
                        _pay_idx += 1
                    elif (lbl.startswith("Buy:")
                            or (_is_null and lbl.startswith("Buy"))
                            or lbl == "Buy"
                            or lbl.startswith("Buy ")):
                        if all(a in ("NullAction", "None", "none") for a in b.get("actions", [])):
                            b["is_disabled"] = True
                        # Bare "Buy" (no colon, no price) appears on the
                        # ingredient-shop layout where price is in a
                        # sibling text column.  Extract name + price from
                        # action_strs: SetField field=item_X value=N +
                        # SetField field=coins value=NEW_COINS.
                        _name = None
                        _bare_price = None
                        _item_keys = _VNF_NATIVE_LIST_TYPE()
                        _new_coins = None
                        _item_values = _VNF_NATIVE_DICT_TYPE()
                        for s in b.get("action_strs", []):
                            if "field=item_" in s:
                                _item_key = "item_" + s.split("field=item_", 1)[1].split()[0]
                                if _item_key not in _item_keys:
                                    _item_keys.append(_item_key)
                                if " value=" in s:
                                    try:
                                        _item_values[_item_key] = int(s.split(" value=", 1)[1].split()[0])
                                    except (ValueError, IndexError):
                                        pass
                            elif "field=coins value=" in s:
                                try:
                                    _new_coins = int(
                                        s.split("field=coins value=", 1)[1].split()[0])
                                except (ValueError, IndexError):
                                    pass
                        if _new_coins is not None and _coins is not None:
                            _bare_price = _coins - _new_coins
                        if len(_item_keys) == 1:
                            _row = _catalog.get(_item_keys[0])
                            if _row:
                                _name = _row["variants"].get(
                                    _item_values.get(_item_keys[0]), _row["name"])
                            else:
                                # The exact runtime binding distinguishes offers
                                # without guessing which description belongs to it.
                                # Named from the binding's own key ("item_soap"
                                # -> "soap"); "[item_soap]" read as a broken
                                # text substitution to an agent.
                                _name = _item_keys[0][len("item_"):].replace("_", " ") or _item_keys[0]
                        # Buttons without item fields (including disabled offers)
                        # retain the existing layout naming. Bundled item bindings
                        # keep their original label rather than a guessed product.
                        if not _item_keys:
                            _name = _row_names.get(id(b))
                            if _name is None and _buy_idx < len(_item_names):
                                _name = _item_names[_buy_idx]
                        _buy_idx += 1
                        # SetField writes the new total: show how many arrive
                        # when it is more than one ("Buy Food Rations: 1"
                        # gave two).
                        _quantity = None
                        if (len(_item_keys) == 1 and _item_keys[0] in _item_values
                                and not (_catalog.get(_item_keys[0]) or {}).get("variants")):
                            _held = getattr(renpy.store, _item_keys[0], 0)
                            if isinstance(_held, int) and not isinstance(_held, bool):
                                _quantity = _item_values[_item_keys[0]] - _held
                        if _name:
                            # Price source: inline ("Buy: N") if present,
                            # otherwise computed coin-delta for bare "Buy".
                            if ":" in lbl:
                                _price = lbl.split(":", 1)[1].strip()
                            elif _bare_price is not None:
                                _price = str(_bare_price)
                            else:
                                _price = _row_prices.get(id(b))
                                if _price is None:
                                    _price = "?"
                                    _unpriced = True
                            b["original_label"] = lbl
                            if _quantity is not None and _quantity > 1:
                                _name = "{} (+{})".format(_name, _quantity)
                            b["label"] = "Buy {}: {}".format(_name, _price)
                            if b.get("is_disabled"):
                                b["label"] += _vnf_rw_unavailable_note(_price)
                    cleaned.append(b)
                scr["buttons"] = cleaned
                if has_sales and not (_n_buy or _pay_idx):
                    # Each tile has a name, not a name/description pair.
                    scr["texts"].extend(descs)
                    continue
                # A bundle's product is not guessed; its description is here.
                scr["texts"].extend(_vnf_roadwarden_shop_offer_lines(
                    _rows, descs, _n_buy if _is_col_major else 0))
                if _unpriced:
                    # A number drawn for no certain offer is still shown: all
                    # but the prices that the labels took from these numbers and
                    # the resources, where the shop draws both of them. A price
                    # written in a button ("Buy: 2") was never among them. One
                    # number stays for each offer whose price is not known.
                    _open = len([b for b in cleaned
                                 if b.get("label", "").rsplit(":", 1)[-1].split(" (")[0].strip() == "?"])
                    for b in cleaned:
                        _num = b.get("label", "").rsplit(":", 1)[-1].split(" (")[0].strip()
                        if (":" not in b.get("original_label", ":") and _num in nums
                                and len(nums) > _open):
                            nums.remove(_num)
                    _rest = list(nums)
                    for _num in (str(_coins), str(_rations)):
                        if _num in _rest:
                            _rest.remove(_num)
                    if len(nums) - 2 == len(_rest) >= _open:
                        nums = _rest
                    if nums:
                        scr["texts"].append("Other numbers shown: " + ", ".join(nums))
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_shop_transform, priority=9
        )

        # -- Roadwarden screen transform: character sheet --

        # Known skill labels (as they appear in scraped texts).
        _SKILL_LABELS = [
            "Combat\nexperience", "Spared\nanimals", "Religion",
            "Faith", "Lies", "Sewing\nexperience", "Gambling\nexperience",
        ]
        # Stat bar button prefixes (in order of appearance).
        _STAT_BAR_PREFIXES = [
            "Vitality:", "Nourishment:", "Armor:", "Appearance:",
            "Cleanliness:",
        ]
        # Modifier texts map to stat bars by keyword.
        _MODIFIER_KEYWORDS = {
            "vitality": "Vitality:",
            "clothes need no": "Armor:",
            "stained with blood": "Appearance:",
            "regular outfit": "Cleanliness:",
        }

        def _vnf_roadwarden_character_transform(per_screen):
            """Restructure the character sheet into readable output.

            The menu screen dumps stat bars as NullAction buttons, skill
            labels as bare texts, and class info / backstory / modifiers
            all mixed together.  This transform pairs them into structured
            lines.  Detected by "Character Sheet" text in the menu screen.
            """
            for scr in per_screen:
                if scr.get("_tag", "") != "menu":
                    continue
                if "Character Sheet" not in scr.get("texts", []):
                    continue
                texts = scr.get("texts", [])
                buttons = scr.get("buttons", [])

                # -- Classify texts --
                # Order on screen: name, backstory, abilities, modifiers,
                # skill labels, "Character Sheet" title, random quote.
                # We only keep recognized patterns; the random quote of
                # the day (from an overlay) is dropped.
                name = ""
                backstory = []
                abilities = []
                modifiers = []  # "+0 - Regular vitality." etc.
                skill_labels = []
                _seen_ability = False
                for t in texts:
                    if t in _SKILL_LABELS:
                        skill_labels.append(t.replace("\n", " "))
                    elif t == "Character Sheet":
                        continue
                    elif not name:
                        name = t
                    elif " - " in t and t.split(" - ", 1)[0].lstrip("+-").isdigit():
                        # "+0 - Regular vitality.", "-3 - ...": any size.
                        modifiers.append(t)
                    elif " - " in t and any(
                        w in t.lower() for w in (
                            "vitality", "training", "force",
                            "magic", "scholar", "advantage",
                            "spells", "overcome",
                        )
                    ):
                        abilities.append(t)
                        _seen_ability = True
                    elif not _seen_ability and t.strip():
                        # Backstory: only texts before the first ability.
                        backstory.append(t)
                    # else: drop (random quote overlay, etc.)

                # -- Classify buttons --
                stat_bars = []  # NullAction stat bar buttons
                skill_values = []  # NullAction skill value buttons
                kept_buttons = []  # real menu buttons
                _in_skills = False
                for b in buttons:
                    lbl = b.get("label", "")
                    is_null = b.get("actions", []) == ["NullAction"]
                    if is_null:
                        if any(lbl.startswith(p) or (
                            "+" in lbl and p.rstrip(":") in lbl
                        ) for p in _STAT_BAR_PREFIXES):
                            stat_bars.append(lbl)
                            continue
                        # After stat bars, remaining NullAction buttons
                        # are skill values.
                        skill_values.append(lbl)
                        continue
                    kept_buttons.append(b)

                # -- Pair stat bars with modifiers --
                stat_lines = []
                used_mods = set()
                for bar in stat_bars:
                    matched = []
                    for mi, m in enumerate(modifiers):
                        if mi in used_mods:
                            continue
                        ml = m.lower()
                        for kw, prefix in _MODIFIER_KEYWORDS.items():
                            if kw in ml and bar.startswith(prefix):
                                matched.append(m)
                                used_mods.add(mi)
                                break
                        # Also match +N prefix for Cleanliness
                        if mi not in used_mods and "Cleanliness" in bar:
                            if m.startswith("+") or m.startswith("-"):
                                for kw2 in ("outfit", "regular outfit"):
                                    if kw2 in ml:
                                        matched.append(m)
                                        used_mods.add(mi)
                                        break
                    if matched:
                        stat_lines.append("{} ({})".format(
                            bar, ", ".join(matched)))
                    else:
                        stat_lines.append(bar)
                # Append unused modifiers.
                for mi, m in enumerate(modifiers):
                    if mi not in used_mods:
                        stat_lines.append(m)

                # -- Pair skill labels with values --
                skill_lines = []
                for si, sl in enumerate(skill_labels):
                    if si < len(skill_values):
                        skill_lines.append("{}: {}".format(sl, skill_values[si]))
                    else:
                        skill_lines.append(sl)

                # -- Build new texts --
                new_texts = []
                if name:
                    new_texts.append(name)
                for b in backstory:
                    new_texts.append(b)
                for a in abilities:
                    new_texts.append(a)
                for s in stat_lines:
                    new_texts.append(s)
                for sk in skill_lines:
                    new_texts.append(sk)

                scr["texts"] = new_texts
                scr["buttons"] = kept_buttons
                # Rename tag so overlay detection surfaces texts.
                scr["_tag"] = "charactersheet"
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_character_transform, priority=9
        )

        # -- Roadwarden screen transform: inventory screen --

        # Item ID -> readable name lookup.  Keys match button action_strs
        # (value=rations, value=axe02, etc.).
        def _vnf_roadwarden_inventory_catalog():
            """Explicit observed items and independent write domains; never an item_ wildcard.

            quantity: count, single possession, a 0/1/2 state enum, or presence
            with an unknown quantity. The old
            count domain remains for unaudited legacy rows; catalog coverage is bounded.
            Derived raw fish and grouped/virtual screen icons grant no remote writes.
            """
            rows = (
                ('item_rations', 'Food Rations', 'consumable', ('rations',), 'Supplies', 'count', None, True),
                ('item_chicken', 'Chicken', 'consumable', ('chicken',), 'Supplies', 'count', None, True),
                ('item_wildplants', 'Wild Plants', 'consumable', ('wildplants',), 'Supplies', 'count', None, True),
                ('item_spiritrock', 'Spirit Rock', 'consumable', ('spiritrock',), 'Supplies', 'count', None, True),
                ('item_generichealingpotion', 'Healing Potion', 'consumable', ('generichealingpotion',), 'Supplies', 'count', None, True),
                ('item_magicfruit', 'Magic Fruit', 'consumable', ('magicfruit',), 'Supplies', 'count', None, True),
                ('item_potiondolmen', 'Dolmen Potion', 'consumable', ('potiondolmen',), 'Supplies', 'count', None, True),
                ('item_smallhealingpotion', 'Small Healing Potion', 'consumable', ('smallhealingpotion',), 'Supplies', 'count', None, True),
                ('item_sharpeningpotion', 'Sharpening Potion', 'consumable', ('sharpeningpotion',), 'Supplies', 'count', None, True),
                ('item_asterionspear', "Asterion's Spear", 'weapon', ('asterionspear',), 'Weapons', 'count', None, True),
                ('item_axe01', 'Axe', 'weapon', ('axe01',), 'Weapons', 'count', None, True),
                ('item_axe02', 'Axe (2nd)', 'weapon', ('axe02',), 'Weapons', 'count', None, True),
                ('item_axe03', 'Axe (3rd)', 'weapon', ('axe03',), 'Weapons', 'count', None, True),
                ('item_crossbow', 'Crossbow', 'weapon', ('crossbow',), 'Weapons', 'count', None, True),
                ('item_crossbowquarrels', 'Crossbow Quarrels', 'weapon', ('crossbowquarrels',), 'Weapons', 'count', None, True),
                ('item_mountainroadspear', 'Mountain Road Spear', 'weapon', ('mountainroadspear',), 'Weapons', 'count', None, True),
                ('item_trollurine', 'Troll Urine', 'weapon', ('goblinrepellent', 'trollurine'), 'Miscellaneous', 'count', None, True),
                ('item_blindingpowder', 'Blinding Powder', 'weapon', ('blindingpowder',), 'Weapons', 'count', None, True),
                ('item_golemglove', 'Golem Glove', 'weapon', ('golemglove',), 'Equipment', 'count', None, True),
                ('item_gambeson01', 'Gambeson', 'armor', ('gambeson01',), 'Equipment', 'count', None, True),
                ('item_gambeson02', 'Gambeson (2nd)', 'armor', ('gambeson02',), 'Equipment', 'count', None, True),
                ('item_shield', 'Shield', 'armor', ('shield',), 'Equipment', 'enum', 2, True),
                ('item_boxfromdolmen', 'Box from Dolmen', 'quest_item', ('boxfromdolmen',), 'Miscellaneous', 'count', None, True),
                ('item_oceannecklace', 'Ocean Necklace', 'quest_item', ('oceannecklace',), 'Merchandise', 'count', None, True),
                ('item_bronzerod', 'Bronze Rod', 'quest_item', ('bronzerod',), 'Miscellaneous', 'count', None, True),
                ('item_asterionkey', "Asterion's Key", 'quest_item', ('asterionkey',), 'Equipment', 'count', None, True),
                ('item_asteriontablet', "Asterion's Wax Tablet", 'quest_item', ('asteriontablet',), 'Miscellaneous', 'count', None, True),
                ('item_oldtunnelkey', 'Old Tunnel Key', 'quest_item', ('oldtunnelkey',), 'Equipment', 'count', None, True),
                ('item_trapdoorkeydolmen', 'Trapdoor Key', 'quest_item', ('trapdoorkeydolmen',), 'Equipment', 'count', None, True),
                ('item_watchtowerkey', 'Watchtower Key', 'quest_item', ('watchtowerkey',), 'Equipment', 'count', None, True),
                ('item_piershedkey', "Pier's Shed Key", 'quest_item', ('piershedkey',), 'Equipment', 'count', None, True),
                ('item_bonehook', 'Bone Hook', 'quest_item', ('bonehook',), 'Equipment', 'count', None, True),
                ('item_dragonhorn', 'Dragon Horn', 'quest_item', ('dragonhorn',), 'Equipment', 'count', None, True),
                ('item_lantern', 'Lantern', 'quest_item', ('lantern',), 'Equipment', 'count', None, True),
                ('item_magicchisel', 'Magic Chisel', 'quest_item', ('magicchisel', 'magicchisel2'), 'Equipment', 'enum', 2, True),
                ('item_travelequipment', 'Travel Equipment', 'quest_item', ('travelset', 'travelequipment'), 'Equipment', 'count', None, True),
                ('item_witheringdust', 'Withering Dust', 'quest_item', ('witheringdust',), 'Equipment', 'count', None, True),
                ('item_machete', 'Machete', 'quest_item', ('machete',), 'Weapons', 'count', None, True),
                ('item_letterwhitemarshes', 'Letter from White Marshes', 'quest_item', ('letterwhitemarshes',), 'Miscellaneous', 'enum', 2, True),
                ('item_casket', 'Casket', 'quest_item', ('casket',), 'Miscellaneous', 'count', None, True),
                ('item_arrow', 'Arrow', 'quest_item', ('arrow',), 'Miscellaneous', 'count', None, True),
                ('item_snakebait', 'Snake Bait', 'quest_item', ('snakebait', 'eudociaflower'), 'Merchandise', 'count', None, True),
                ('item_thaisletter', "Thais's Letter", 'quest_item', ('thaisletter',), 'Miscellaneous', 'count', None, True),
                ('item_teethset', 'Teeth Set', 'quest_item', ('teethset',), 'Miscellaneous', 'count', None, True),
                ('item_thyrsusgift', "Thyrsus's Gift", 'quest_item', ('thyrsusgift',), 'Miscellaneous', 'count', None, True),
                ('item_magicpens', 'Magic Pens', 'quest_item', ('magicpens',), 'Merchandise', 'count', None, True),
                ('item_magicalsapling', 'Magical Sapling', 'quest_item', ('magicalsapling',), 'Miscellaneous', 'count', None, True),
                ('item_cidercask', 'Cider Cask', 'quest_item', ('cidercask',), 'Merchandise', 'count', None, True),
                ('item_furlesswolftrophy', 'Furless Wolf Trophy', 'merchandise', ('furlesswolftrophy',), 'Merchandise', 'single', 1, True),
                ('item_griffonegg', 'Griffon Egg', 'quest_item', ('griffonegg',), 'Merchandise', 'count', None, True),
                ('item_asterionbow', "Asterion's Bow", 'quest_item', ('asterionbow',), 'Merchandise', 'count', None, True),
                ('item_boartusks', 'Boar Tusks', 'quest_item', ('boartusks',), 'Merchandise', 'count', None, True),
                ('item_bonering', 'Bone Ring', 'quest_item', ('bonering',), 'Merchandise', 'count', None, True),
                ('item_spidersilk', 'Spider Silk', 'quest_item', ('spidersilk',), 'Merchandise', 'count', None, True),
                ('item_wingedhourglass', 'Winged Hourglass', 'quest_item', ('wingedhourglass',), 'Merchandise', 'count', None, True),
                ('item_ghoulblood', 'Ghoulish Blood', 'quest_item', ('ghoulblood',), 'Merchandise', 'count', None, True),
                ('item_stingointment', 'Sting Ointment', 'quest_item', ('stingointment',), 'Miscellaneous', 'count', None, True),
                ('item_beholderroot', 'Beholder Root', 'quest_item', ('beholderroot',), 'Miscellaneous', 'count', None, True),
                ('item_cavemushroom', 'Cave Mushroom', 'quest_item', ('cavemushroom',), 'Miscellaneous', 'single', 1, True),
                ('item_antlers', 'Antlers', 'merchandise', ('antlers',), 'Merchandise', 'count', None, True),
                ('item_asterionwine', "Asterion's Wine", 'merchandise', ('asterionwine',), 'Merchandise', 'count', None, True),
                ('item_elkfur', 'Elk Fur', 'merchandise', ('elkfur',), 'Merchandise', 'count', None, True),
                ('item_harepelt', 'Hare Pelt', 'merchandise', ('harepelt',), 'Merchandise', 'count', None, True),
                ('item_sealskin', 'Seal Skin', 'merchandise', ('sealskin',), 'Merchandise', 'count', None, True),
                ('item_ironscraps', 'Iron Scraps', 'merchandise', ('ironscraps',), 'Merchandise', 'count', None, True),
                ('item_ironingot', 'Iron Ingot', 'merchandise', ('ironingot',), 'Merchandise', 'count', None, True),
                ('item_linen', 'Linen', 'merchandise', ('linen',), 'Merchandise', 'count', None, True),
                ('item_spices', 'Spices', 'merchandise', ('spices',), 'Merchandise', 'count', None, True),
                ('item_stoat', 'Stoat', 'merchandise', ('stoat',), 'Merchandise', 'enum', 2, True),
                ('item_peltnorthberryclaw', 'Peltnorth Berry Claw', 'merchandise', ('peltnorthberryclaw',), 'Merchandise', 'count', None, True),
                ('item_peltnorthberrytools', 'Peltnorth Berry Tools', 'merchandise', ('peltnorthberrytools', 'peltnorthberrytools02'), 'Miscellaneous', 'count', None, True),
                ('item_dragonlingpaw', 'Dragonling Paw', 'merchandise', ('dragonlingpaw',), 'Miscellaneous', 'count', None, True),
                ('item_dragonlingclaws', 'Dragonling Claws', 'merchandise', ('dragonlingclaws',), 'Merchandise', 'count', None, True),
                ('item_horse', 'Horse', 'quest_item', ('horse01',), 'Equipment', 'single', 1, True),
                ('item_rope', 'Rope', 'quest_item', ('rope',), 'Equipment', 'single', 1, True),
                ('item_fishtrap', 'Fish Trap', 'quest_item', ('fishtrap',), 'Equipment', 'count', None, True),
                ('item_scholaringredients', 'Alchemical Ingredients', 'quest_item', ('scholaringredients',), 'Equipment', 'single', 1, True),
                ('item_writinginstruments', 'Writing Instruments', 'quest_item', ('writinginstruments',), 'Equipment', 'single', 1, True),
                ('item_brokenknife', 'Broken Knife', 'quest_item', ('brokenknife',), 'Miscellaneous', 'single', 1, True),
                ('item_bugrepellent', 'Bug Repellent', 'consumable', ('bugrepellent',), 'Supplies', 'single', 1, True),
                ('item_empresscarp', 'Empress Carp', 'merchandise', ('empresscarp',), 'Merchandise', 'count', None, True),
                ('item_goblinspear', 'Goblin Spear', 'merchandise', ('goblinspear',), 'Merchandise', 'single', 1, True),
                ('item_rawfishtotalnumber', 'Raw Fish', 'merchandise', ('rawfish',), 'Merchandise', 'count', None, False),
                ('item_rawhide', 'Old Blanket', 'quest_item', ('lostmanblanket',), 'Miscellaneous', 'single', 1, False),
                ('item_pileofbones', 'Human Bones', 'quest_item', ('pileofbones',), 'Miscellaneous', 'single', 1, False),
                # Logged selectors, with possession mappings checked by a local
                # model. Unknown categories/counts do not become guessed facts
                # or writable store names.
                ('item_mageamulets', 'Magical Amulets', 'item', ('mageamulets',), None, 'presence', None, False),
                ('item_gambesonrepairset', 'Gambeson Repair Set', 'item', ('gambesonrepairset',), None, 'presence', None, False),
                ('item_sewingkit', 'Sewing Kit', 'item', ('sewingkit',), None, 'presence', None, False),
                ('item_bonebuckle', 'Decorative Buckle', 'item', ('bonebuckle',), None, 'presence', None, False),
                ('item_cookedfish', 'Roast Fish', 'item', ('cookedfish',), None, 'count', None, False),
                # Bought at a shop ("A Box of Soap", SetField item_soap
                # value=1) but drawn on no inventory icon the logs show:
                # listed from the store only, never written.
                ('item_soap', 'Box of Soap', 'item', (), None, 'single', 1, False),
            )
            variants = _VNF_NATIVE_DICT_TYPE(
                item_magicchisel={2: "Tool of Destruction"},
                item_shield={1: "Kite Shield", 2: "Round Shield"},
                item_stoat={1: "Stoat (damaged)", 2: "Stoat (perfect condition)"})
            return _VNF_NATIVE_LIST_TYPE(_VNF_NATIVE_DICT_TYPE(
                var=var, name=name, type=kind, selectors=selectors, category=category,
                quantity=quantity, maximum=maximum, writable=writable,
                # Logs omit Teeth Set; the local audit confirms its icon is
                # disabled. Scholar ingredients are grouped, not separate icons.
                observed=(var != "item_teethset"),
                hidden_for_class=("scholar" if var in ("item_cavemushroom", "item_snakebait") else None),
                # Values that say which one it is, not how many.
                variants=variants.get(var) or _VNF_NATIVE_DICT_TYPE())
                for var, name, kind, selectors, category, quantity, maximum, writable in rows)

        def _vnf_roadwarden_inventory_selector_tables():
            # Existing display-only selectors stay named without becoming possessions
            # or granting writes (for example coins and the grouped Keys icon).
            names = _VNF_NATIVE_DICT_TYPE({'coins': 'Coins', 'dragonbones': 'Dragon Bones', 'keysidle': 'Keys',
                                          'furs': 'Furs and Skins'})
            categories = _VNF_NATIVE_DICT_TYPE({'coins': 'Merchandise', 'keysidle': 'Equipment',
                                               'furs': 'Merchandise'})
            for row in _vnf_roadwarden_inventory_catalog():
                for selector in row["selectors"]:
                    names[selector] = row["name"]
                    categories[selector] = row["category"]
            names["magicchisel2"] = "Tool of Destruction"
            return names, categories

        _VNF_RW_ITEM_NAMES, _VNF_RW_ITEM_CATEGORY = _vnf_roadwarden_inventory_selector_tables()
        _VNF_RW_INV_CATEGORIES = {"Supplies", "Merchandise", "Equipment", "Weapons"}


        # Conditional: letterwhitemarshes is Miscellaneous when unread,
        # Merchandise when read.  Handled in the transform.

        def _vnf_roadwarden_inventory_transform(per_screen):
            """Restructure inventory screen into readable output.

            The inventory menu screen dumps category labels, numeric counts,
            and item tooltip text as flat texts, and shows item icons as
            buttons with [image_tag] labels.  This transform:
            - Replaces [image_tag] button labels with readable item names
            - Groups flat texts into a selected-item tooltip + category summary
            - Drops NullAction icon buttons (pure visuals)
            """
            for scr in per_screen:
                if scr.get("_tag", "") != "menu":
                    continue
                buttons = scr.get("buttons", [])
                # Detect inventory screen: at least one button with
                # item_detailedmenu in action_strs.
                _is_inv = False
                for b in buttons:
                    for a in b.get("action_strs", []):
                        if "item_detailedmenu" in a:
                            _is_inv = True
                            break
                        # An item's page may hold only the way back to the
                        # list: during a scan that page is the inventory too.
                        if _vnf_inv_scan_active[0] and "field=inventoryscreenmode " in a:
                            _is_inv = True
                            break
                    if _is_inv:
                        break
                if not _is_inv:
                    continue
                # Rename tag so overlay detection kicks in (same pattern
                # as journal transform).  "inventory" is registered via
                # _vnf_register_overlay_screen.
                scr["_tag"] = "inventory"

                # During an active inventory scan, suppress noisy intermediate
                # screen states and show a progress indicator instead.
                if _vnf_inv_scan_active[0]:
                    done = len(_vnf_inv_scan_results[0])
                    scr["texts"] = [
                        "Inventory scan in progress ({}/{})...".format(
                            done, _vnf_inv_scan_total[0])]
                    scr["buttons"] = []
                    continue

                texts = scr.get("texts", [])

                # -- Classify texts --
                # Texts appear in this order: [selected item tooltip],
                # category labels, "Inventory". Digit-only texts are icon
                # quantity badges wherever they fall: the one after a
                # category label is the number on one of its icons (coins,
                # rations, quarrels), not an item count ("Merchandise (5)"
                # over Coins and one other item; it was the coin
                # count). Skip them; quantities come with the inventory state.
                tooltip_parts = []
                categories = []
                _seen_cat = False
                for t in texts:
                    _ts = t.strip()
                    if _ts == "Inventory" or _ts.isdigit():
                        continue
                    if _ts in _VNF_RW_INV_CATEGORIES:
                        categories.append(_ts)
                        _seen_cat = True
                    elif _seen_cat:
                        pass  # stray text after categories
                    else:
                        tooltip_parts.append(_ts)

                # -- Rebuild texts --
                new_texts = ["Inventory"]
                if categories:
                    new_texts.append("Categories: {}".format(
                        ", ".join(categories)))
                if tooltip_parts:
                    new_texts.append("Selected: {}".format(
                        " - ".join(tooltip_parts)))
                scr["texts"] = new_texts

                # -- Relabel item buttons --
                cleaned = []
                _seen_item_action_labels = set()
                for b in buttons:
                    lbl = b.get("label", "")
                    _action_strs = b.get("action_strs", [])
                    _is_detail_action = False
                    for a in _action_strs:
                        if ("inventoryinteraction" in a or
                                "inventoryscreenmode value=list" in a):
                            _is_detail_action = True
                            break
                    if _is_detail_action:
                        _detail_key = lbl.strip().lower()
                        if _detail_key in _seen_item_action_labels:
                            continue
                        _seen_item_action_labels.add(_detail_key)
                        b["_category"] = "item_action"
                        cleaned.append(b)
                        continue
                    _is_use_action = False
                    for a in _action_strs:
                        if "SetField field=" not in a:
                            continue
                        if ("field=inventoryscreenmode " in a or
                                "field=item_detailedmenu " in a or
                                "field=tutorial_" in a):
                            continue
                        _is_use_action = True
                        break
                    if _is_use_action:
                        _detail_key = lbl.strip().lower()
                        if _detail_key in _seen_item_action_labels:
                            continue
                        _seen_item_action_labels.add(_detail_key)
                        b["_category"] = "item_action"
                        cleaned.append(b)
                        continue
                    # Tutorial tooltip is a dismissable button — show as text.
                    _is_tutorial = False
                    for a in _action_strs:
                        if "field=tutorial_" in a:
                            _is_tutorial = True
                            break
                    if _is_tutorial:
                        new_texts.append(lbl)
                        continue
                    # Extract item id from action_strs.
                    _item_id = ""
                    for a in _action_strs:
                        if "item_detailedmenu" in a:
                            # "SetField field=item_detailedmenu value=rations"
                            parts = a.split("value=", 1)
                            if len(parts) > 1:
                                _item_id = parts[1].strip()
                            break
                    if _item_id:
                        _readable = _VNF_RW_ITEM_NAMES.get(
                            _item_id, _item_id)
                        b["original_label"] = lbl
                        b["label"] = _readable
                        b["_label_source"] = "adapter"
                        # Assign category for grouping.
                        _cat = _VNF_RW_ITEM_CATEGORY.get(_item_id)
                        # Conditional: letter is Miscellaneous when
                        # unread (==1), Merchandise when read (==2).
                        if _item_id == "letterwhitemarshes":
                            _lv = getattr(renpy.store,
                                "item_letterwhitemarshes", 0)
                            _cat = ("Merchandise" if _lv >= 2
                                    else "Miscellaneous")
                        # Unknown item ids remain actionable in their own section.
                        # Core presentation consumes metadata, not game variables.
                        if _cat:
                            b["_category"] = _cat
                        elif _item_id not in _VNF_RW_ITEM_NAMES:
                            b["_category"] = "raw_item_actions"
                        cleaned.append(b)
                    elif lbl.startswith("[") and lbl.endswith("]"):
                        # Unlabelled image button — drop it.
                        continue
                    else:
                        _raw_id = lbl.lower().strip()
                        if _raw_id in _VNF_RW_ITEM_NAMES:
                            b["original_label"] = lbl
                            b["label"] = _VNF_RW_ITEM_NAMES[_raw_id]
                            b["_label_source"] = "adapter"
                            _cat = _VNF_RW_ITEM_CATEGORY.get(_raw_id)
                            if _cat:
                                b["_category"] = _cat
                            cleaned.append(b)
                            continue
                        # Sidebar nav buttons (Return, Save, Load, etc.)
                        # have NullAction — they duplicate quick_menu and
                        # cause ambiguity (e.g. sidebar Return vs inner
                        # panel Return).  Drop them.
                        _all_null = all(
                            a == "NullAction" for a in b.get("action_strs", []))
                        if _all_null and b.get("action_strs"):
                            continue
                        cleaned.append(b)
                scr["buttons"] = cleaned
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_inventory_transform, priority=9
        )

        # -- Roadwarden journal transform --
        #
        # The journal opens via ShowMenu, so the scraper sees it as the
        # "menu" screen wrapper.  Rename the tag to "journal" so the
        # overlay mechanism surfaces its texts to the agent.

        _VNF_RW_JOURNAL_TABS = {
            "Quests", "Users", "Groups & Places",
            "Bestiary", "Glossary", "Notes",
        }

        _vnf_register_overlay_screen("journal")

        def _vnf_roadwarden_journal_transform(per_screen):
            for scr in per_screen:
                if scr.get("_tag") != "menu":
                    continue
                buttons = scr.get("buttons", [])
                # Detect journal: at least 4 of the 6 tab buttons present.
                _tab_count = 0
                for b in buttons:
                    if b.get("label", "") in _VNF_RW_JOURNAL_TABS:
                        _tab_count += 1
                if _tab_count < 4:
                    continue
                # Rename tag so overlay detection kicks in.
                scr["_tag"] = "journal"
                # Categorize tab buttons and sidebar buttons.
                cleaned = []
                for b in buttons:
                    lbl = b.get("label", "")
                    if lbl in _VNF_RW_JOURNAL_TABS:
                        b["_category"] = "journal_tab"
                        cleaned.append(b)
                    elif lbl in ("Return", "Save", "Load", "Journal",
                                 "Inventory", "Character sheet", "Archive",
                                 "Settings", "Main Menu", "Quit"):
                        b["_category"] = "navigation"
                        cleaned.append(b)
                    elif lbl == "new note":
                        b["_category"] = "journal_action"
                        cleaned.append(b)
                    else:
                        # Entry buttons (quest names, NPC names, etc.)
                        b["_category"] = "journal_entry"
                        cleaned.append(b)
                scr["buttons"] = cleaned
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_journal_transform, priority=8
        )

        _vnf_register_button_category("journal_tab", "TABS")
        _vnf_register_button_category("journal_entry", "ENTRIES")
        _vnf_register_button_category("journal_action", "JOURNAL")

        # -- Roadwarden archive transform --
        #
        # The history/archive screen renders its scrollback through a viewport that
        # Ren'Py exposes as a large disabled button with no action. Keep the same
        # text via screen texts, but suppress that fake button so agents only see
        # the useful Return/sidebar controls.

        _VNF_RW_ARCHIVE_NAV_LABELS = {
            "Return", "Save", "Load", "Journal", "Inventory",
            "Character sheet", "Archive", "Settings", "Main Menu", "Quit",
        }

        def _vnf_roadwarden_is_archive_screen(scr):
            _tag = scr.get("_tag")
            if _tag == "history":
                return True
            if _tag not in ("menu", "_focus_list"):
                return False
            buttons = scr.get("buttons", [])
            labels = set(str(b.get("label", "")).strip() for b in buttons)
            if not _VNF_RW_ARCHIVE_NAV_LABELS.issubset(labels):
                return False
            # Do not reclassify the already-recognized journal wrapper: it
            # shares the same sidebar but also has journal tabs/entries.
            if labels.intersection(_VNF_RW_JOURNAL_TABS):
                return False
            has_archive_title = any(
                str(t).strip() == "Archive" for t in scr.get("texts", [])
            )
            if has_archive_title:
                return True
            # Fallback for focus-list-only scrapes: Roadwarden's archive
            # viewport can appear as one huge no-op button.
            if _tag != "_focus_list":
                return False
            has_history_viewport = any(
                len(str(b.get("label", "")).strip()) > 500
                and not b.get("action_strs", [])
                and b.get("actions", []) == ["none"]
                for b in buttons
            )
            return has_history_viewport

        def _vnf_roadwarden_archive_transform(per_screen):
            for scr in per_screen:
                if not _vnf_roadwarden_is_archive_screen(scr):
                    continue
                scr["_tag"] = "history"
                cleaned = []
                for b in scr.get("buttons", []):
                    lbl = str(b.get("label", "")).strip()
                    if lbl in _VNF_RW_ARCHIVE_NAV_LABELS:
                        b["_category"] = "navigation"
                        cleaned.append(b)
                        continue
                    _action_names = b.get("action_names", b.get("actions", []))
                    _action_strs = b.get("action_strs", [])
                    _no_action = not _action_strs and all(
                        a in ("none", "None", "NullAction")
                        for a in _action_names
                    )
                    if _no_action or b.get("is_disabled") or b.get("disabled"):
                        continue
                    cleaned.append(b)
                scr["buttons"] = cleaned
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_archive_transform, priority=8
        )

        # -- Roadwarden inventory scan command --
        #
        # Multi-cycle command that clicks through every inventory item,
        # captures detail texts, and returns a consolidated result.

        _vnf_inv_scan_active = _VNF_NATIVE_LIST_TYPE((False,))
        _vnf_inv_scan_phase = _VNF_NATIVE_LIST_TYPE(("idle",))
        _vnf_inv_scan_queue = _VNF_NATIVE_LIST_TYPE((_VNF_NATIVE_LIST_TYPE(),))
        _vnf_inv_scan_current = _VNF_NATIVE_LIST_TYPE(("",))
        _vnf_inv_scan_results = _VNF_NATIVE_LIST_TYPE((_VNF_NATIVE_LIST_TYPE(),))
        _vnf_inv_scan_deadline = _VNF_NATIVE_LIST_TYPE((0.0,))
        _vnf_inv_scan_settle = _VNF_NATIVE_LIST_TYPE((0.0,))
        _vnf_inv_scan_total = _VNF_NATIVE_LIST_TYPE((0,))
        _vnf_inv_scan_completion = _VNF_NATIVE_LIST_TYPE([None])
        _VNF_INV_SCAN_TIMEOUT = 5.0
        _VNF_INV_SCAN_SETTLE_DELAY = 0.2

        def _vnf_inv_scan_reset():
            _vnf_inv_scan_active[0] = False
            _vnf_inv_scan_phase[0] = "idle"
            _vnf_inv_scan_queue[0] = _VNF_NATIVE_LIST_TYPE()
            _vnf_inv_scan_current[0] = ""
            _vnf_inv_scan_results[0] = _VNF_NATIVE_LIST_TYPE()
            _vnf_inv_scan_deadline[0] = 0.0
            _vnf_inv_scan_settle[0] = 0.0
            _vnf_inv_scan_total[0] = 0

        def _vnf_inv_scan_abort(error, reason="native_action_interrupted"):
            """Stop the scan. Its view-only clicks may have run, so this is
            not a refusal; a user cancel reads "cancelled"."""
            partial = list(_vnf_inv_scan_results[0])
            completion = _vnf_inv_scan_completion[0]
            _vnf_inv_scan_completion[0] = None
            _vnf_inv_scan_reset()
            if completion is not None:
                completion.finish(success=False, status="aborted", reason=reason, error=error,
                                  partial_results=partial)

        def _vnf_inv_scan_finish():
            results = list(_vnf_inv_scan_results[0])
            completion = _vnf_inv_scan_completion[0]
            _vnf_inv_scan_completion[0] = None
            _vnf_inv_scan_reset()
            if completion is not None:
                completion.finish(success=True, status="complete",
                                  item_count=len(results), items=results)

        def _vnf_inv_scan_views():
            """Find native buttons that only navigate the inventory UI.

            Never treat an Eat/Use action that also returns to the list as a
            Back button. Only the two observed UI fields may be assigned.
            """
            rows = _VNF_NATIVE_LIST_TYPE()
            setter = getattr(renpy.store, "SetField", None)
            for screen, root in _vnf_get_showing_screens(strict=True):
                if getattr(root, "tag", None) != "menu":
                    continue
                data = {"_tag": screen, "texts": [], "choices": [],
                        "value_map": {}, "buttons": []}
                _vnf_walk_screen(root, data)
                for button in data["buttons"]:
                    action = button.get("_action_obj")
                    parts = action if _vnf_is_sequence(action) else (action,)
                    updates = _VNF_NATIVE_DICT_TYPE()
                    for part in parts:
                        if (type(part) is not setter or getattr(part, "object", None) is not renpy.store
                                or getattr(part, "field", None) not in ("inventoryscreenmode", "item_detailedmenu")
                                or part.field in updates):
                            break
                        updates[part.field] = part.value
                    else:
                        if updates == {"inventoryscreenmode": "list"}:
                            rows.append(("list", None, screen, root, button))
                        elif (len(updates) == 2 and updates.get("inventoryscreenmode") == "details"
                                and isinstance(updates.get("item_detailedmenu"), basestring)
                                and updates["item_detailedmenu"]):
                            rows.append(("item", updates["item_detailedmenu"], screen, root, button))
            return rows

        def _vnf_inv_scan_queue_view(kind, item=None):
            matches = [row for row in _vnf_inv_scan_views()
                       if row[0] == kind and row[1] == item and not row[4].get("is_disabled")]
            if len(matches) != 1:
                raise ValueError("Inventory view control is missing, disabled or ambiguous")
            _, _, screen, root, button = matches[0]
            locator = _vnf_button_locator(button["_displayable"], screen,
                                           root=root, path=button.get("_path"))
            refusal = []
            action = _vnf_live_button_action(button["_action_obj"], screen,
                                             locator=locator, refusal=refusal)
            if action is None:
                raise ValueError("Inventory view control is no longer reachable")
            _vnf_inv_scan_completion[0].queue_click(action, button["label"], screen, locator)

        def _vnf_inv_scan_capture_texts():
            """Walk the menu screen and capture detail view texts.

            A failed read raises: an empty list means an item without text.
            """
            texts = []
            for sname, scr in _vnf_get_showing_screens(strict=True):
                if getattr(scr, "tag", None) != "menu":
                    continue
                data = {"_tag": "menu", "texts": [], "choices": [],
                        "value_map": {}, "buttons": []}
                _vnf_walk_screen(scr, data)
                for t in data.get("texts", []):
                    ts = t.strip()
                    if not ts:
                        continue
                    if ts == "Inventory":
                        continue
                    if ts in _VNF_RW_INV_CATEGORIES:
                        continue
                    if ts.isdigit() and len(ts) <= 3:
                        continue
                    texts.append(ts)
            return texts

        def _vnf_periodic_inventory_scan():
            if not _vnf_inv_scan_active[0]:
                return
            completion = _vnf_inv_scan_completion[0]
            if completion is None or not completion.is_current():
                _vnf_inv_scan_abort("Inventory scan's original interaction ended")
                return
            step = completion.step_result
            if step is not None and not step["success"]:
                _vnf_inv_scan_abort(step.get("error") or "Inventory view click was refused")
                return
            now = _vnf_clock()
            phase = _vnf_inv_scan_phase[0]

            # Timeout guard.
            if now > _vnf_inv_scan_deadline[0]:
                _vnf_inv_scan_abort(
                    "Timeout in phase: {}".format(phase))
                return

            if phase == "click_item":
                if not _vnf_inv_scan_queue[0]:
                    _vnf_inv_scan_finish()
                    return
                if getattr(renpy.store, "inventoryscreenmode", None) != "list":
                    _vnf_inv_scan_abort("Inventory list changed before the next item")
                    return
                item_id = _vnf_inv_scan_queue[0].pop(0)
                _vnf_inv_scan_current[0] = item_id
                try:
                    _vnf_inv_scan_queue_view("item", item_id)
                except _CONTROL_EXCEPTIONS:
                    raise
                except Exception as e:
                    _vnf_inv_scan_abort(
                        u"Failed to select item: {}".format(_vnf_text(e, "unknown error")))
                    return
                _vnf_inv_scan_phase[0] = "wait_detail"
                _vnf_inv_scan_deadline[0] = now + _VNF_INV_SCAN_TIMEOUT
                _vnf_inv_scan_settle[0] = 0.0

            elif phase == "wait_detail":
                if step is None:
                    return
                mode = getattr(renpy.store, "inventoryscreenmode", None)
                if mode == "details" and getattr(renpy.store, "item_detailedmenu", None) == _vnf_inv_scan_current[0]:
                    if _vnf_inv_scan_settle[0] == 0.0:
                        _vnf_inv_scan_settle[0] = (
                            now + _VNF_INV_SCAN_SETTLE_DELAY)
                    elif now >= _vnf_inv_scan_settle[0]:
                        _vnf_inv_scan_phase[0] = "capture"
                else:
                    _vnf_inv_scan_abort("Selected inventory detail view changed")

            elif phase == "capture":
                if (getattr(renpy.store, "inventoryscreenmode", None) != "details"
                        or getattr(renpy.store, "item_detailedmenu", None) != _vnf_inv_scan_current[0]):
                    _vnf_inv_scan_abort("Selected inventory detail view changed")
                    return
                # Check the native view before retaining its text: a popup
                # may have covered it since the item click. Queueing Back
                # only stages it; the executor runs after this observation.
                _vnf_inv_scan_phase[0] = "return_to_list"
                _vnf_inv_scan_deadline[0] = (
                    now + _VNF_INV_SCAN_TIMEOUT)
                _vnf_inv_scan_settle[0] = 0.0
                try:
                    _vnf_inv_scan_queue_view("list")
                except _CONTROL_EXCEPTIONS:
                    raise
                except Exception as exc:
                    _vnf_inv_scan_abort(u"Failed to return to the inventory list: {}".format(
                        _vnf_text(exc, "unknown error")))
                    return
                try:
                    texts = _vnf_inv_scan_capture_texts()
                except _CONTROL_EXCEPTIONS:
                    raise
                except Exception as exc:
                    _vnf_inv_scan_abort(u"Failed to read the item's description: {}".format(
                        _vnf_text(exc, "unknown error")))
                    return
                item_id = _vnf_inv_scan_current[0]
                _vnf_inv_scan_results[0].append(_VNF_NATIVE_DICT_TYPE({
                    "id": item_id,
                    "name": _VNF_RW_ITEM_NAMES.get(item_id, item_id),
                    "texts": texts,
                }))

            elif phase == "return_to_list":
                if step is None:
                    return
                mode = getattr(renpy.store, "inventoryscreenmode", None)
                if mode == "list":
                    if _vnf_inv_scan_settle[0] == 0.0:
                        _vnf_inv_scan_settle[0] = (
                            now + _VNF_INV_SCAN_SETTLE_DELAY)
                    elif now >= _vnf_inv_scan_settle[0]:
                        if _vnf_inv_scan_queue[0]:
                            _vnf_inv_scan_phase[0] = "click_item"
                            _vnf_inv_scan_deadline[0] = (
                                now + _VNF_INV_SCAN_TIMEOUT)
                        else:
                            _vnf_inv_scan_finish()
                else:
                    _vnf_inv_scan_abort("Inventory list changed after the return click")

        _vnf_register_periodic(_vnf_periodic_inventory_scan, 0.15)

        def _vnf_rw_cmd_inventory_scan(cmd_name, cmd_args):
            _action = cmd_args.get("action", "start") if cmd_args else "start"
            if _action == "cancel":
                if _vnf_inv_scan_active[0]:
                    _vnf_inv_scan_abort("Cancelled by user", "cancelled")
                    return dict(success=True, status="cancelled")
                return dict(success=True, status="no_scan_active")
            if _action != "start":
                return _vnf_refusal("invalid_arguments", "Inventory scan action must be start or cancel")

            if _vnf_inv_scan_active[0]:
                return _vnf_refusal("action_in_flight", "Scan already in progress")

            # Collect only native view controls, never inferred item writes.
            item_ids = []
            try:
                for kind, item, screen, root, button in _vnf_inv_scan_views():
                    if kind == "item" and not button.get("is_disabled") and item not in item_ids:
                        item_ids.append(item)
            except _CONTROL_EXCEPTIONS:
                raise
            except Exception as exc:
                return _vnf_refusal("precheck_failed", u"Could not inspect inventory controls: {}".format(
                    _vnf_text(exc, "unknown error")))

            if not item_ids:
                return _vnf_refusal("control_unavailable",
                                    "No inventory items found. Is the inventory screen open?")

            # Admission must not leave a periodic UI operation armed if obtaining
            # its completion owner fails. Keep prior values (including container
            # identities), and only roll back the queue owned by this attempt.
            _scan_cells = (_vnf_inv_scan_queue, _vnf_inv_scan_results,
                           _vnf_inv_scan_current, _vnf_inv_scan_total,
                           _vnf_inv_scan_phase, _vnf_inv_scan_active,
                           _vnf_inv_scan_deadline, _vnf_inv_scan_completion)
            _scan_before = _VNF_NATIVE_LIST_TYPE(cell[0] for cell in _scan_cells)
            _scan_queue = _VNF_NATIVE_LIST_TYPE(item_ids)
            _registered = False
            try:
                _vnf_inv_scan_queue[0] = _scan_queue
                _vnf_inv_scan_results[0] = _VNF_NATIVE_LIST_TYPE()
                _vnf_inv_scan_current[0] = ""
                _vnf_inv_scan_total[0] = len(item_ids)
                _vnf_inv_scan_phase[0] = "click_item"
                _vnf_inv_scan_active[0] = True
                _vnf_inv_scan_deadline[0] = (
                    _vnf_clock() + _VNF_INV_SCAN_TIMEOUT)

                _vnf_inv_scan_completion[0] = _vnf_defer_command(
                    cmd_name, cmd_args, expected_duration=min(300.0, len(item_ids) * 10.0 + 10.0), scoped=True)
                _registered = True
            finally:
                if not _registered and _vnf_inv_scan_queue[0] is _scan_queue:
                    for cell, value in zip(_scan_cells, _scan_before):
                        cell[0] = value

        _vnf_add_command_handler(
            "inventory_scan", _vnf_rw_cmd_inventory_scan,
            causal_boundary=True)

        # -- Roadwarden screen transform: rest screen --

        def _vnf_rw_statuspoint_effect(filename):
            """'statuspoints/minus2food.png' -> '-2 food'; None for other images."""
            if not filename or "statuspoints/" not in filename:
                return None
            _base = filename.rsplit("/", 1)[-1].split(".")[0]
            if _base.startswith("plus"):
                _sign, _rest = "+", _base[4:]
            elif _base.startswith("minus"):
                _sign, _rest = "-", _base[5:]
            else:
                return None
            if _rest.startswith("questionmark"):
                _num, _rest = "?", _rest[len("questionmark"):]
            else:
                _num = ""
                while _rest and _rest[0].isdigit():
                    _num += _rest[0]
                    _rest = _rest[1:]
            if not (_num and _rest):
                return None
            return "{}{} {}".format(_sign, _num, _rest)

        def _vnf_rw_rest_effects(root, buttons):
            """Each statuspoints icon with the scraped buttons nearest to it.

            One walk of the screen tree, visiting each position once: a
            container's children, else its single child (the old walk followed
            both, counted icons twice and then dropped repeats by filename, so
            two beds costing "-1 appearance" lost one). Buttons are the
            scraped rows, matched by displayable identity. "Nearest" means the
            deepest shared tree position: an icon inside one option's row has
            one nearest button; an icon beside a room's description ties
            between that room's buttons. Returns [(effect, [button, ...])] in
            visual order.
            """
            _by_id = {}
            for _b in buttons:
                _d = _b.get("_displayable")
                if _d is not None:
                    _by_id[id(_d)] = _b
            _icons, _found = [], []
            _queue = [(root, ())] if root is not None else []
            while _queue:
                _d, _path = _queue.pop(0)
                if id(_d) in _by_id:
                    _found.append((_path, _by_id[id(_d)]))
                if type(_d).__name__ in ("Image", "ImageReference"):
                    _effect = _vnf_rw_statuspoint_effect(getattr(_d, "filename", None))
                    if _effect:
                        _icons.append((_path, _effect))
                _kids = getattr(_d, "children", None)
                if not _kids:
                    _kid = getattr(_d, "child", None)
                    _kids = [_kid] if _kid is not None else []
                for _i, _c in enumerate(_kids):
                    if _c is not None:
                        _queue.append((_c, _path + (_i,)))

            def _shared(a, b):
                _n = 0
                while _n < len(a) and _n < len(b) and a[_n] == b[_n]:
                    _n += 1
                return _n
            _placed = []
            for _path, _effect in _icons:
                _best, _near = -1, []
                for _bpath, _b in _found:
                    _n = _shared(_path, _bpath)
                    if _n > _best:
                        _best, _near = _n, [_b]
                    elif _n == _best:
                        _near.append(_b)
                _placed.append((_effect, _near))
            return _placed

        def _vnf_rw_bed_price(label):
            """Return the amount and payment kind for a priced bed."""
            head, sep, tail = (label or "").partition(":")
            if sep and head.strip() in ("Rent", "Rest"):
                parts = tail.split()
                if len(parts) == 1 and parts[0].isdigit():
                    return int(parts[0]), "coins"
                if (len(parts) == 2 and parts[0].isdigit()
                        and parts[1] in ("ration", "rations")):
                    return int(parts[0]), "rations"
            return None

        def _vnf_rw_bed_label(original, price, room, coins):
            # "Rent: N" beside "Work" is clear. Two bare "Rest: N" rows did
            # not say which price belonged to which bed, and an unaffordable
            # one was shown as loose text: name those by room.
            if price == 0:
                text = "free"
            else:
                text = "{} dragon bones".format(price)
            if original.startswith("Rest") and room:
                label = "{}: {}".format(room, text)
            else:
                label = "{}: {}".format(original.split(":", 1)[0].strip(), text)
            if price > coins:
                label += " (you have {})".format(coins)
            return label

        def _vnf_roadwarden_rest_transform(per_screen):
            """Restructure rest screen into room options with associated buttons.

            Uses tree-based _section grouping (section_depth=6) to split rooms
            instead of pattern-matching text content.
            """
            for scr in per_screen:
                if scr.get("_tag", "") != "restscreen":
                    continue

                # Group texts and buttons by tree section.
                sections = _vnf_group_by_section(scr)

                # Identify room sections (those with descriptive text, not just
                # numeric indicators or side-panel leftovers).
                rooms = []  # list of (section_index, name, description)
                for sec_i in sorted(sections.keys()):
                    sec = sections[sec_i]
                    # Filter out numeric-only texts (resource indicators).
                    descs = [t for t in sec["texts"]
                             if not t.strip().isdigit()]
                    if len(descs) >= 2:
                        # First text = room header, second = description.
                        _name = descs[0].replace("\n", " ")
                        _desc = descs[1]
                        rooms.append((sec_i, _name, _desc))

                # Each statuspoints icon belongs to the option (or room) it
                # sits beside in the tree, not to a half of the list (two
                # beds' costs merged into one string).
                try:
                    _rs = renpy.get_screen("restscreen")
                    _placed = _vnf_rw_rest_effects(
                        _rs.child if _rs else None, scr.get("buttons", []))
                except Exception:
                    _placed = []
                _room_of = {}
                for _ri, (sec_i, _, _) in enumerate(rooms):
                    for _b in sections[sec_i]["buttons"]:
                        _room_of[id(_b)] = _ri
                _room_effects = [[] for _ in rooms] or [[]]
                _option_effects = [[] for _ in rooms] or [[]]
                _unclear = []
                for _effect, _near in _placed:
                    _rooms_hit = set(_room_of.get(id(_b)) for _b in _near)
                    if len(_rooms_hit) == 1 and None not in _rooms_hit:
                        _ri = _rooms_hit.pop()
                    elif len(rooms) == 1:
                        # One room: its icons are its own, whichever
                        # control they sit nearest.
                        _room_effects[0].append(_effect)
                        continue
                    else:
                        _unclear.append(_effect)
                        continue
                    if len(_near) == 1:
                        for _entry in _option_effects[_ri]:
                            if _entry[0] is _near[0]:
                                _entry[1].append(_effect)
                                break
                        else:
                            _option_effects[_ri].append((_near[0], [_effect]))
                    else:
                        _room_effects[_ri].append(_effect)

                # Collect NullAction text labels (e.g. "You're hungry!").
                _warnings = []
                for btn in scr.get("buttons", []):
                    if (btn.get("actions", []) == ["NullAction"]
                            and _vnf_rw_bed_price(btn.get("label")) is None):
                        _lbl = btn.get("label", "")
                        if _lbl and not _lbl.startswith("["):
                            _warnings.append(_lbl)

                # Build room-to-category mapping from section indices.
                _room_secs = set()
                for _ri, (sec_i, _, _) in enumerate(rooms):
                    _room_secs.add(sec_i)

                # Clean up buttons and categorize.
                _room_names = dict((sec_i, _name) for sec_i, _name, _ in rooms)
                _coins_now = getattr(renpy.store, "coins", 0)
                cleaned = []
                for btn in scr.get("buttons", []):
                    _acts = btn.get("actions", [])
                    _price = _vnf_rw_bed_price(btn.get("label"))
                    if _price is not None:
                        btn["original_label"] = btn.get("label", "")
                        _amount, _payment = _price
                        if _payment == "coins":
                            btn["label"] = _vnf_rw_bed_label(
                                btn["original_label"], _amount, _room_names.get(btn.get("_section")), _coins_now)
                        btn["_label_source"] = "adapter"
                        if _acts == ["NullAction"]:
                            btn["is_disabled"] = True
                        btn["_category"] = "rest_free" if _amount == 0 else "rest_paid"
                        cleaned.append(btn)
                        continue
                    if _acts == ["NullAction"]:
                        continue  # Already extracted warnings above.
                    if _acts == ["Hide"]:
                        btn["original_label"] = btn.get("label", "")
                        btn["label"] = "Close"
                        btn["_label_source"] = "adapter"
                        btn["_category"] = "rest_util"
                        cleaned.append(btn)
                        continue
                    _a_strs = btn.get("action_strs", [])
                    _is_eat = any("pc_food" in a for a in _a_strs)
                    lbl = btn.get("label", "")
                    if lbl == "Travel":
                        btn["_category"] = "rest_util"
                        cleaned.append(btn)
                        continue
                    if _is_eat:
                        btn["original_label"] = btn.get("label", "")
                        btn["label"] = "Eat rations"
                        btn["_category"] = "rest_util"
                        cleaned.append(btn)
                        continue
                    if lbl.startswith("Rent:"):
                        # Unrecognized rent prices are still paid beds.
                        btn["_category"] = "rest_paid"
                    else:
                        btn["_category"] = "rest_free"
                    cleaned.append(btn)
                if len(rooms) > 1:
                    # With several rooms, say whose bed each button is: the
                    # room comes from the button's own tree section, the same
                    # grouping the effects lines use (two "Rent"
                    # buttons for the attic and a bare "Sleep" for the hall).
                    for btn in cleaned:
                        if btn.get("_category") not in ("rest_free", "rest_paid"):
                            continue
                        _room = _room_names.get(btn.get("_section"))
                        if _room and not btn.get("label", "").startswith(_room):
                            btn.setdefault("original_label", btn.get("label", ""))
                            btn["_bed_plain"] = btn.get("label", "")
                            btn["label"] = "{} ({})".format(btn.get("label", ""), _room)
                            btn["_label_source"] = "adapter"
                scr["buttons"] = cleaned

                # Build structured texts per room.
                new_texts = []
                for _ri, (sec_i, _name, _desc) in enumerate(rooms):
                    _parts = [_desc]
                    # Name the option whenever the room offers more than one,
                    # even if only one showed icons: a room-wide line would
                    # hide whose cost it is. Unseen icons are not
                    # read as zero cost.
                    _offered = [_b for _b in sections[sec_i]["buttons"]
                                if _b.get("_category") in ("rest_paid", "rest_free")]
                    if len(_offered) <= 1 and _option_effects[_ri]:
                        for _btn, _effs in _option_effects[_ri]:
                            _room_effects[_ri].extend(_effs)
                        _option_effects[_ri] = []
                    if _room_effects[_ri]:
                        _parts.append(
                            "Effects: {}".format(
                                ", ".join(_room_effects[_ri])))
                    # Labels are read now: the cleanup above renames buttons.
                    for _btn, _effs in _option_effects[_ri]:
                        # Inside its own room's line the room name is noise.
                        _parts.append("Effects of [{}]: {}.".format(
                            _btn.get("_bed_plain", _btn.get("label", "")), ", ".join(_effs)))
                    new_texts.append("{}: {}".format(
                        _name, " ".join(_parts)))
                if _unclear:
                    new_texts.append("Effects (option unclear): {}".format(
                        ", ".join(_unclear)))
                if _warnings:
                    new_texts.extend(_warnings)
                _coins = getattr(renpy.store, "coins", 0)
                # Rations are stored as item_rations; the `food` store var
                # (if it exists) is the fullness stat, not the count.
                _rations = getattr(renpy.store, "item_rations", 0)
                new_texts.append(
                    "Your resources: {} dragon bones, {} rations".format(
                        _coins, _rations))
                scr["texts"] = new_texts
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_rest_transform, priority=9
        )

        # -- Roadwarden screen transform: mundanejob (work) screen --

        def _vnf_roadwarden_mundanejob_transform(per_screen):
            """Append statuspoints icon effects to the work screen description.

            The mundanejob overlay shows one job with its description, a Work
            button, and a row of statuspoints icons previewing the outcome
            (e.g. +2 coins, -1 food, -1 appearance).  This transform reads
            those icons and appends them as "Effects: ..." so the agent can
            see the cost/reward before committing.
            """
            for scr in per_screen:
                if scr.get("_tag", "") != "mundanejob":
                    continue
                # BFS walk to collect statuspoints icons. Try the expected
                # screen name first, then fall back to scanning ALL showing
                # screens on every layer (mundanejob's icons may be rendered
                # by a sibling screen).
                _effects = []
                _seen_files = set()
                _roots = []
                try:
                    _ms = renpy.get_screen("mundanejob")
                    if _ms and _ms.child:
                        _roots.append(_ms.child)
                except Exception:
                    pass
                if not _roots:
                    try:
                        for _layer in ("screens", "overlay", "master"):
                            try:
                                _showing = renpy.exports.showing(None)
                            except Exception:
                                _showing = []
                            for _tag in list(_showing or []):
                                try:
                                    _s = renpy.get_screen(_tag)
                                    if _s and _s.child:
                                        _roots.append(_s.child)
                                except Exception:
                                    pass
                    except Exception:
                        pass
                _seen = set()
                _stack = list(_roots)
                while _stack:
                    _d = _stack.pop(0)
                    _id = id(_d)
                    if _id in _seen:
                        continue
                    _seen.add(_id)
                    _cn = type(_d).__name__
                    if _cn in ("Image", "ImageReference"):
                        _fn = getattr(_d, "filename", None)
                        _effect = _vnf_rw_statuspoint_effect(_fn)
                        if _effect and _fn not in _seen_files:
                            _seen_files.add(_fn)
                            _effects.append(_effect)
                    for _c in getattr(_d, "children", []):
                        if _c is not None:
                            _stack.append(_c)
                    if hasattr(_d, "child") and _d.child is not None:
                        _stack.append(_d.child)

                # Drop numeric-only texts (icon counters like "0") and append
                # the effects line to the longest remaining text (the job desc).
                _texts = [t for t in scr.get("texts", [])
                          if not t.strip().isdigit()]
                if _effects and _texts:
                    _texts[-1] = "{} Effects: {}".format(
                        _texts[-1], ", ".join(_effects))

                # Rename the unlabelled Hide button to Close.
                for btn in scr.get("buttons", []):
                    if (btn.get("label") in ("", "[unlabelled]") or btn.get("_label_source") == "image") and \
                       "Hide" in btn.get("actions", []):
                        btn["original_label"] = btn.get("label", "")
                        btn["label"] = "Close"
                        btn["_label_source"] = "adapter"
                scr["texts"] = _texts
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_mundanejob_transform, priority=9
        )

        # -- Roadwarden screen transform: wait screen --

        def _vnf_roadwarden_wait_transform(per_screen):
            """Clean up waitscreen buttons into a readable time selector.

            The waitscreen overlay shows duration buttons (0:15, 0:30, etc.)
            and time-of-day buttons (Morning, Noon, etc.).  This transform
            removes the close button, splits into two categories, and marks
            unavailable times.
            """
            _duration_pattern = __import__("re").compile(r"^\d+:\d+$")
            for scr in per_screen:
                if scr.get("_tag", "") != "waitscreen":
                    continue
                durations = []
                times = []
                for btn in scr.get("buttons", []):
                    lbl = btn.get("label", "").strip()
                    if not lbl or lbl == "[unlabelled]" or btn.get("_label_source") == "image":
                        continue  # Skip close button.
                    acts = btn.get("actions", [])
                    if "NullAction" in acts:
                        btn["is_disabled"] = True
                    if _duration_pattern.match(lbl):
                        btn["_category"] = "wait_for"
                        durations.append(btn)
                    else:
                        btn["_category"] = "wait_until"
                        times.append(btn)
                scr["buttons"] = durations + times
                # Clear texts — the categorized buttons are self-explanatory.
                scr["texts"] = []
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_wait_transform, priority=9
        )

        # -- Roadwarden screen transform: tutorial tooltips --

        def _vnf_roadwarden_tutorial_transform(per_screen):
            """Prefix tutorialtooltips content with 'Tutorial:'.

            Roadwarden's tutorial tooltips appear alongside game screens.
            Without a prefix, their content merges indistinguishably with
            narrative content.  The tooltip may be a plain text or a
            clickable button (dismiss-on-click), so prefix both.
            """
            for scr in per_screen:
                if scr.get("_tag", "") != "tutorialtooltips":
                    continue
                scr["texts"] = [
                    "Tutorial: {}".format(t) for t in scr.get("texts", [])
                ]
                for btn in scr.get("buttons", []):
                    lbl = btn.get("label", "")
                    if lbl:
                        btn["original_label"] = lbl
                        btn["label"] = "Tutorial: {}".format(lbl)
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_tutorial_transform, priority=9
        )

        # -- Roadwarden screen transform: categorize end credits overlay --
        def _vnf_roadwarden_credits_transform(per_screen):
            """Categorize endcredits screen content as 'credits'.

            The endcredits screen overlays credit names/roles on top of
            the narrative during the ending sequence.  Tagging with
            _text_category keeps them out of the main narrative text
            but preserves them under a separate 'credits' section.
            """
            for scr in per_screen:
                if scr.get("_tag", "") != "endcredits":
                    continue
                scr["_text_category"] = "credits"
                scr["buttons"] = []
            return per_screen

        _vnf_add_screen_transform(
            _vnf_roadwarden_credits_transform, priority=9
        )

        def _vnf_roadwarden_screen_categories(actions, context):
            """Keep game-specific screen semantics in this adapter, after renames."""
            for action in actions:
                if (action.get("source") != "button"
                        or action.get("_interaction_type") is not None
                        or (action.get("_category") == "keys"
                            and action.get("actions") == ["KeyBinding"])):
                    continue
                screen = _vnf_text(action.get("screen") or "")
                if screen in ("doubleimage", "doubleimage2"):
                    action["hidden"] = True
                elif screen in ("tutorialtooltips", "characterstatus"):
                    action["_interaction_type"] = "info"
                elif screen in ("achievements", "notifyimage", "notify"):
                    # Achievement, sale and quest notices ("Quest
                    # completed", closed by its own timer) are information.
                    # The explicit category also wins over the format
                    # layer's action heuristics (a notice's Hide is not a
                    # control, and its timed close is no menu change).
                    action["_interaction_type"] = "info"
                    action["_category"] = "info"
                elif screen == "mundanejob" and action.get("_category") is None:
                    action["_category"] = "rest_util"
                elif ("shopscreen" in screen
                        and not any(name in ("ChoiceReturn", "Return")
                                    for name in action.get("actions", []))):
                    action["_interaction_type"] = "shop"
            return actions

        _vnf_add_action_transform(_vnf_roadwarden_screen_categories, priority=90)

        # -- Roadwarden action transform: clean up NVL tutorial + class buttons --
        def _vnf_roadwarden_nvl_button_cleanup(actions, context):
            """Re-categorize NVL tutorial dismiss buttons and class action buttons.

            Tutorial dismiss buttons (SetField field=tutorial_*) are rendered
            inside the NVL screen, not the tutorialtooltips screen, so the
            screen transform doesn't see them.  Re-tag them so the client
            categorizes them as info.

            Class action buttons (SetField field=at value=*) like [force] are
            the warrior's (or other classes') special ability modifiers.
            Promote them so they render prominently below the choices.
            """
            for a in actions:
                if a["source"] != "button" or a.get("screen") != "nvl":
                    continue
                strs = a.get("action_strs", [])
                # Tutorial dismiss buttons -> info
                if any("field=tutorial_" in s for s in strs):
                    a["screen"] = "tutorialtooltips"
                    lbl = a.get("label", "")
                    if lbl and not lbl.startswith("Tutorial:"):
                        a["label"] = "Tutorial: {}".format(lbl)
                    continue
                # Class action buttons (SetField field=at) -> promoted,
                # but NOT attitude buttons (handled by promote_attitudes) or
                # reset buttons like value=0 after a reveal.
                # Read from shared pipeline state written by augmenter.
                _shared = context.get("shared", {})
                _att_vals = _shared.get("attitude_vals", set())
                _class_vals = _shared.get(
                    "class_action_vals", _ROADWARDEN_CLASS_ACTIONS)
                for s in strs:
                    if "field=at value=" in s:
                        _at_val = s.split("value=", 1)[1].split()[0]
                        if _at_val in _class_vals and _at_val not in _att_vals:
                            a["promoted"] = True
                            a["annotation"] = (
                                "class ability toggle — click to"
                                " reveal/hide class-specific"
                                " choices, then re-read")
                        elif _at_val in _ROADWARDEN_AT_RESET_VALUES:
                            if (not _vnf_roadwarden_merge_class_toggles_enabled()
                                    and getattr(store, "at", 0) in _class_vals):
                                # The reader turned the ability on with this
                                # button, and only it turns it off again.
                                a["promoted"] = True
                                a["annotation"] = (
                                    "class ability is on — click to hide"
                                    " class-specific choices, then re-read")
                            else:
                                a["hidden"] = True
                        break
            return actions

        _vnf_add_action_transform(
            _vnf_roadwarden_nvl_button_cleanup, priority=25
        )

        # -- Roadwarden vis-check filter: skip when class action toggle present --

        def _vnf_roadwarden_vis_check_filter(pending, rendered, hidden, btns):
            """Skip vis-check filtering when a class action toggle is on screen.

            When a class action toggle ([force], [focus], etc.) is present,
            clicking it changes which choices are visible.  Since the vis
            check is one-shot, it only sees the current toggle state.
            Rather than filtering based on partial information, skip
            filtering entirely so the LLM sees all available choices.
            """
            for _vd, _va, _vl, _vs in btns:
                _va_list = _va if _vnf_is_sequence(_va) else [_va]
                for _va_item in _va_list:
                    if _va_item.__class__.__name__ != "SetField":
                        continue
                    if getattr(_va_item, "field", None) == "at":
                        return False  # class toggle found, skip filtering
            return True  # no toggle, proceed normally

        vnf_player.vis_check_filter = _vnf_roadwarden_vis_check_filter

        # Re-enabled: tooltip lifecycle works with current screen setup.
        vnf_player.suppress_default_focus = True

        # Enable screen scraping (off by default in shim).
        vnf_player.scrape_screens = True

        # Agent UX policy for class ability buttons such as [knowledge].
        # True: merge class-gated choices into the current view with pre-resolve
        # steps. False: leave the visible toggle as the way to reveal choices.
        if not hasattr(vnf_player, "roadwarden_merge_class_toggles"):
            vnf_player.roadwarden_merge_class_toggles = True
        _vnf_register_setting("roadwarden_merge_class_toggles", "bool", namespace="roadwarden")

        def _vnf_roadwarden_merge_class_toggles_enabled():
            return bool(getattr(
                vnf_player, "roadwarden_merge_class_toggles", True))

        # -- Roadwarden menu augmenter: filter + toggle discovery --

        import re as _vnf_re_mod

        # Known attitude values for Roadwarden.
        _ROADWARDEN_ATTITUDES = {"friendly", "playful", "distanced",
                                 "intimidating", "vulnerable"}
        _ROADWARDEN_CLASS_ACTIONS = {"force", "spell", "knowledge"}
        _ROADWARDEN_AT_RESET_VALUES = {"0", "None", "none", "False", "false"}

        def _vnf_roadwarden_condition_values(condition, required=False):
            """Read literal toggle comparisons, never substrings or game code."""
            import ast
            def values(node):
                result = set()
                if isinstance(node, ast.BoolOp):
                    parts = [values(child) for child in node.values]
                    if required and isinstance(node.op, ast.Or):
                        if not parts:
                            return result
                        result = parts[0]
                        for part in parts[1:]:
                            result = result.intersection(part)
                        return result
                    for part in parts:
                        result.update(part)
                elif isinstance(node, ast.Compare):
                    terms = [node.left] + node.comparators
                    for left, op, right in zip(terms, node.ops, terms[1:]):
                        if not isinstance(op, ast.Eq):
                            continue
                        if isinstance(right, ast.Name) and right.id == "at":
                            left, right = right, left
                        # A string literal holds "value", or "s" on Python 2.
                        literal = right.value if hasattr(right, "value") else getattr(right, "s", None)
                        if (isinstance(left, ast.Name) and left.id == "at"
                                and isinstance(literal, basestring)):
                            result.add(literal)
                return result
            try:
                tree = ast.parse(condition, mode="eval")
                if required:
                    return values(tree.body)
                result = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Compare):
                        result.update(values(node))
                return result
            except (SyntaxError, TypeError, ValueError):
                return set()

        def _vnf_roadwarden_choice_filter(ctx):
            """Filter class-locked items and recover attitude/toggle choices.

            Parses ``at == 'value'`` from condition strings to discover all
            possible toggle values (attitudes + class actions).  Removes
            items unreachable for the current class, adds pre_sets for items
            needing a different toggle state.

            Writes to shared pipeline state:
              - ``attitude_vals``: set of attitude toggle values found
              - ``class_action_vals``: set of class action toggle values
            """
            raw_ast_items = ctx["raw_ast_items"]
            choices = ctx["choices"]
            value_map = ctx["value_map"]
            pre_sets = ctx["pre_sets"]
            shared = ctx.get("shared", {})

            # Build ast_index -> condition string map.
            kwargs_by_ast = {}
            for ri in raw_ast_items:
                _ik = ri.get("item_kwargs", {})
                if _ik and "condition" in _ik:
                    kwargs_by_ast[ri["ast_index"]] = _ik["condition"]
            # Debug trace of raw items even when kwargs empty.
            _vnf_log("CA RAW n={} items={}".format(
                len(raw_ast_items),
                [(r.get("ast_index"), (r.get("label","") or "")[:40],
                  r.get("item_kwargs")) for r in raw_ast_items]))
            if not kwargs_by_ast:
                return None

            # Discover available toggle values:
            # 1) Default (0).
            # 2) Class unlocks (force/spell/knowledge if unlocked).
            # 3) Values parsed from at == 'val' in conditions (attitudes).
            toggles = [0]
            class_action_vals = set()
            for val in _ROADWARDEN_CLASS_ACTIONS:
                try:
                    if renpy.python.py_eval("at_unlock_" + val):
                        toggles.append(val)
                        class_action_vals.add(val)
                except Exception:
                    pass

            # Parse all at == 'val' from conditions.
            discovered_vals = set()
            values_by_ast = {}
            for ast_idx, cond_str in kwargs_by_ast.items():
                values_by_ast[ast_idx] = _vnf_roadwarden_condition_values(cond_str)
                discovered_vals.update(values_by_ast[ast_idx])

            # Attitudes are always available; class actions only if unlocked.
            attitude_vals = discovered_vals & _ROADWARDEN_ATTITUDES
            for v in attitude_vals:
                if v not in toggles:
                    toggles.append(v)

            # Write discoveries to shared pipeline state.
            shared["attitude_vals"] = attitude_vals
            shared["class_action_vals"] = class_action_vals

            # Evaluate each condition with each toggle value.
            had_at = hasattr(store, "at")
            old_at = getattr(store, "at", 0)
            # A native click leaves an already satisfied condition alone.
            # Never add a locked class to the available toggles.
            if old_at not in _ROADWARDEN_CLASS_ACTIONS or old_at in class_action_vals:
                toggles = [old_at] + [v for v in toggles if v != old_at]
            merge_class_toggles = _vnf_roadwarden_merge_class_toggles_enabled()
            # Only rows the menu lists: a condition can call game code, and a
            # row the game left out needs no answer.
            listed = set(value_map.values())
            for c in choices:
                _native_value = c.get("_choice_value") if c.get("disabled") else None
                if type(_native_value) is type(0) or type(_native_value) is type(1 << 64):
                    listed.add(_native_value)
            reachable = {}
            for ast_idx, cond_str in kwargs_by_ast.items():
                if ast_idx not in listed:
                    continue
                for toggle_val in toggles:
                    try:
                        store.at = toggle_val
                        result = renpy.python.py_eval(cond_str)
                    except Exception:
                        result = False
                    finally:
                        if had_at:
                            store.at = old_at
                        else:
                            del store.at
                    if result:
                        reachable[ast_idx] = toggle_val
                        break
            _vnf_log("CA DEBUG toggles={} class_action_vals={} kwargs={} reachable={}".format(
                toggles, class_action_vals,
                {k: v[:80] for k, v in kwargs_by_ast.items()},
                reachable))

            # Disabled choices retain their native return/AST identity even when
            # labels are interpolated, relabelled, or duplicated. Never promote or
            # hide a different branch merely because its display text is equal.
            # Check ALL class abilities, not just unlocked ones, so we can
            # hide disabled choices for abilities the character can never use.
            # Track ast_index so we can cross-ref against `reachable` to
            # hide variants whose full condition is False (e.g. two
            # knowledge hints conditioned on different game flags).
            _all_class_actions = _ROADWARDEN_CLASS_ACTIONS
            _disabled_skill = {}
            for ri in raw_ast_items:
                _ri_kw = ri.get("item_kwargs", {})
                _ri_cond = _ri_kw.get("condition", "")
                if not _ri_cond:
                    continue
                _skills = _vnf_roadwarden_condition_values(_ri_cond, required=True) & _all_class_actions
                if len(_skills) == 1:
                    _disabled_skill[ri["ast_index"]] = (
                        next(iter(_skills)), ri["ast_index"])

            # Filter: remove unreachable, add pre_sets, annotate attitudes.
            new_choices = []
            new_value_map = {}
            new_idx = 1
            changed = False
            for c in choices:
                if c.get("caption") or c.get("disabled"):
                    if c.get("disabled"):
                        _native_value = c.get("_choice_value")
                        _ds_info = (_disabled_skill.get(_native_value)
                            if (type(_native_value) is type(0)
                                or type(_native_value) is type(1 << 64)) else None)
                        # A dice icon can mark a reachable class action.
                        # Only discard it here if it has no such binding
                        # and is not a hint the game drew.
                        if not _ds_info and not c.get("_rw_hint") and c.get("label", "").lstrip().startswith("[chance]"):
                            changed = True
                            continue
                        if _ds_info:
                            _ds, _ds_ast = _ds_info
                            if _ds not in class_action_vals:
                                # Wrong class entirely — hide the choice.
                                _vnf_log("Filter: removed disabled [%.50s] "
                                         "(requires %s, not unlocked)" % (
                                             c["label"], _ds))
                                changed = True
                                continue
                            # Right class, but check if condition is
                            # actually reachable.  Menus can have multiple
                            # variants of a disabled hint conditioned on
                            # different game flags — only keep the one
                            # whose full condition would be True.
                            if _ds_ast not in reachable:
                                _vnf_log("Filter: removed disabled [%.50s] "
                                         "(condition unreachable)" % (
                                             c["label"],))
                                changed = True
                                continue
                            _toggle_val = reachable[_ds_ast]
                            # A hint row (_rw_hint) is drawn without an
                            # action: keep it disabled like the same-toggle
                            # case below, never promote it.
                            if _toggle_val != old_at and not c.get("_rw_hint"):
                                if not merge_class_toggles:
                                    c = dict(c)
                                    c["label"] = "[{}] {}".format(_ds, c["label"])
                                    changed = True
                                    new_choices.append(c)
                                    continue
                                # Promote this class-gated disabled item to
                                # enabled: it becomes actionable via a pre_set
                                # that flips `at` before the native choice action, same
                                # flow as the mage's pearl pendant and
                                # scholar's [cost] options.  Without this
                                # promotion, agents can only reach these
                                # options via the manual [force]/[spell]
                                # toggle-then-wait-then-act dance.
                                c = dict(c)
                                c["label"] = "[{}] {}".format(_ds, c["label"])
                                c = _vnf_promote_choice(c, [("at", _toggle_val)],
                                    reason="Class action condition verified with {}".format(_toggle_val), reveal=True)
                                c["index"] = new_idx
                                c["_class_action"] = _toggle_val
                                pre_sets[new_idx] = [("at", _toggle_val)]
                                new_choices.append(c)
                                new_value_map[new_idx] = _ds_ast
                                new_idx += 1
                                changed = True
                                continue
                            # Same toggle as current — keep as visible hint
                            # (already reachable by live state, Ren'Py just
                            # hasn't flipped the ChoiceReturn yet).
                            c = dict(c)
                            c["label"] = "[{}] {}".format(_ds, c["label"])
                            # Preserve across scrape ticks even when Ren'Py
                            # stops rendering the underlying ChoiceReturn —
                            # the hint is still relevant to the agent.
                            c["_keep_stale"] = True
                            changed = True
                    new_choices.append(c)
                    continue
                old_idx = c["index"]
                ast_idx = value_map.get(old_idx)
                if ast_idx is not None and ast_idx in kwargs_by_ast:
                    if ast_idx not in reachable:
                        _vnf_log("Filter: removed [%.50s] "
                                 "(cond=%s, no toggle)" % (
                                     c["label"],
                                     kwargs_by_ast[ast_idx]))
                        changed = True
                        continue
                    toggle_val = reachable[ast_idx]
                    needs_toggle = toggle_val != old_at
                    # Only a required attitude can stand in for its button.
                    # An optional or negated comparison is discovery evidence only.
                    is_attitude = (toggle_val in attitude_vals and toggle_val in
                                   _vnf_roadwarden_condition_values(kwargs_by_ast[ast_idx], required=True))
                    if is_attitude:
                        # Every attitude line carries its own setup, even
                        # when the current attitude already matches: a new
                        # conversation resets the attitude and hides lines
                        # rendered under the previous one.
                        pre_sets[new_idx] = [("at", toggle_val)]
                        c = dict(c)
                        c["_attitude"] = toggle_val
                        changed = True
                    # Class ability toggles: add pre_resolve_steps so the
                    # viewer sees the toggle clicked before the choice.
                    elif toggle_val in class_action_vals and needs_toggle:
                        if not merge_class_toggles:
                            changed = True
                            continue
                        pre_sets[new_idx] = [("at", toggle_val)]
                        c = dict(c)
                        _prefix = "[{}]".format(toggle_val)
                        if not c.get("label", "").strip().lower().startswith(
                                _prefix.lower()):
                            c["label"] = "{} {}".format(
                                _prefix, c.get("label", "").strip())
                        c["_class_action"] = toggle_val
                        changed = True
                    elif needs_toggle:
                        pre_sets[new_idx] = [("at", toggle_val)]
                    if needs_toggle or is_attitude:
                        # Some screens apply item conditions themselves: their
                        # ChoiceReturn stays sensitive while the widget is absent.
                        # Declare the same authority as for a disabled native row;
                        # the shim reveals it, then validates the rendered list.
                        # Attitude lines always declare it (see above).
                        c = _vnf_promote_choice(c, [("at", toggle_val)],
                            reason="Choice condition verified with {}".format(toggle_val), reveal=True)
                c_copy = dict(c)
                c_copy["index"] = new_idx
                new_choices.append(c_copy)
                new_value_map[new_idx] = (
                    ast_idx if ast_idx is not None
                    else value_map.get(old_idx))
                new_idx += 1

            if not changed and not pre_sets:
                return None

            _vnf_log("Filter: %d -> %d choices, %d pre_sets" % (
                len(value_map), len(new_value_map), len(pre_sets)))
            ctx["choices"] = new_choices
            ctx["value_map"] = new_value_map
            ctx["next_idx"] = new_idx
            return ctx

        _vnf_add_menu_augmenter(_vnf_roadwarden_choice_filter, priority=25)

        # -- Roadwarden action transform: merge attitude buttons into choices --

        def _vnf_extract_at_value(action):
            """Extract the ``at`` value from a button's action_strs, or None."""
            for s in action.get("action_strs", []):
                if "field=at value=" in s:
                    return s.split("value=", 1)[1].split()[0]
            return None

        def _vnf_roadwarden_promote_attitudes(actions, context):
            """Merge attitude buttons with their corresponding dialogue choices.

            Reads ``attitude_vals`` from shared pipeline state (written by
            the augmenter) to identify attitude buttons.

            Only explicit augmenter-provided ``_attitude`` evidence proves a
            pairing. Independent screen selectors cannot be paired by position,
            even when their count happens to match the dialogue choice count.
            """
            if not context.get("has_choices"):
                return actions

            # Read attitude set from shared pipeline state.
            _shared = context.get("shared", {})
            _att_set = _shared.get("attitude_vals", _ROADWARDEN_ATTITUDES)

            # Collect attitude buttons by value from action_strs.
            att_buttons = {}
            for a in actions:
                if a["source"] != "button":
                    continue
                _val = _vnf_extract_at_value(a)
                if _val and _val in _att_set:
                    att_buttons[_val] = a

            # --- Path A: augmenter-annotated choices (value-based match) ---
            augmented = [a for a in actions
                         if a["source"] == "choice" and "_attitude" in a]
            if augmented:
                for a in actions:
                    if a["source"] != "choice" or "_attitude" not in a:
                        continue
                    att_val = a["_attitude"]
                    a["id"] = att_val
                    a["annotation"] = att_val
                    a["pre_set"] = [("at", att_val)]
                    if att_val in att_buttons and not a.get("_choice_policy", {}).get("reveal"):
                        a["pre_resolve_steps"] = [
                            {"type": "click_button",
                             "match_action_field": "at",
                             "match_action_value": att_val},
                            {"type": "wait", "duration": 0.3},
                        ]
                    else:
                        a.pop("pre_resolve_steps", None)
            else:
                # Preserve independent selectors when no semantic pairing exists.
                return actions

            # Hide only selectors an augmented choice represents; an attitude
            # without a verified shortcut stays a visible control.
            _represented = set(a["_attitude"] for a in augmented)
            for a in actions:
                if a["source"] != "button":
                    continue
                _val = _vnf_extract_at_value(a)
                if _val and _val in _represented:
                    a["hidden"] = True
                elif a.get("label", "").startswith("Whenever you meet new people"):
                    a["hidden"] = True
            return actions

        _vnf_add_action_transform(_vnf_roadwarden_promote_attitudes, priority=30)

        # -- Roadwarden action transform: hide bookkeeping choices --
        # Single choices with labels like '(helvius1 set)' are internal
        # containers that keep NVL alive while topic buttons are active.
        # Hide them so the agent only sees and interacts with the buttons.

        _VNF_RW_NAV_CATEGORIES = frozenset(("navigation", "nav"))

        def _vnf_roadwarden_hide_bookkeeping(actions, context):
            # Find any interactable non-nav content on the same screen.
            # Previously this only looked for _category=="topics" buttons,
            # but bookkeeping containers can coexist with topic lists
            # whose category tag is briefly absent (transition ticks) or
            # with choice-category buttons.  Hide bookkeeping whenever
            # ANY other visible, actionable item exists — nav bar doesn't
            # count (always present and not a substitute for real choices).
            has_other = False
            _bookkeeping = []
            for a in actions:
                if a.get("hidden"):
                    continue
                if a["source"] == "choice":
                    if _vnf_roadwarden_bookkeeping_re.match(a.get("label", "")):
                        _bookkeeping.append(a)
                        continue
                    if not a.get("caption") and not a.get("disabled"):
                        has_other = True
                elif a["source"] == "button":
                    cat = a.get("_category", "")
                    if cat in _VNF_RW_NAV_CATEGORIES:
                        continue
                    if not a.get("disabled") and not a.get("is_disabled"):
                        has_other = True
            for a in _bookkeeping:
                if has_other:
                    a["hidden"] = True
                else:
                    # A lone bookkeeping choice is a transient NVL container:
                    # keep it active for Ren'Py, but suppress it from agent-facing
                    # pending text until the real topic/action buttons arrive.
                    a["_suppress_pending_choice"] = True
                    a["_container_choice"] = True
            return actions

        _vnf_add_action_transform(_vnf_roadwarden_hide_bookkeeping, priority=35)

        # -- Roadwarden action transform: class ability pre-resolve steps --

        def _vnf_roadwarden_class_action_steps(actions, context):
            """Add pre_resolve_steps for choices gated behind class ability toggles.

            Choices annotated with ``_class_action`` by the augmenter need the
            class toggle button ([knowledge], [force], [spell]) clicked first
            so the viewer sees the reveal before the choice is made.
            """
            if not _vnf_roadwarden_merge_class_toggles_enabled():
                return actions
            if not context.get("has_choices"):
                return actions

            _shared = context.get("shared", {})
            _ca_vals = _shared.get("class_action_vals", set())
            if not _ca_vals:
                return actions

            for a in actions:
                if a["source"] != "choice":
                    continue
                ca_val = a.get("_class_action")
                if ca_val:
                    # Use pre_set (setattr at=val before end_interaction)
                    # instead of clicking the toggle button. The toggle
                    # click causes a menu re-render that invalidates the
                    # saved value_map, so end_interaction fires on the
                    # wrong choice.  Setting the store var directly
                    # matches how attitudes work and resolves cleanly.
                    a["pre_set"] = [("at", ca_val)]
            return actions

        _vnf_add_action_transform(_vnf_roadwarden_class_action_steps, priority=31)

        # -- Roadwarden action transform: label merged class choices --

        def _vnf_roadwarden_label_merged_class_choices(actions, context):
            """Make merged class choices self-describing and hide duplicate toggles.

            When the menu augmenter recovers a class-gated choice, the agent should
            act on that semantic choice directly, not on the raw [force]/[spell]/
            [knowledge] toggle.  Keep toggles visible only when no merged choice for
            that class action exists in the current view.
            """
            if not _vnf_roadwarden_merge_class_toggles_enabled():
                return actions

            merged_vals = set()
            for a in actions:
                if a.get("source") != "choice":
                    continue
                ca_val = a.get("_class_action")
                if ca_val not in _ROADWARDEN_CLASS_ACTIONS:
                    continue
                merged_vals.add(ca_val)
                prefix = "[{}]".format(ca_val)
                label = a.get("label", "")
                if not label.strip().lower().startswith(prefix.lower()):
                    a["label"] = "{} {}".format(prefix, label.strip())

            if not merged_vals:
                return actions

            for a in actions:
                if a.get("source") != "button":
                    continue
                at_val = _vnf_extract_at_value(a)
                if at_val in merged_vals:
                    a["hidden"] = True
            return actions

        _vnf_add_action_transform(
            _vnf_roadwarden_label_merged_class_choices, priority=32
        )

        # -- Roadwarden action transform: label selling screen items --
        import re as _vnf_re_sell
        _SELL_LABEL_RE = _vnf_re_sell.compile(r'selling(\w+)$')

        def _vnf_roadwarden_selling_labels(actions, context):
            """Extract item names from Jump labels on the selling screen.

            Selling screen buttons are image-only with TooltipAction + Jump
            actions.  The Jump label encodes the item name, e.g.
            'howlersdellsellingbronzerod' -> 'Bronze Rod'.
            """
            for a in actions:
                if a.get("screen") != "selling" or a["source"] != "button":
                    continue
                if a.get("label") and a["label"] not in ("", "[]", "[unlabelled]"):
                    continue  # already labelled
                strs = a.get("action_strs", [])
                for s in strs:
                    if not s.startswith("Jump label="):
                        continue
                    target = s.split("label=", 1)[1].split()[0]
                    m = _SELL_LABEL_RE.search(target)
                    if m:
                        raw = m.group(1)
                        # Numbered variables feed one catalog row
                        # ('rawfish01' -> 'rawfish', Raw Fish).
                        friendly = (_VNF_RW_ITEM_NAMES.get(raw) or _VNF_RW_ITEM_NAMES.get(
                            raw.rstrip("0123456789"), raw))
                        a["label"] = "[Sell: {}]".format(friendly)
                        break
            return actions

        _vnf_add_action_transform(_vnf_roadwarden_selling_labels, priority=25)

        # -- Roadwarden auto-skip filter: suppress bookkeeping labels --
        # Matches:
        #   (NAME set)      e.g. (tulia1 set), (helvius1 set), (druidcave1 set)
        #   (NAME preset)   e.g. (elpis1 preset)
        #   (preset NAME)   e.g. (preset foggy1) — different word order
        #   (NAME)          e.g. (custom1), (foggy1) — bare variable-name tokens
        #                   used as single-item bookkeeping menus.
        import re as _vnf_re
        _vnf_roadwarden_bookkeeping_re = _vnf_re.compile(
            r'^\((?:'
            r'preset\b[^)]*'              # (preset NAME)
            r'|[^)]*\b(?:pre)?set'        # (NAME set) / (NAME preset)
            r'|[a-z_][a-z0-9_]*'          # (name1) / (custom1)
            r')\)$')

        def _vnf_roadwarden_auto_skip_filter(label):
            """Return False for internal bookkeeping labels like '(tulia1 set)'.

            Roadwarden uses single-choice menus with labels matching
            (nameN set) as hub checkpoints.  These carry no narrative
            value and should be hidden from the LLM event stream.
            """
            return not _vnf_roadwarden_bookkeeping_re.match(label)

        vnf_player.auto_skip_event_filter = _vnf_roadwarden_auto_skip_filter

        # -- Roadwarden auto-skip predicate: block skip for hub containers --
        def _vnf_roadwarden_auto_skip_predicate(label):
            """Block auto-skip when questionpreset is set.

            Roadwarden uses single-choice menus like '(tulia1 set)' as
            containers that keep the NVL interaction alive while question
            buttons (from nvlchoices.rpy) are displayed.  The player is
            expected to click a button, not the menu choice.  Auto-skipping
            resolves the menu prematurely, causing NVL duplication.
            """
            qp = getattr(renpy.store, 'questionpreset', None)
            if qp:
                return False  # block auto-skip — hub buttons are active
            return True

        vnf_player.auto_skip_predicate = _vnf_roadwarden_auto_skip_predicate

        # Archive and NVL buffers belong to the game. Observing a menu must not
        # delete saved history, even when its options resemble an earlier hub.

        # Roadwarden opens with a quote card and one "Enter" button. The agent
        # clicks it like any other one-button screen (Proceed, Close). An
        # auto-dismisser used to click it too, racing the agent's click
        # (the click "could not be confirmed in time ... failed").


        def _vnf_roadwarden_inventory_snapshot():
            import numbers
            result = _VNF_NATIVE_LIST_TYPE()
            for row in _vnf_roadwarden_inventory_catalog():
                if not row["observed"]:
                    continue
                if row["hidden_for_class"] is not None and getattr(renpy.store, "pc_class", None) == row["hidden_for_class"]:
                    continue
                value = getattr(renpy.store, row["var"], 0)
                try:
                    valid = isinstance(value, (numbers.Integral, float)) and value > 0 and value == int(value)
                except (ValueError, OverflowError, TypeError):
                    valid = False
                if not valid:
                    continue
                if row["quantity"] == "enum" and value > row["maximum"]:
                    continue
                name = row["variants"].get(int(value), row["name"])
                item = _VNF_NATIVE_DICT_TYPE(name=name, type=row["type"])
                if row["quantity"] != "presence":
                    item["quantity"] = int(value) if row["quantity"] == "count" else 1
                result.append(item)
            return result

        def _vnf_get_inventory_stats():
            """
            Expose player-visible Roadwarden game state to the LLM bridge.

            Returns only what the character sheet / HUD shows:
            inventory items, vitality, food, armor, appearance, cleanliness,
            class, religion, goal, location, coins, day/time.

            Hidden internal state (quest flags, NPC relationships, area
            unlocks, internal counters) lives in _rw_hidden_stats() in
            roadwarden_progress.rpy.
            """
            # Engine title context can retain defaults or the previous run's
            # store. Neither describes a currently playable character.
            if getattr(renpy.store, "main_menu", False):
                return [], {}
            inventory = _vnf_roadwarden_inventory_snapshot()

            # ----- Build stats (player-visible only) -----
            stats = {}
            stats["_inventory_label"] = "Inventory"

            # Core character attributes.
            # The game defaults pc_class to the int 0; it only becomes
            # a meaningful string ("warrior"/"mage"/"scholar") after
            # the player picks in the prologue.  Treat int as unset
            # to avoid misleading agents into thinking a default
            # character already exists.
            pc_class = getattr(renpy.store, "pc_class", None)
            if isinstance(pc_class, basestring):
                stats["pc_class"] = pc_class

            # Vitality (health)
            pc_hp = getattr(renpy.store, "pc_hp", None)
            pc_hp_can5 = getattr(renpy.store, "pc_hp_can5", None)
            max_hp = 4  # default
            if pc_hp is not None:
                max_hp = 5 if pc_hp_can5 else 4
                stats["pc_hp"] = pc_hp
                stats["max_hp"] = max_hp
                if pc_hp == 0:
                    stats["pc_hp_desc"] = "critical - you are at death's door"
                elif pc_hp == 1:
                    stats["pc_hp_desc"] = "low - severely weakened"
                elif pc_hp == 2:
                    stats["pc_hp_desc"] = "moderate - battered but functional"
                elif pc_hp == 3:
                    stats["pc_hp_desc"] = "good - reasonably healthy"
                elif pc_hp >= 4:
                    stats["pc_hp_desc"] = "excellent - in peak condition"

            # Mana (mage class only)
            mana = getattr(renpy.store, "mana", None)
            _is_mage = pc_class == 1 or pc_class == "mage"
            if _is_mage and mana is not None:
                stats["mana"] = mana
                stats["max_mana"] = 5

            # Food level
            pc_food = getattr(renpy.store, "pc_food", None)
            if pc_food is not None:
                stats["pc_food"] = pc_food
                if pc_food == 0:
                    stats["pc_food_desc"] = "starving - desperately hungry"
                elif pc_food == 1:
                    stats["pc_food_desc"] = "hungry - stomach growling"
                elif pc_food == 2:
                    stats["pc_food_desc"] = "satisfied - full and content"
                elif pc_food >= 3:
                    stats["pc_food_desc"] = "stuffed - more than full"

            # Character goal
            pc_goal = getattr(renpy.store, "pc_goal", None)
            if pc_goal is not None:
                stats["pc_goal"] = pc_goal
                if pc_goal == "ineedmoney":
                    stats["pc_goal_desc"] = "to gather enough dragon bones to save my sibling from debt collectors"
                elif pc_goal == "iwantmoney":
                    stats["pc_goal_desc"] = "to gather enough dragon bones to retire early and live in prosperity"
                elif pc_goal == "iwanttoberemembered":
                    stats["pc_goal_desc"] = "to be remembered as the hero who brought peace and order"
                elif pc_goal == "iwanttohelp":
                    stats["pc_goal_desc"] = "to help the local villages and make this region safer"
                elif pc_goal == "iwantstatus":
                    stats["pc_goal_desc"] = "to build connections and become a major player in the merchant guild"
                elif pc_goal == "iwanttostartanewlife":
                    stats["pc_goal_desc"] = "to escape my difficult past and start fresh"

            # Religion
            pc_religion = getattr(renpy.store, "pc_religion", None)
            if pc_religion is not None:
                stats["pc_religion"] = pc_religion

            # Day and time
            day = getattr(renpy.store, "day", None)
            if day is not None:
                stats["day"] = day
            hour = getattr(renpy.store, "hour", None)
            timescreen = getattr(renpy.store, "timescreen", None)
            if timescreen is not None:
                stats["timescreen"] = timescreen

            # Footer and map use the same signed boundary fact. Past dusk,
            # modulo minutes must not look like newly available daylight.
            _time_display = _vnf_rw_time_display()
            if _time_display is not None:
                stats["_time_display"] = _time_display
            elif hour is not None:
                # The raw hour can lag the supported quarter-based clock.
                # Keep it only when that clock cannot provide a display.
                stats["hour"] = hour

            # Area (current location).  Keep the raw id for tooling and add
            # the display name the travel map uses, so "where am I" is
            # answerable on every screen and not only inside the map.  The
            # name table covers the peninsula; late-game areas (the northern
            # sea legs, High Island) and intermediate steps are not in it, so
            # an unmapped id is shown verbatim rather than hidden -- it is
            # stable, journallable, and it makes coverage gaps visible.
            pc_area = getattr(renpy.store, "pc_area", None)
            if pc_area is not None:
                stats["pc_area"] = pc_area
                stats["location"] = _vnf_rw_area_display(pc_area)

            # Weather.  Road condition is the variable that governs travel
            # time ("dry roads roughly halved travel times" -- a 40-day agent
            # noticed the pattern only around Day 35), so it belongs in the
            # footer next to the clock.  weathermud / weatherfog are the
            # game's plain flags; the richer weather table is not read here.
            _mud = getattr(renpy.store, "weathermud", None)
            _fog = getattr(renpy.store, "weatherfog", None)
            if _mud is not None:
                _wx = "muddy roads" if _mud else "dry roads"
                if _fog:
                    _wx = _wx + ", fog"
                stats["weather"] = _wx

            # Coins
            _coins = getattr(renpy.store, "coins", None)
            if _coins is not None:
                stats["coins"] = _coins

            # Appearance (derived, 0-5) and cleanliness (stored, 0-3).
            appearance = getattr(renpy.store, "appearance", None)
            cleanliness = getattr(renpy.store, "cleanliness", None)
            if appearance is not None:
                stats["appearance"] = "{}/5".format(appearance)
            if cleanliness is not None:
                stats["cleanliness"] = "{}/3".format(cleanliness)

            # Armor condition -- `armor` is the durability counter,
            # max is 3 (base) or 4 (when armor_can4 flag is set).
            _armor = getattr(renpy.store, "armor", 0)
            _armor_can4 = getattr(renpy.store, "armor_can4", 0)
            _max_armor = 4 if _armor_can4 else 3
            _has_gambeson = getattr(renpy.store, "item_gambeson01", 0) or getattr(renpy.store, "item_gambeson02", 0)
            if _has_gambeson:
                stats["armor"] = "{}/{}".format(_armor, _max_armor)

            # Inventory count (quick reference)
            stats["inventory_count"] = len(inventory)

            # ----- Build compact summary line for brief mode -----
            # Treat int pc_class as unset (pre-prologue default).
            if isinstance(pc_class, basestring):
                _cls = pc_class.capitalize()
            else:
                _cls = None
            # Include the world deadline (Day X/40) only when the game
            # has one. Helps agents track the time pressure — they
            # otherwise forget the deadline. The presets set difficulty
            # 1-3 (logs) and the game names their limits: Casual none,
            # Standard 40 days, Restrictive 30. The advanced options
            # keep their own time limit, 1000 meaning none. Casual left
            # that field at 40 and read "Day 0/40".
            _persistent = getattr(renpy.store, "persistent", None)

            def _difficulty_value(_name):
                _v = getattr(renpy.store, _name, None)
                if _v is None:
                    _v = getattr(_persistent, _name, None)
                return _v
            _deadline = None
            if _difficulty_value("difficultypick_advanced"):
                _deadline = getattr(
                    _persistent, "difficultypick_advanced_world_deadline", None)
            else:
                _preset = _difficulty_value("difficulty")
                _deadline = 40 if _preset == 2 else 30 if _preset == 3 else None
            if day is None:
                _day_str = "Day ?"
            elif _deadline and 1 < _deadline < 999:
                _day_str = "Day {}/{}".format(day, _deadline)
            else:
                _day_str = "Day {}".format(day)
            _parts = [_day_str]

            _location = stats.get("location")
            if _location:
                _parts.append("Location: {}".format(_location))

            # Time -- use _time_display if available, fall back to raw hour.
            _time_disp = stats.get("_time_display")
            if _time_disp:
                _parts.append(_time_disp)
            elif hour is not None:
                _parts.append("Hour {}".format(hour))

            _weather = stats.get("weather")
            if _weather:
                _parts.append("Weather: {}".format(_weather))

            _hp_part = "HP {}/{}".format(
                pc_hp if pc_hp is not None else "?",
                max_hp if pc_hp is not None else "?")
            if _cls:
                _parts.append("{}, {}".format(_cls, _hp_part))
            else:
                _parts.append(_hp_part)

            if _is_mage and mana is not None:
                _parts.append("Mana {}/5".format(mana))

            # Same words as the pc_food_desc stat (not "Food: full" vs "stuffed").
            _food_labels = {0: "starving", 1: "hungry", 2: "satisfied"}
            _fl = _food_labels.get(pc_food, "stuffed" if pc_food and pc_food >= 3 else "?")
            _parts.append("Food: {}".format(_fl))

            if _has_gambeson:
                _parts.append("Armor: {}/{}".format(_armor, _max_armor))

            if appearance is not None:
                _parts.append("Appearance: {}/5".format(appearance))

            if _coins is not None:
                _parts.append("Coins: {}".format(_coins))

            stats["_summary"] = " | ".join(_parts)

            return inventory, stats

        def _vnf_apply_inventory_changes(changes):
            """
            Apply inventory modifications only with the operator debug marker.

            Supported actions:
                - add:    Increase item count
                - remove: Decrease item count (min 0)
                - set:    Set item count to specific value

            Example command JSON:
                {
                    "name": "inventory_modify",
                    "args": {
                        "changes": [
                            {"action": "add", "item": "item_rations", "amount": 1},
                            {"action": "set", "item": "item_chicken", "amount": 0}
                        ]
                    }
                }

            The operator debug marker is required independently of logging or
            stat_mode. Internal variables use the stats_modify endpoint instead.
            """
            if not _vnf_operator_debug_enabled():
                return _vnf_refusal("command_not_permitted",
                                    "Inventory modification requires operator debug mode")
            try:
                import numbers
                allowed = _VNF_NATIVE_DICT_TYPE((row["var"], row) for row in
                    _vnf_roadwarden_inventory_catalog() if row["writable"])
                staged = _VNF_NATIVE_DICT_TYPE()
                changed = 0
                for change in changes:
                    action = change.get("action", "")
                    item = change.get("item", "")
                    amount = change.get("amount", 1)
                    if item not in allowed or not hasattr(renpy.store, item):
                        raise ValueError("Unknown inventory item: {}".format(item))
                    if action not in ("add", "remove", "set"):
                        raise ValueError("Unknown inventory action: {}".format(action))
                    current = staged.get(item, getattr(renpy.store, item))
                    if isinstance(current, bool):
                        current = int(current)
                    for count in (current, amount):
                        if isinstance(count, bool) or not isinstance(count, (numbers.Integral, float)) or count < 0 or count != int(count):
                            raise ValueError("Inventory counts must be nonnegative whole numbers")
                    value = (current + amount if action == "add" else
                             max(0, current - amount) if action == "remove" else amount)
                    maximum = allowed[item]["maximum"]
                    if maximum is not None and value > maximum:
                        raise ValueError("Inventory state for {} must be between 0 and {}".format(item, maximum))
                    staged[item] = int(value)
                    changed += abs(current - value)
            except Exception as e:
                # Validation only: nothing is written before the batch passes.
                return _vnf_refusal("invalid_arguments", _vnf_text(e, "Invalid inventory change"))
            for item, value in staged.items():
                setattr(renpy.store, item, value)
            return {"success": True, "message": "Inventory: {} items changed".format(changed)}

        def _vnf_apply_stats_changes(changes):
            """
            Apply stat modifications only with the operator debug marker.

            Once operator debug access is enabled, the stat display mode selects
            which whitelisted variables can be modified:

              Normal mode (vnf_player.stat_mode = "normal"):
                - Core stats only (pc_hp, pc_food, mana, day)

              Debug mode (vnf_player.stat_mode = "debug"):
                - Also allows internal/hidden variables (pc_lies, weather, etc.)

            Example command JSON (normal mode):
                {
                    "name": "stats_modify",
                    "args": {
                        "changes": {
                            "pc_hp": 5,
                            "mana": 3,
                            "pc_food": 2
                        }
                    }
                }

            Example command JSON (debug mode - modify hidden vars):
                {
                    "name": "stats_modify",
                    "args": {
                        "changes": {
                            "pc_lies": 5,
                            "weather": 1,
                            "appearance": 3
                        }
                    }
                }
            """
            if not _vnf_operator_debug_enabled():
                return _vnf_refusal("command_not_permitted",
                                    "Stats modification requires operator debug mode")
            try:
                # Whitelist of modifiable variables with (type, min, max) constraints.
                # None means no clamping (for bools / uncapped values).
                allowed = {
                    "pc_hp": (int, 0, 5 if getattr(renpy.store, "pc_hp_can5", False) else 4),
                    "pc_food": (int, 0, 5),
                    "mana": (int, 0, 5),
                    "day": (int, 0, None),
                }

                # Debug mode: expand whitelist with internal variables
                if getattr(vnf_player, "stat_mode", "normal") == "debug":
                    allowed.update({
                        "pc_lies": (int, 0, None),
                        "pc_battlecounter": (int, 0, None),
                        "weather": (int, 0, None),
                        "appearance": (int, 0, 5),
                        "cleanliness": (int, 0, 3),
                    })

                import numbers
                staged = []
                rejected = []
                for name, value in changes.items():
                    if name not in allowed:
                        rejected.append(name)
                        continue

                    expected_type, lo, hi = allowed[name]
                    if expected_type is bool:
                        if not isinstance(value, bool):
                            raise ValueError("{} must be a boolean".format(name))
                    elif expected_type is int:
                        if (isinstance(value, bool)
                                or not isinstance(value, (numbers.Integral, float))
                                or value != int(value)):
                            raise ValueError("{} must be an integer".format(name))
                        value = int(value)
                        if lo is not None:
                            value = max(lo, value)
                        if hi is not None:
                            value = min(hi, value)
                    staged.append((name, value))
            except Exception as e:
                # Validation only: nothing is written before every value converts.
                return _vnf_refusal("invalid_arguments", _vnf_text(e, "Invalid stat change"))
            if not staged:
                return _vnf_refusal("invalid_arguments", "Stats: rejected {}".format(", ".join(rejected))
                                    if rejected else "No changes applied")
            applied = []
            for name, value in staged:
                setattr(renpy.store, name, value)
                applied.append("{}={}".format(name, value))
            parts = ["set {}".format(", ".join(applied))]
            if rejected:
                parts.append("rejected {}".format(", ".join(rejected)))
            return {"success": True, "message": "Stats: {}".format("; ".join(parts))}

        # To switch modes at runtime, set vnf_player.stat_mode in your game's script:
        #   vnf_player_stat_mode = "debug"  # or "normal"
        # Or use the bridge server to update vnf_player.stat_mode via a command.

        # -------------------------------------------------------------------------
        # Achievement at-unlock line (agent-facing half of the two-audience
        # achievement design, 2026-08-19).
        #
        # Roadwarden grants achievements through Ren'Py's standard module
        # (achievement.grant in screens.rpy). For a user the unlock is a small
        # icon; for an agent it was INVISIBLE — agents' "faring so-so" read
        # came partly from nobody telling the agent it had earned anything.
        # Wrap grant() and push one past-tense narration line per NEW unlock
        # (a fact already earned cannot spoil). The viewer-facing chronicle
        # records the same grant with a day stamp (roadwarden_progress.rpy).
        # -------------------------------------------------------------------------

        def _vnf_rw_achievement_label(ach_id):
            """Best-effort display label from the achievement id."""
            _s = str(ach_id)
            if _s.startswith("achievement_"):
                _s = _s[len("achievement_"):]
            return _s.replace("_", " ").strip().title() or str(ach_id)

        # Keep the original on the module itself so a script reload (Shift+R
        # re-runs init) cannot wrap the wrapper.
        if not hasattr(achievement, "_vnf_orig_grant"):
            achievement._vnf_orig_grant = achievement.grant

        def _vnf_rw_achievement_grant(name, *args, **kwargs):
            _was_new = False
            try:
                _was_new = not achievement.has(name)
            except Exception:
                _was_new = False
            _r = achievement._vnf_orig_grant(name, *args, **kwargs)
            if _was_new:
                try:
                    _label = _vnf_rw_achievement_label(name)
                    _vnf_publish_narration("[Achievement unlocked: {}]".format(_label))
                except Exception:
                    pass
                try:
                    # Chronicle hook lives in the progress mod; degrade
                    # gracefully if that mod is not installed.
                    _rec = getattr(
                        renpy.store, "_vnf_rw_chronicle_achievement", None)
                    if _rec is not None:
                        _rec(str(name), _vnf_rw_achievement_label(name))
                except Exception:
                    pass
            return _r

        achievement.grant = _vnf_rw_achievement_grant

    # Register this observation override after the core and game screens.
init 1000 python:

    if globals().get("_vnf_require_shim_api", lambda *args: False)(1, "Roadwarden"):

        # -- Expose quick_menu HUD buttons (Map, Inventory, Sleep, etc.) --
        # The core shim skips quick_menu to reduce noise, but Roadwarden's
        # HUD has context-sensitive navigation buttons the agent needs.
        _vnf_include_screen("quick_menu")
