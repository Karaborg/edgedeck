# Writing a plugin

Plugins are tiles on the **Apps** page (swipe the middle panel sideways). Tapping a tile opens the
plugin's screen over the middle panel; the round back button returns to the tiles.

## Files

A plugin is a folder in `edgedeck/server/plugins/<id>/` (`<id>`: lowercase letters, digits and `-`):

| File | |
| --- | --- |
| `plugin.json` | `{"id", "name", "description", "version", "category", "icon", "permissions": [...], "default_on": false}` |
| `index.html` | The plugin's screen. |
| `icon.svg` | Tile icon (any file named in `icon`). Add `"icon_desktop": "<app>.desktop"` to show the installed app's real icon instead, with `icon` as the fallback. |
| `backend.py` | Optional. Runs in the EdgeDeck service on the host. |

People add plugins in Settings → Plugins. `category` is the group it's listed in there: `Media`, `Games`,
`Everyday`, `This computer`, `Network` or `Developer`. Optional: `goes_with`, a list of desktop files
(`"steam.desktop"`) or programs (`"cmd:claude"`): on computers that have one of them the plugin is suggested first;
and `on_remove`, a sentence for the question before removing it, if that changes something outside EdgeDeck.
`default_on` is only for the few plugins a new user starts with.

`permissions` are shown to the user in Settings before they add the plugin: `network` (uses the
internet), `apps` (starts or controls apps on this computer), `accounts` (signs in to an online account),
`hooks` (receives events from other programs), `notifications` (reads desktop notifications),
`hardware` (changes the lighting or fan speeds of devices in this computer), `keyboard` (presses keys and
types text, as a keyboard would) and `commands` (runs commands the user set up).

## The screen

`index.html` runs in a **sandboxed frame**: it can't see EdgeDeck's pages, cookies or token, and it
can't call the service directly. Include the SDK and use `edgedeck.call()`:

```html
<link rel="stylesheet" href="/plugin-sdk.css">   <!-- panel colours, 1rem scales with the panel -->
<script src="/plugin-sdk.js"></script>
<script>
  const result = await edgedeck.call("status", { any: "json" });  // runs backend.handle("status", ...)
  img.src = edgedeck.icon("org.mozilla.firefox.desktop");         // an app's icon, or one from the icon theme: icon("firefox")
  edgedeck.close();                                               // back to the Apps page
</script>
```

Touches inside your screen count as activity for the panel's "back to the main view" timer (the SDK reports them).
The user can also pin your screen (the 📌 under the back button) to keep it open; you don't need to do anything for that.

`edgedeck.openSite(name)` asks the app to show a website over the middle of the panel (a real browser view
with its own sign-in, not inside your sandbox). The sites are a fixed list in `app.py` (`SITES`: claude.ai/code,
YouTube, Discord, Kick, Blitz, Tracker.gg), and the panel only lets a plugin open its own.

A plugin can be picked as the panel's main view (Settings → Behaviour, or **Make main view** on its tile). It
then sits on the first page (its page gets the `#home` hash and the `home` class on `<html>`: there's no ‹ Back,
so the left gap goes), and a sideways swipe inside it goes to the Apps page. While the panel shows another page,
the SDK holds your `setInterval` timers, so a main view nobody sees doesn't keep polling. The SDK sends those swipes for you, except when the swipe starts on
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
    return [{"id": "drink", "accent": "#60a5fa", "title": "Time for some water",
             "text": "Glasses today: 3 of 8", "actions": [{"id": "drank", "label": "I drank"}]}]
```

The popup shows your plugin's icon; add `"icon": "💧"` to show an emoji instead. Pressing a button calls
`handle("alert", {"alert": "<id>", "action": "<button id>"}, ctx)`; the ✕ sends
the action `"close"`. Stop returning the alert once it's handled. See `plugins/water/` and `plugins/reminders/`.

### Saving data

Requests come in several at a time, so save through `store` (part of the service): change a file under its lock,
and it is replaced in one step, private to the user, with a damaged file put aside instead of overwritten.

```python
import store
path = os.path.join(ctx["data_dir"], "mine.json")
with store.lock(path):              # nothing slow in here (no network)
    data = store.read(path, {}, dict)
    data["count"] = data.get("count", 0) + 1
    store.write(path, data)
