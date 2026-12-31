# Settings guide

Open the settings window from your app menu (**EdgeDeck**) or the tray icon next to the clock. Change
what you like, then press **Save** at the top right: the panel updates right away. **Check for updates**
installs a newer version, and **Quit EdgeDeck** stops the panel until you start it again.

Settings are saved in `~/.var/app/io.github.karaborg.EdgeDeck/config/edgedeck/config.json` and stay
there across restarts and updates. The screenshots use sample data.

## Panel screen, app buttons and quick actions

![Panel screen, app buttons and quick actions](images/settings/settings-1.webp)

**Panel screen.** The screen that shows the panel. It fills the whole screen, so pick your small touch
screen (like a Xeneon Edge), not the monitor you work on. EdgeDeck guesses it for you the first time.
**Don't show the panel** hides it without quitting.

**Orientation.** Turned your screen upright? Pick a Portrait option and press Save: on KDE Plasma
EdgeDeck rotates the screen, and the panel stacks vertically. If it comes out the wrong way round, pick
the other Portrait. **Automatic** keeps the rotation System Settings uses.

**App buttons.** Up to 8 apps from your app menu, shown under the weather. Tap a button on the panel to
open the app, bring it to the front if it's open, or minimize it if it's already in front (KDE Plasma),
and hold it to close the app. A green dot shows
which apps are running. Use the arrows to change the order and ✕ to remove one.

**Quick actions.** Up to 8 buttons at the bottom right: mute the mic, switch the audio output, take a
screenshot, turn the screens off, lock, play/pause, sleep, restart, shut down and restart to Windows. Choose **Tap** or
**Hold** for each: Hold needs a 1-second press, so a stray touch does nothing (Sleep, Restart, Shut
down and Windows use Hold unless you change them). **Add your own command** makes a button that runs any command,
with a label of your choice. With the Macros plugin on, each of its buttons is offered too (**+ *its name***,
with its colour): it keeps its icon and colour on the panel, and runs its steps when tapped.

When you shut down or restart from the panel, it says so while your apps close. If an app keeps the
computer waiting (for example one asking to save a file), **Hold to force** skips the wait.

