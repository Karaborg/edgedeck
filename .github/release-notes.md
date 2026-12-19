## Downloads

| System | File | How to install |
| --- | --- | --- |
| **Linux** (x86-64) | `EdgeDeck-VERSION-linux-x86_64.flatpak` | Double-click it to install with your software center, or run `flatpak install --user EdgeDeck-VERSION-linux-x86_64.flatpak`. |
| Windows | coming later | |
| macOS | coming later | |

### Linux

Works on any distribution with Flatpak: Fedora, Bazzite, Ubuntu, Debian, Linux Mint, Arch, openSUSE and others.
Fedora, Bazzite, Mint and most KDE/GNOME distributions have Flatpak already. On Ubuntu and Debian, install it first:

```bash
sudo apt install flatpak
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

The first install also downloads the GNOME runtime from Flathub (a few hundred MB, shared with other apps).
EdgeDeck also needs `python3` on the system, which almost every distribution has.
KDE Plasma gets every feature. See the [README](https://github.com/Karaborg/edgedeck#readme) for details.
