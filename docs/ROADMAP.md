# Roadmap

Ideas for future versions. Nothing here is promised yet.

## Windows and macOS

Separate builds next to the Linux Flatpak on each release.

## Plugins: a swipeable apps page in the middle panel

Swipe the big middle panel (CPU / GPU / RAM) sideways to an **Apps** page, the same way the media card
swipes to Devices. Each tile on that page is a plugin. Tapping a tile opens the plugin full-panel; a
back gesture returns.

- **Plugin shape:** a folder with a small manifest (name, icon, needed permissions), a web view for the
  panel (HTML/JS, like the rest of EdgeDeck), and an optional host-side Python part for data and actions.
- **Plugin settings** in the Settings window, per plugin.
- **Safety:** plugins only get what their manifest asks for, shown to the user before enabling.
  Destructive actions always need a hold plus a confirmation on the panel.

### First plugin idea: AWS

A live "diagram" view of your AWS account instead of tables, as if drawn in draw.io:

- VPCs and subnets as boxes, EC2 instances inside them, security groups as badges, and arrows for
  what can talk to what (security group rules, load balancers → targets).
- Colour for state (running, stopped, unhealthy) and a small CPU sparkline per instance.
- Hold an instance for actions: start, stop, reboot, terminate (terminate needs an extra confirmation).
- Credentials come from the user's existing AWS setup (`~/.aws` profiles / SSO), never stored in
  EdgeDeck's own config. A read-only IAM policy is recommended; actions are only offered when the
  profile allows them.

### More plugin ideas

Each would be a tile on the Apps page and fill the middle panel when opened.

| Plugin | What it does | How it could work, and what to watch out for |
| --- | --- | --- |
| **YouTube** | Browse, search and play videos; "full screen" fills the whole middle panel. | Open YouTube's own site in a built-in web view with a touch-friendly frame. Signing in with Google inside an embedded browser is often blocked by Google, so it may have to work without an account, or sign in through a normal browser window first. |
| **OBS** | Scenes, start/stop recording and streaming, mic/desktop audio mute, stream health. | OBS has a built-in WebSocket API (Tools → WebSocket Server Settings); the user enters its password once. |
| **Spotify** | Library, playlists, search and queue, beyond today's play/pause. | Playback control already works through MPRIS. Browsing needs the Spotify Web API with the user's own sign-in (OAuth). |
| **Discord** | Mute, deafen, see who is in your voice channel. | Discord has no open API for controlling the desktop app; its local RPC needs an approved app. Realistic first step: mute/deafen and leave via Discord's keybinds, plus a view of the voice channel where possible. |
| **Claude / OpenAI chat** | A chat on the panel. | Uses the user's own API key, kept in the system keyring (not in EdgeDeck's config). Typing on a touch panel needs either the physical keyboard or a built-in on-screen keyboard (EdgeDeck's own, so the system one can stay off); voice input is a nice extra. |
| **Speed test** | Download, upload and ping, with a history graph. | Runs from the host service against a public speed-test service (e.g. Cloudflare's), no account needed. |
