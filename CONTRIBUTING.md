# Contributing

Thanks for wanting to help! Issues and pull requests are welcome.

- Open an issue first for bigger changes, so we can agree on the idea.
- Fork the repo, make your change on a branch, and open a pull request against `main`.
- Every pull request is reviewed and merged by the maintainer. Nobody else can push to `main` or create releases.
- GitHub Actions don't run on pull requests from new contributors until the maintainer approves them.
- Keep the host service (`edgedeck/server/`) on the Python standard library only.

## Testing a change without building the Flatpak

Run the app from your checkout inside the GNOME runtime (quit an installed EdgeDeck first, they share the app id):

```bash
flatpak run --socket=wayland --socket=fallback-x11 --device=dri --share=network --share=ipc \
  --socket=session-bus --talk-name=org.freedesktop.Flatpak --filesystem=home \
  --env=EDGEDECK_SERVER_SRC=$PWD/edgedeck/server --command=python3 org.gnome.Platform//51 edgedeck/app.py
```

The panel pages are plain HTML/JS in `edgedeck/server/web/`; you can also open them in a browser at the
service's `http://127.0.0.1:<port>/` (read-only without the token).