**Windows** (dual boot) restarts the computer into Windows once, without going through the BIOS. The restart
after that opens Linux again, because only the next start is changed (UEFI's *BootNext*), never the normal boot
order. It's offered under **+** only when the computer starts with UEFI, `efibootmgr` is installed and there's a
Windows boot entry.

- It asks for your password on the main screen. If you close that window, or tap ✕ on the panel, nothing restarts.
- If the restart is stopped, for example by an app that wants to save something, Windows stays set for the next
  start. Tap ✕ on the panel and it says so, with an **Undo** button (it may ask for your password again).
- If Windows restarts itself, for example to finish an update, Linux opens. Start Windows again from the panel to
  let the update finish.

## Weather, disks, audio, behaviour and devices

![Weather, disks, audio outputs, behaviour and devices](images/settings/settings-2.webp)

**Weather.** Search your city. Choose °C or °F, a 24- or 12-hour clock, and the language for dates
(empty: your system's language). Weather comes from Open-Meteo, no account needed.

**Disks.** Tick the disks to show and give each a short name (up to 12 letters). With more than 3, the
panel shows them in pages; nearly full disks always come first. **Order:** as listed, or fullest first.

**Audio outputs.** The panel's **Output** button switches between these. Give them short names, like
"Headphones" or "Monitor".

**Behaviour.**

- **Keep new windows off the panel screen** (KDE Plasma): tapping the panel moves the mouse there, so new
  windows would open on it. This moves them to your biggest screen instead.
- **Start EdgeDeck when I log in.**
- **Main view in the middle of the panel:** the system monitor, or any plugin (Macros, Steam, Finance…).
  A plugin takes the system monitor's place as the first page; swipe it sideways for the Apps page. You can
  also set it on the panel: hold a tile on the Apps page and tap **Make main view**.
- **After the computer starts, no popups for:** (default 3 minutes) nothing pops up right after you switch the
  computer on (or EdgeDeck restarts, e.g. after an update): no reminders, water or copied notifications. Reminders
  that are due wait until then; the water reminder counts its time from then.
- **Back to the main view when not touched for:** after this long without a touch, the panel closes what
  you opened and goes back to the main view (or never). To keep a plugin open while you follow something,
  tap its pin button on the panel: it stays until you unpin it or go back.
- **When you leave YouTube or another website on the panel:** keep the video or song playing (the default;
  the media card can stop it) or pause it.
- **Play a sound when a popup comes down:** a short, soft chime, with its volume. **Choose sound…** takes
  your own MP3, Ogg, WAV, FLAC or Opus file (up to 3 MB; long ones are cut off after 8 seconds), **Use the
  chime** goes back to the built-in one, and **▶ Test** plays it. EdgeDeck's service plays it with PipeWire
  or PulseAudio, so it comes out of your normal output.
- **Screenshot tool:** what the Screenshot button uses: automatic, Flameshot, Spectacle, GNOME Screenshot,
  ksnip, or your own command.

**Devices.** Battery levels of wireless mice, keyboards, headsets, gamepads and phones. Give them short
names, pick an icon, or hide some. **Show in red below** sets the level that counts as low; a popup on
the panel tells you when a device gets there. Is a device missing? Bluetooth devices and most wireless
receivers show up on their own; for more, install Solaar (Logitech), HeadsetControl (wireless gaming
headsets) or KDE Connect (your phone).

![The devices page on the panel](images/devices.webp)

**Card above the quick actions.** The media player, devices and batteries, or both (swipe sideways on
the panel to switch). **Lyrics, video comments and stream chat** adds a page there by itself when there's
something to show: the song's lyrics, the comments of the YouTube video open on the panel, or the chat of the
Kick stream open on the panel.

## Plugins

![Plugins](images/settings/settings-3.webp)

EdgeDeck starts with four plugins (Audio, Calendar, Reminders and Speed test). **Add plugins** lists the rest:
search, or pick a kind (Media, Games, Network…). Plugins for apps you already have, like Steam or OBS, come
first. **What it needs** shows what a plugin uses before you add it: the internet, starting apps on this
computer, an account you sign in to, events from other programs, or your notifications.

**Add** and **Remove** work right away, without Save. Removing a plugin also stops its background work. What it
saved (its settings, sign-ins and history) stays for when you add it again, unless you tick **Also delete what it
saved**. All plugins come with EdgeDeck, so adding one downloads nothing, and one you haven't added is never
loaded. Updating from 0.24 or older? The plugins you had stay.

The ★ makes a plugin a favourite, so it stays at the top of the Apps page. What each plugin does and how to
set it up: [Plugin guide](PLUGIN-GUIDE.md).

## Background, theme, cards and your settings file

![Background, theme, cards, settings profile](images/settings/settings-4.webp)

**Background.** Use one of your own pictures: **Choose image…**, then drag and zoom it in a frame shaped
like your panel screen and press **Use this**. **Change crop** adjusts it later, **Remove** goes back to
the theme's moving background.

**Wallpaper Engine.** Wallpapers you have in Wallpaper Engine on Steam (subscribed in its Workshop, or your
own) are listed under the picture, from every Steam library. Tap one to use it on the panel: **video**
wallpapers play there muted and looping, **web** wallpapers run in a locked frame with no access to EdgeDeck,
and **scene** wallpapers show their preview picture, since they need Wallpaper Engine's own renderer. A
moving wallpaper costs some CPU or GPU, like the moving background.

**Theme.** Aurora, Midnight, Ember, Forest, Sakura, Neon or Mono. A theme sets the accent colours (the
rings, charts and buttons), the tint of the cards and the moving background, on the panel and in the
plugins.

| | |
| --- | --- |
| ![Aurora](images/themes/aurora.webp) | ![Midnight](images/themes/midnight.webp) |
| Aurora | Midnight |
| ![Ember](images/themes/ember.webp) | ![Forest](images/themes/forest.webp) |
| Ember | Forest |
| ![Sakura](images/themes/sakura.webp) | ![Neon](images/themes/neon.webp) |
| Sakura | Neon |
| ![Mono](images/themes/mono.webp) | |
| Mono | |

**Cards.**

- **Card opacity:** 0% shows the background through the cards, 100% makes them solid.
- **Theme colour on the cards:** how much of the theme's colour the cards' edges and glow carry: **None**
  (plain cards), **Subtle** (the default) or **Strong**.
- **Faint dot pattern on the cards:** a barely visible grid of dots; when you swipe the middle panel, the dots
  move with it, so you can feel it slide. Untick it for plain cards.
- **Frosted glass behind the cards:** blurs the background behind them (uses more CPU).
- **Moving background:** the theme's colours drift slowly when there's no picture (uses more CPU).
- **CPU colour** and **GPU colour:** your own accent colours on top of the theme. Picking a theme sets
  them to the theme's colours.

**Settings profile.** **Export settings…** saves everything, including the background picture, in one
file in your Downloads folder. **Import settings…** loads it again, also on another computer; press Save
to use it. Plugin passwords and keys are never included. If the file has commands in it (in app buttons,
your own quick actions, a screenshot command), EdgeDeck shows them in full and only keeps them if you say so: a settings file from someone
else could run anything on your computer.

**Remove EdgeDeck.** Uninstalls EdgeDeck and deletes everything it set up: settings, background
pictures, the start-at-login entry, the tray icon and its KDE helper. Export your settings first if you
might want them back. If you connected the Claude Code plugin, press its **Disconnect** first.
