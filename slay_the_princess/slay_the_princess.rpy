## Slay the Princess defaults for vnflight.
##
## Keep this file runtime-driven: it changes vnflight defaults only and reads
## no game state.

init -989 python:
    if globals().get("_vnf_require_shim_api", lambda *args: False)(1, "Slay the Princess"):

        # In this game a forced single option is meant to be pressed by the
        # player. Offer it as a numbered choice instead of
        # taking it; auto_skip(enabled=true) turns auto-taking back on.
        vnf_player.auto_skip_single_choice = False
