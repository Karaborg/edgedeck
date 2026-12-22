# Writing a plugin

Plugins are tiles on the **Apps** page (swipe the middle panel sideways). Tapping a tile opens the
plugin's screen over the middle panel; the round back button returns to the tiles.

## Files

A plugin is a folder in `edgedeck/server/plugins/<id>/` (`<id>`: lowercase letters, digits and `-`):

| File | |
| --- | --- |
| `plugin.json` | `{"id", "name", "description", "version", "icon", "permissions": [...], "default_on": false}` |
| `index.html` | The plugin's screen. |
| `icon.svg` | Tile icon (any file named in `icon`). Add `"icon_desktop": "<app>.desktop"` to show the installed app's real icon instead, with `icon` as the fallback. |
| `backend.py` | Optional. Runs in the EdgeDeck service on the host. |

`permissions` are shown to the user in Settings before they turn the plugin on: `network` (uses the
internet), `apps` (starts or controls apps on this computer), `accounts` (signs in to an online account),
`hooks` (receives events from other programs), `notifications` (reads desktop notifications) and
`hardware` (changes the lighting or fan speeds of devices in this computer).

## The screen

`index.html` runs in a **sandboxed frame**: it can't see EdgeDeck's pages, cookies or token, and it
can't call the service directly. Include the SDK and use `edgedeck.call()`:

```html
<link rel="stylesheet" href="/plugin-sdk.css">   <!-- panel colours, 1rem scales with the panel -->
<script src="/plugin-sdk.js"></script>
<script>
  const result = await edgedeck.call("status", { any: "json" });  // runs backend.handle("status", ...)
  edgedeck.close();                                               // back to the Apps page
</script>
```

Touches inside your screen count as activity for the panel's "back to the main view" timer (the SDK reports them).
The user can also pin your screen (the 📌 under the back button) to keep it open; you don't need to do anything for that.

`edgedeck.openSite(name)` asks the app to show a website over the middle of the panel (a real browser view
with its own sign-in, not inside your sandbox). The sites are a fixed list in `app.py` (`SITES`), and the panel
only lets a plugin open its own: today that is `claude` → claude.ai/code for the Claude Code plugin.

A plugin can be picked as the panel's main view (Settings → Behaviour). It then sits on the first page, and a
sideways swipe inside it goes to the Apps page. The SDK sends those swipes for you, except when the swipe starts on
something that scrolls sideways itself, a slider (`touch-action: none`), a text field, or an element marked
`data-noswipe`. A swipe that starts at the right edge always counts.

The panel relays the call to `POST /api/plugin/<id>/<action>`, taking `<id>` from the frame that sent
it, so a plugin can only reach its own backend.

## The backend

```python
def handle(action, payload, ctx):
    # ctx["data_dir"]: this plugin's own folder for saved data (kept across restarts and updates)
    # ctx["settings"]: this plugin's entry in the config ("plugins": {"<id>": {...}})
    if action == "status":
        return {"ok": True}
    raise ValueError("unknown action")
```

### Popups

A backend can also define `alerts(ctx)`. The panel asks every 5 seconds and shows the first alert as a
popup (a strip that slides down over the top of the middle panel), even when the plugin's screen isn't
open. Swiping it up counts as ✕:

```python
def alerts(ctx):
    return [{"id": "drink", "icon": "💧", "accent": "#60a5fa", "title": "Time for some water",
             "text": "Glasses today: 3 of 8", "actions": [{"id": "drank", "label": "I drank"}]}]
```

Pressing a button calls `handle("alert", {"alert": "<id>", "action": "<button id>"}, ctx)`; the ✕ sends
the action `"close"`. Stop returning the alert once it's handled. See `plugins/water/` and `plugins/reminders/`.

### Working in the background and events from other programs

`start(ctx)`, if a backend has it, runs once when the EdgeDeck service starts (for listeners; return quickly
and use a thread). A plugin with the `"hooks"` permission can also receive events from other programs on
the same computer: they `POST /api/hook/<plugin id>` with the header `X-EdgeDeck-Hook-Key` set to the key
in `config/edgedeck/hook.json` (which also holds the current port), and EdgeDeck calls
`handle("hook", payload, ctx)`. See `plugins/claude/` (its `hook.py`) for a complete example.

### Theme

Plugin screens get the panel's theme colours as CSS variables (`--cpu`, `--gpu`, `--ram`, `--card-rgb`…)
from the SDK. Use `var(--cpu)` (or `color-mix(in srgb, var(--cpu) 20%, transparent)`) for your accent
instead of a fixed colour, and the plugin follows the theme the user picks.

Return anything JSON can hold. Raise an exception to send an error back to `edgedeck.call()`.
Keep long work in a thread and let the screen poll (see `plugins/speedtest/` for a complete example).
Use the Python standard library only, and never store passwords or keys in the config: use the
user's existing sign-in (for example `~/.aws` profiles) or the system keyring.

## The browser demo

`tools/demo/` builds the demo on GitHub Pages: the real panel and plugin screens, with recorded sample
answers instead of the service. `capture.py` records them from a demo profile (never your own),
`build.py` makes the site, and `demo.js` answers the panel's requests. A new plugin shows up there once its
answers are recorded; add its actions to `plugin_calls` in `capture.py`.