```

### Working in the background and events from other programs

`start(ctx)`, if a backend has it, runs when the EdgeDeck service starts and when the plugin is added (for
listeners; return quickly and use a thread). `stop(ctx)` runs when the plugin is removed: end your threads, and put
back anything you changed outside your own folder. It can run more than once, and always runs before the user's
saved data is deleted. `resume(ctx)`, if a backend has it, runs each time the computer wakes from sleep: set
devices up again there, their connection may be stale. A plugin with the `"hooks"` permission can also receive events from other programs on
the same computer: they `POST /api/hook/<plugin id>` with the header `X-EdgeDeck-Hook-Key` set to the key
in `config/edgedeck/hook.json` (which also holds the current port), and EdgeDeck calls
`handle("hook", payload, ctx)`. See `plugins/claude/` (its `hook.py`) for a complete example.

### Layout, controls and theme

`plugin-sdk.css` has one set of pieces (Audio, Cooling, Lighting, Calendar and Reminders are built with them), so plugins look and work alike and follow the
theme (the panel sends `--cpu`, `--gpu`, `--glow1…5` and `--card-rgb`; `--accent` is the theme's main colour):

```html
<body class="ed">
  <header class="ed-top"><h1>My plugin</h1><div class="ed-actions">
    <button class="ed-icon" data-sheet="settings" aria-label="Settings">⚙</button></div></header>
  <main class="ed-main">…what the plugin shows…</main>
  <aside class="ed-sheet" id="settings" hidden><div class="ed-sheet-box">
    <header><b>Settings</b><button class="ed-icon" data-close>✕</button></header>
    …options used once in a while…</div></aside>
</body>
```

| Piece | For |
| --- | --- |
| `ed-top`, `ed-actions` | The name, and a few buttons for the whole page on the right. |
| `ed-main`, `ed-col`, `ed-scroll`, `ed-label` | The page's columns (set `grid-template-columns`), a column, a scrolling list, a section label. |
| `ed-btn` (`sm`, `primary`, `ghost`), `ed-icon` | Buttons, all one height; round icon buttons. |
| `ed-seg` | One choice out of a few (put `.on` on the chosen button). |
| `ed-chips` + `ed-chip` | One choice out of many. |
| `ed-slider` (or `input.ed-range`) | A slider that fills in the theme's colour; the SDK keeps `--p` up to date. |
| `ed-switch` in an `ed-opt` row | On/off with its label. |
| `ed-list` + `ed-row` (`ed-t` with `b` and `small`) | List rows; `.on` marks the chosen one. |
| `ed-empty` | A screen with nothing to show yet (an icon, a sentence, a button). |
| `ed-sheet` | Rarely used settings: a `data-sheet="<id>"` button opens it, ✕, the dimmed part or Escape closes it. |

Use `var(--accent)` (or `color-mix(in srgb, var(--accent) 20%, transparent)`) instead of a fixed colour.
Boxes inside the page are a faint fill (`var(--surface)`), not outlines. A plugin for a well-known program
may look like that program instead (the OBS plugin has OBS Studio's docks and colours), so it feels familiar.

Return anything JSON can hold. Raise an exception to send an error back to `edgedeck.call()`.
Keep long work in a thread and let the screen poll (see `plugins/speedtest/` for a complete example).
Use the Python standard library only, and never store passwords or keys in the config: use the
user's existing sign-in (for example `~/.aws` profiles) or the system keyring.

## The browser demo

`tools/demo/` builds the demo on GitHub Pages: the real panel and plugin screens, with recorded sample
answers instead of the service. `capture.py` records them from a demo profile (never your own),
`build.py` makes the site, and `demo.js` answers the panel's requests. Plugins that need an account or a
program running (Spotify, OBS, Steam, Pi-hole…) answer with made-up samples from `demo-extra.js` and
`demo-more.js`. A new plugin shows up once its answers are recorded (add its actions to `plugin_calls` in
`capture.py`) or written there.

The screenshots in the docs come from the demo too: `docshots.py` lists them and `shoot.py` takes them with
WebKit at an exact size (see their headers), so they can be retaken after a change.
