# Plugin guide

Just looking? [All plugins at a glance](https://edgedeck.karaborg.com/plugins/), or open them in the [live demo](https://edgedeck.karaborg.com/demo/).

Plugins live on the **Apps page**: swipe the middle of the panel sideways. Tap a tile to open a
plugin, and the round back button (top left) to go back. All screenshots use sample data.

![Apps page](images/apps.webp)

- **Favourites:** tap the ☆ in a tile's corner. Starred plugins stay at the top of the Apps page.
  You can also star them in Settings → Plugins.
- **Your own order:** hold a tile until the tiles start to wiggle, then drag it to its new place. The
  others slide out of the way. Press **Done** when you're finished. While the tiles wiggle, you can
  pick up any of them without holding first.
- **Back and ✕:** the back button returns to the Apps page. Spotify has a **✕** under the pin, and YouTube
  and Kick one next to their **‹ Back**: it stops the music or video and closes it, so nothing goes on
  playing in the background.
- **Pin:** the 📌 button under the back button keeps the open plugin on the panel. Normally the panel goes
  back to its main view after a while without a touch (Settings → Behaviour); while a plugin is pinned it
  stays, with a glowing ring around it, until you tap the pin again or go back.

  ![A pinned plugin with its glowing ring](images/plugins/pinned.webp)

- **Main view:** any plugin can take the system monitor's place as the panel's first page. Hold a tile
  until they wiggle and tap **Make main view** on it (the current one is marked **Main view**), or choose it in
  Settings → Behaviour → *Main view*. Swipe it sideways for the Apps page; the system monitor then has its own
  tile there. While you're on another page, the main view's plugin pauses its updates.

  ![Macros as the panel's main view](images/plugins/macros-home.webp)

- **Add and remove plugins** in Settings → Plugins, or tap **Add plugins** at the end of the Apps page. Each one
  says what it needs first (the internet, starting apps, an account). Removing one keeps what it saved unless you
  ask to delete that too.
- **The same everywhere:** every plugin screen follows the panel's theme, with its name and a few page
  buttons on top. Settings a plugin needs only once in a while (Calendar's calendars, for example) open from
  the ⚙ button in a panel that slides in from the right, so the screen shows only what you use.
- **Popups:** some plugins show a popup (a reminder, a calendar event, a new notification), even when
  their screen isn't open. Like a phone notification, it slides down as a thin strip over the top of the
  middle panel (on usual and upright monitors, over the top of the screen). Answer it with its buttons, or
  close it with ✕ or by swiping it back up. A short chime plays when one comes down: change its volume,
  pick your own sound (MP3, Ogg, WAV, FLAC), or turn it off in Settings → Behaviour.

  ![A popup sliding down over the panel](images/popup.webp)

- **Beside the player:** while YouTube, Kick or Spotify is open, the card above the quick actions gets an
  extra page: the **comments** of the YouTube video (it opens by itself with a new video), the Kick stream's
  **live chat**, or the playing song's **lyrics** (in time with the song when the lyrics have timings; from
  [LRCLIB](https://lrclib.net), a free and open lyrics library). Swipe sideways to get back to the player; leaving
  the plugin takes the page away and the card goes back to the player.
  Turn it off in Settings → *Card above the quick actions*. Comments and chat are read from the page you have
  open, the way the page reads them itself; EdgeDeck never posts, likes or writes anything.
- **Websites on the panel:** Claude Code, YouTube and Discord show the real website over the middle of the
  panel, drawn by the app. Each site may only open its own pages (and its sign-in page); other links go to
  your normal browser. They get sound, but no camera, microphone, location or notifications. Pages are laid
  out a little zoomed out, as on a wider screen, so sites keep their full layout (Kick keeps its chat).
  **⛶ Full screen** on the bar fills the middle of the panel with the page's video (no bar, no page around
  it); the clock, buttons and the card beside it stay. Tap it once to come back. (A site's own full-screen
  button hides too quickly to hit on a touch screen, and would take the whole screen.) Sign-ins stay
  between restarts. While one is open, the panel doesn't go back to its main view by itself.
  **A quick look:** swipe up on the site's bar, tap **⌃ Apps** on it, or tap the handle at its bottom, and the
  site slides away while it keeps playing; the apps page is there to open anything, say Finance or Steam. In
  full screen, swipe up anywhere on the video, or tap the faint handle at its bottom. The player card and the
  chat beside it stay. Unless you pin what you opened, the site slides back after 20 seconds untouched, or at
  once with **▾** at the top or a swipe down.
  A site you closed and that plays nothing is unloaded after 10 minutes, so it doesn't keep using memory; your
  sign-in stays and the page loads again next time. A site's page can only go to that site's own addresses,
  even through a redirect: the panel shows no address bar, so a look-alike sign-in page couldn't be told apart.

Your passwords, keys and links stay on your computer, in the plugin's own folder under
`~/.var/app/io.github.karaborg.EdgeDeck/config/edgedeck/plugins/`, and never go into exported settings.

---

## Audio

![Audio plugin](images/plugins/audio.webp)

Three columns: **speakers and headphones**, **apps playing**, and **microphones**. Each device has its own
volume slider and mute button; tap a device's name to use it (the one in use is marked, and apps that are
playing move to a new output too). Each app playing sound has its own volume and mute, and **Plays on** sends
it to another output. Devices that aren't plugged in are folded away under "*n* not plugged in"; tap it to see
them.

Needs: PipeWire or PulseAudio (`pactl`), which every desktop has.

## AWS

![AWS plugin with a sample account](images/plugins/aws.webp)

A live diagram of your AWS account: VPCs, subnets, EC2 instances and load balancers, and who can reach
whom. It is **read-only by default**. Setup, the permissions it needs and the optional actions are in
[AWS.md](AWS.md).

## Calendar

![Calendar plugin](images/plugins/calendar.webp)

The month on the left (dots on busy days, today in the theme's colour), events on the right. Tap a day for
its events; **‹ What's coming up** (or tapping the day again) goes back. Upcoming events also show beside the
clock, and a popup comes before each one.

**Calendars and settings** (the ⚙ button): your calendars, adding one, and how long before an event its
popup comes (or off). **Add a calendar:** paste its iCal link and give it a name.

- **Google Calendar:** on calendar.google.com open Settings → your calendar →
  **Secret address in iCal format**, and copy it.
- **Outlook, iCloud, Nextcloud:** use the calendar's "publish" or "share" link.

It only reads your calendars; it never changes them. The ⟳ button fetches them again (it also does
every 15 minutes); beside it, when it last did.

## Claude Code

![Claude Code plugin](images/plugins/claude.webp)

Your [Claude Code](https://claude.com/claude-code) sessions at a glance: which project, what you asked
last, what Claude answered, and whether it is working, done, or waiting for you. Next to them, your
5-hour and weekly usage limits.

![A permission request on the panel](images/plugins/claude-permission.webp)

When Claude asks to run something, a popup shows the command with **Deny** and **Allow**. Only your
tap answers it: if you don't tap (you choose how long it waits), or EdgeDeck isn't running, Claude Code
asks you on the computer as usual.

**Set it up:** press **Connect to Claude Code**. It adds EdgeDeck's hook to `~/.claude/settings.json`
(a backup is saved next to it as `settings.json.edgedeck-backup`) and a status line that reads your
usage limits. If you already have a status line, it keeps showing it. Start new sessions (or restart
open ones) to see them. **Disconnect** takes it all out again.

- Usage limits come from Claude Code's status line, so they show for Pro and Max plans in the
  terminal. The Claude desktop app doesn't run a status line.
- **Continue a conversation on the panel:** turn on **Remote Control** for the session in the Claude
  app, then press **Open claude.ai/code**. The page opens over the middle of the panel; sign in once
  and it stays signed in. Tap the page to type with your keyboard. **Back** returns to EdgeDeck.
- Popups when Claude waits for you, or finishes, can be turned on or off.

## Cooling

![Cooling plugin](images/plugins/cooling.webp)

Temperatures and fan speeds, read straight from the kernel's sensors, no setup needed: the CPU, an AIO
cooler's coolant, pump and fan (NZXT Kraken, Corsair and others), the motherboard's fan headers, each RAM
stick and each drive. Colours turn yellow, then red, as something gets hot.

**Changing speeds** needs [liquidctl](https://github.com/liquidctl/liquidctl) (free) and its udev rules, so
it may use the cooler without root. Then pick **Silent**, **Balanced** or **Performance** (curves the cooler
follows by itself, by its liquid temperature) or **Fixed** pump and fan speeds, on one bar; Fixed shows a
slider each and **Apply**. The pump never goes below half speed. EdgeDeck sets your choice again after each restart, as coolers forget it when the power goes off.

**Pump screen:** on a Kraken with a screen (Z3, 2023, Elite). A round **preview** on the left shows what the
pump shows now; beside it, what to show (**Liquid**, **CPU + GPU**, **Picture**) and the tools for your own.

- **Liquid temperature:** the cooler's own screen.
- **CPU + GPU:** a dial like NZXT's: the left half fills with the CPU's temperature, the right half with the
  GPU's, thin inner rings show how busy each is, the liquid temperature under them. Read every second; when a
  number moves, the dial glides to it over a few frames (and draws nothing while nothing changes).
- **Picture** (**Choose file…**): your own picture, animated GIF or short MP4 / WebM video. **From a link…**: paste
  its link (or tap **Paste** for the link you copied on your computer), then **Send** or Enter. Links must be
  https, up to 15 MB. A video becomes a 10-second looping GIF (with ffmpeg). **Find GIFs ↗** opens a gallery
  of Kraken designs in your browser to copy a link from; only use pictures you may use. The line under the
  buttons says how far it got (downloading, converting, sending).
- **Turn ⟳** and **Light** set the screen's orientation and brightness.

The dial and GIFs are drawn by a small helper that runs with liquidctl's own Python (liquidctl installed
with Homebrew, pipx or your distro has it). On a Kraken 2023 with firmware 2.x, which can't take a GIF in
one go, it plays the GIF frame by frame, as NZXT CAM does; that uses a little CPU while it plays.

The motherboard's own fan headers stay with the BIOS, or with a fan tool like CoolerControl: changing them
needs root, which EdgeDeck never asks for.

## Discord

Discord's own web app over the middle of the panel: your servers, channels, chats and DMs. Sign in on
Discord's page, most easily with the QR code and the Discord app on your phone; EdgeDeck never sees your
password. **‹ Back** goes straight to the panel's main view.
Opening the plugin also starts the **Discord app** on this computer in the background (minimized), if it isn't
running yet, because voice channels have to run there: the web engine EdgeDeck runs in (WebKitGTK from the Flatpak runtime)
is built without WebRTC, which Discord's voice needs, so the panel has no microphone or speaker controls there.
EdgeDeck doesn't use a "self-bot" or any unofficial API, which Discord's rules forbid.

## DNS leak test

![DNS leak test plugin](images/plugins/dnsleak.webp)

Shows which DNS servers really answer your lookups, with their provider and country, next to your
public IP. Use it to check that a VPN or your own DNS (for example Pi-hole) isn't bypassed. It uses the
public test service at bash.ws.

## Finance

![Finance plugin](images/plugins/finance.webp)

Prices with how they moved, each with a small chart. **Edit** to pick what to follow and their order:

- **Turkey:** dollar, euro, pound and Swiss franc in lira, gram, quarter, half, full and Republic gold,
  silver, and BIST 100 (from Truncgil).
- **World:** EUR/USD, GBP/USD, USD/JPY and more (the European Central Bank's daily rates, 30-day charts),
  and gold per ounce.
- **Crypto:** Bitcoin, Ethereum, Solana and others from Binance, with 24-hour charts.
- **Something else:** any two currencies (like EUR/JPY) or any coin on Binance by its short code.

No account needed. Prices can be a few minutes late. When a source has a bad moment, the card keeps the
last price (marked "as of …") and says why. Not investment advice.

## Game stats

![Game stats plugin](images/plugins/gamestats.webp)

Match history, ranks and stats for Valorant (and League, CS2, Fortnite…) on **Blitz** or **Tracker.gg**,
their own sites over the middle of the panel: tap one of the two big cards. Sign in with Riot there to see your
own profile. The last one you used is marked, and **Open the one I used last right away** skips this screen
next time. (Blitz's desktop app with its in-game overlay is Windows only; its website has the same stats.)

## Kick

![Kick on the panel with the stream's live chat beside the player (demo: a sample stream)](images/plugins/kick.webp)

Kick's own site over the middle of the panel, opening on **Following**: the channels you follow, who's live,
and their chat once you sign in on Kick's page. (It starts there rather than on Kick's home page, which Kick's
servers sometimes take a minute or two to send when you're signed in.) The stream's **live chat** also comes up
beside the player, on the card above the quick actions, so the video can take the whole middle. **‹ Back** goes
straight to the main view; the stream goes on playing, or pauses, as Settings → Behaviour → *When you leave
YouTube or another website on the panel* says.

## Leagues

![Leagues plugin](images/plugins/leagues.webp)

The table on the left, matches from three days ago to next week in the middle (live scores in red),
and your teams on the right with their next match and last five results.

**Edit** to choose the leagues (Süper Lig, Premier League, LaLiga, Serie A, Bundesliga, Ligue 1,
Eredivisie, Primeira Liga, MLS, the Champions, Europa and Conference League, NBA, WNBA, NFL, NHL) and
to follow teams. When a followed team's match starts, a popup tells you. Data comes from ESPN's public
scoreboards, no account needed.

## Lighting

![Lighting plugin](images/plugins/lighting.webp)

RGB through [OpenRGB](https://openrgb.org) (free), which knows motherboards (ASUS Aura, MSI Mystic Light,
Gigabyte RGB Fusion, ASRock), RAM (Corsair, G.Skill, Kingston…), coolers, fans, keyboards, mice and more.
EdgeDeck talks to OpenRGB's SDK server on this computer and never touches the hardware itself.

- **Your devices on a stage** across the top: each one as a simple shape (RAM sticks, motherboard, mouse,
  mouse pad…) in its colours, moving like its effect, with its name and effect under it. Tap one to change
  only it, or **All devices** for everything at once.
- **Effects** from each device (Static, Breathing, Rainbow, Rain…), a **colour** from the swatches or the hue
  slider (while an effect with its own colours runs, the colour recolours that effect; effects with two
  colours, like Rain, show **1** and **2** to pick which one you're setting), **brightness** and **speed** when the effect has them, and a **part** of the device (a zone).
- **The profile bar** at the bottom: **Save “…”** keeps every light as it is now: in the profile in use
  (*Default* at first), as what EdgeDeck sets at every start, and in the devices that can store it themselves
  (then it stays even without EdgeDeck). **+ New** saves it under a new name. Profiles load with one tap (yours,
  and OpenRGB's own); ✕ on the one in use, tapped twice, deletes it. **Lights off** (top right) turns
  everything off.
- **Your colours stay.** Many devices (most Logitech mice, pads and headsets) can't store a colour. EdgeDeck
  remembers what you last set on each one (by its name, maker and serial) and sets it again when OpenRGB
  starts, when the device shows up, and after a receiver is plugged into another port: it asks OpenRGB to look
  for devices again by itself. **Look for devices again** (top right) does it by hand (OpenRGB 1.0 or later).
- **Solaar** set to control a light too (*LED Control* on)? The page says so: the two overwrite each other.

Setup: install OpenRGB, then start its SDK server (in OpenRGB: *SDK Server → Start Server*, or the
**Start OpenRGB** button). Once you've set a colour here, EdgeDeck starts OpenRGB by itself at login. A device missing means OpenRGB can't reach it yet: it needs its
udev rules (and for RAM, the SMBus `i2c` access); see OpenRGB's Linux setup page.

## Macros

![Macros plugin](images/plugins/macros.webp)

Stream Deck style buttons. Each one does its steps in order: **keys** (a shortcut like Ctrl + Shift + R, F13–F24
too), **text** (typed by pasting, so Turkish and other letters come out right, and marked as sensitive so clipboard
history leaves it out; *In a terminal* uses Ctrl + Shift + V), **open an app**, **open a link**, **run a
command**, **media keys**, an **EdgeDeck action** (mute the mic, switch speakers, screenshot, screens off, lock)
or a short **wait**. Each button shows a thin line icon in its own colour and what it does under its name;
while it runs, a light goes round its edge.

Tap ✎ to edit: tap a button to change its name, colour, icon (line icons or an emoji) and steps, **Try it**,
move it with ‹ ›, or **+ New button**. Names and text are typed with your own keyboard. **＋** adds a page;
tapping the page in use renames it. Buttons stay square and grow to fill the space, so it looks good as the
panel's main view.

**On the quick actions:** any macro button can also sit with the quick actions at the bottom right of the
panel: Settings → Quick actions → **+ *its name***. It keeps its icon and colour there.

Keys and text go through a virtual keyboard EdgeDeck makes in `/dev/uinput`, into the window in front.
That needs write access to `/dev/uinput` (most desktops give it to the signed-in user; if a button says it
can't, see your distro's uinput or ydotool setup).

## Notifications

![Notifications plugin](images/plugins/notifications.webp)

Your desktop notifications on the panel: a popup for each new one, and a list of recent ones. Tap an
app's name under **Apps** to stop its popups (it still shows in the list). Notifications stay in memory
only; nothing is written to disk.

![A notification popup on the panel](images/plugins/notifications-popup.webp)

Normally EdgeDeck only listens: your desktop keeps showing notifications as before. If nothing on your
computer shows notifications at all (for example the notifications item was removed from the KDE system
tray), the plugin offers **Show them on the panel**: EdgeDeck then becomes the app that shows them.

Needs: PyGObject (`python3-gobject`) on the system.

## OBS

![OBS plugin, laid out like OBS Studio](images/plugins/obs.webp)

Laid out like OBS Studio's own window, so there's nothing new to learn:

- **The preview** of the program on top (refreshed every couple of seconds).
- **Scenes:** tap one to switch to it; the current one is highlighted, as in OBS.
- **Sources** of the current scene, with OBS's eye to show or hide each.
- **Audio Mixer:** each audio source with its level meter, a fader (in dB) and mute.
- **Controls:** **Start Streaming**, **Start Recording** (with pause beside it) and **Start Virtual Camera**.
  Stopping a stream or a recording needs a 1-second hold, so a stray touch can't end it.
- **The status bar** at the bottom: live and recording time, CPU, frame rate and dropped frames.

In OBS, turn on **Tools → WebSocket Server Settings → Enable WebSocket server**. EdgeDeck reads
the port and password from OBS's own settings, so there's nothing else to enter. If OBS isn't running,
the plugin can start it.

## Pi-hole

![Pi-hole plugin](images/plugins/pihole.webp)

Today's queries, how many were blocked and the share, the last 24 hours as a chart, the most blocked
domains and the devices asking most (by name and IP). **Hold to clear logs** empties Pi-hole's query log
(it can't be undone, so it needs a 1.5-second press).

**Set it up:** enter your Pi-hole's address and the password of its web page. Works with Pi-hole 6.

## Reminders

![Reminders plugin](images/plugins/reminders.webp)

Your own popups: after a countdown (for example 25 minutes), or at a clock time on a day you pick:
once, or every day, week, month or year. A monthly reminder on the 31st comes on the last day of shorter
months, and a yearly one on 29 February comes on the 28th in other years. The next two reminders due
within a day also show beside the clock.

**Making one:** type what to remember, then choose **In a while** (one tap on 5 min … 2 h starts the
countdown) or **At a time** (a time and a day, how often, then **Add**). Your reminders are on the right with
how long is left.

**Also warn me before:** set it with − and + (off, or from a minute up to a week). A first popup then comes
that long before ("In 5 min · at 17:00"), and the reminder itself still comes on time. Repeating reminders
warn before each time.

## Servers

![Servers plugin](images/plugins/servers.webp)

Health of your own machines (Raspberry Pi, NAS, home server): CPU, memory, temperature, disk, load and
uptime, and on a Raspberry Pi its under-voltage and throttling warnings. A popup comes when one stops
answering or runs hot.

**+ Add device**, then either:

- **SSH:** address, user, and a password, a key file, or your SSH agent. EdgeDeck runs one small
  read-only script; it installs nothing and keeps its own known-hosts file, so your `~/.ssh` isn't changed.
- **node_exporter:** if the machine already runs Prometheus' node_exporter, just its address.

## Speed test

![Speed test plugin](images/plugins/speedtest.webp)

Ping, download and upload of your internet connection against Cloudflare's speed test, with a rating
for each and a history. No account needed.

## Spotify

![Spotify plugin](images/plugins/spotify.webp)

A Spotify screen for the panel: what's playing with its cover, seek bar, shuffle, repeat, volume and the
device it plays on, and next to it your **Playlists**, followed **Podcasts**, saved **Albums**, **Liked**
songs, **Recent** plays, the **Queue** and **Search** with an on-screen keyboard. Tap a song to play it in
its playlist or album, or ＋ to add it to the queue.

It uses Spotify's own Web API with **your own free Spotify app**, so nobody else's key is involved:

1. On your computer, open [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard),
   sign in and **Create app** (any name).
2. Add the **Redirect URI** `http://127.0.0.1:47823/callback`, tick **Web API**, and save.
3. Paste the app's **Client ID** on the panel, then **Sign in with Spotify**: Spotify's page opens in your
   browser. EdgeDeck never sees your password and has no client secret (it signs in with PKCE).

The sign-in stays in the plugin's folder (0600). Controlling playback needs Spotify **Premium** (Spotify's
rule). A song you start plays on **this computer**: the Spotify app here, started in the background if it
isn't open (minimized, on KDE Plasma), even when your phone or a TV is listed too. Once you move the music
elsewhere yourself, it stays there while it plays. Tap the device line under the player
to move the music to your phone or a speaker, or to start Spotify on this computer yourself.

## Steam

![Steam plugin (demo: sample games)](images/plugins/steam.webp)

Your installed games as big covers, most recently played first (or most played). Tap a cover to start
the game; the one you're playing is marked. Games that are updating show their progress. It reads
Steam's own files, so there's no sign-in.

**Search:** tap the search box and type on the keyboard that opens on the panel (or on your computer's
keyboard). A few letters of each word are enough: "dark s" finds the Dark Souls games, and initials work
too ("ds3", "bg3"). Press Enter when only one game is left to start it.

## Water reminder

![Water reminder plugin](images/plugins/water.webp)

A gentle popup to drink some water every so often (choose the interval) during the hours you pick, and
a glass counter for the day. On the popup, **I drank** counts a glass, **In 15 min** asks again in 15
minutes, and ✕ leaves you alone until the next reminder. Right after you turn the computer on or wake it
up, it doesn't ask straight away: it starts counting from then.

## YouTube

![YouTube plugin](images/plugins/youtube.webp)

YouTube's own site over the middle of the panel: search, your subscriptions and playlists once you sign in
with Google on YouTube's page. **‹ Back** goes to the Apps page; **✕** next to it closes YouTube for good. The video keeps its place
and goes on playing (stop it from the media card), or pauses: Settings → Behaviour → *When you leave YouTube
or another website on the panel*. While a site is open, the panel doesn't go back to its main view by itself.
