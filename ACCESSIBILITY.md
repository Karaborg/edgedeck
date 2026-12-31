# Accessibility

EdgeDeck should be usable by as many people as possible. It's a hobby project and it isn't there yet, so this page
says plainly what works, what doesn't, and how to tell me about a problem. It doesn't claim to meet a standard
such as WCAG, and nobody has audited it.

It describes version 0.24.5 (December 2026).

## What helps today

- **Text and contrast.** The panel is made to be read from a desk's distance and scales to the screen. The
  grey text was made lighter in 0.24.5, so that it has a contrast of at least 4.5:1 on the backgrounds I measured. With your own
  picture or a light wallpaper it can be lower; **Settings → Card opacity** makes the cards more solid.
- **Movement is off by default** in the background (**Settings → Moving background**).
- **Touch or mouse.** Everything on the panel works with one finger or a mouse. Nothing needs two fingers.
- **Numbers next to colours.** Temperatures and usage are always written out, not only shown by a colour. The CPU and
  GPU colours can be changed in Settings.
- **Sound is optional.** A popup can play a sound, with its own volume, and never replaces what's on the screen.
- **Mistaps.** Sleep, restart and shut down need a hold unless you change that, so a bumped screen does nothing.

## What doesn't work well yet

- **Screen readers.** EdgeDeck hasn't been tested with Orca or any other screen reader. Many buttons have a name it could read,
  but popups and changing values aren't announced.
- **Keyboard only.** The panel can't be used fully from a keyboard: app buttons, plugin tiles and buttons that need a hold only
  react to a finger or a mouse. Settings is an ordinary form, but it hasn't been tested this way either.
- **Holds and swipes.** How long a hold takes can't be changed, and some pages are reached by swiping.
- **Reduced motion.** The desktop's "reduce animations" setting isn't followed. Popups and pages always move a little.
- **Text size and high contrast.** There's no setting for larger text, and no high-contrast theme.
- **Language.** The panel and Settings are in English only.
- **Other websites.** YouTube, Kick and other sites shown on the panel are as accessible as those sites are.

## Where it's used

EdgeDeck runs on Linux, on a touch screen or an ordinary second monitor. It's tested on Bazzite with KDE Plasma 6 and Wayland.
Desktop aids such as a magnifier or an on-screen keyboard haven't been tested with it.

## Tell me about a barrier

Open a [bug report](https://github.com/Karaborg/edgedeck/issues/new?template=bug.yml) and start the title with
"Accessibility". Say what you were trying to do, what got in the way, and which aid you use, if any. You don't
need to explain why you need it. If something would simply make EdgeDeck easier for you, use the
[idea form](https://github.com/Karaborg/edgedeck/issues/new?template=idea.yml).

One person works on this in their free time, so I can't promise a date, but problems that keep someone from using
EdgeDeck come before new features.
