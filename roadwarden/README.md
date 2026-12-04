# Roadwarden

Unofficial adapters for Roadwarden (GOG build, Ren'Py 7.5.2, Python 2). See the notice for commercial-game adapters in the top-level README.

- `roadwarden.rpy` (installed as `vnf_inventory_stats.rpy`): renames the game's menu buttons to what they open (inventory, character sheet, journal), filters bookkeeping labels out of the scraped text, exposes inventory and character stats (the `info` tool shows them as STATS/Character and STATS/Time and place, with display names for the game's variable names), registers the overlay and shop screens, labels map travel controls (the MAP and NAVIGATION sections are never folded in replies), and provides the `inventory_scan` command and `after_input_text` confirmation hook.
- `roadwarden_progress.rpy` (installed as `vnf_roadwarden_progress.rpy`): day and quest progress for the `progress` verb.

## Shim compatibility

Both adapters declare and check Python shim API revision 3. Install them with
the matching core/shim. The post-input Confirm click uses the supported queue
helper with a locator captured from the actual Confirm widget and native screen.
Install this adapter with the matching core/shim update: `after_input_text` owns
the deferred command receipt, distinct from the input delivery and agent acts.
The client reports `auto_confirmed` only after the click completes successfully.
A changed or blocked target reports the command's refusal; a deadline without a
terminal result is explicitly unconfirmed. Neither case automatically repeats
the input or click.
`inventory_scan` clicks the visible item and Back controls through the native
executor, then reports one terminal result for the whole scan. It stops on a
changed context, timeline, disabled control or ambiguous navigation button.
Cancellation stops remaining clicks; it does not restore game fields or undo
already completed navigation. A partial result identifies whether earlier
steps ran. The observer never writes inventory or UI fields directly.
Label tracking uses the shim callback registry, including on Ren'Py 6 and 7.

## Inventory observation and debug edits

The inventory (the `info` tool's INVENTORY block) follows the game's visible inventory categories. Scholar
ingredients remain grouped; the disabled Teeth Set icon is not emitted as an
independent visible item. Screen selectors may be aliases or groups: for example,
`eudociaflower` opens Snake Bait and `furs` groups existing skins and furs. Those
selectors do not add duplicate possessions or grant write access. Observation
reads current state without requiring the inventory screen to stay open.

`inventory_modify` and `stats_modify` require the operator debug marker, including
when their adapter hooks are called directly. Logging debug and `stat_mode` alone
do not authorize writes. The observed catalog and the writable debug domain are
independent; new observation entries remain read-only pending verified bounds.
Entries with no verified numeric quantity are shown as presence only; uncertain
categories are left unassigned.
