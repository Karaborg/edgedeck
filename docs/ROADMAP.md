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
