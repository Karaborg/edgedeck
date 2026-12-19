"""Tray icon (StatusNotifierItem) for desktops that have one: KDE Plasma, and GNOME with the
AppIndicator extension. Left click opens Settings; the menu has Settings and Quit.

Plain Gio D-Bus, no extra libraries. The item lives on the app's own bus name, which a Flatpak
app may always own, so the only extra permission is talking to org.kde.StatusNotifierWatcher.
"""
from gi.repository import Gio, GLib

ITEM_PATH = "/StatusNotifierItem"
MENU_PATH = "/StatusNotifierItem/Menu"

ITEM_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <method name="Activate"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
    <method name="SecondaryActivate"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
    <method name="ContextMenu"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
    <method name="Scroll"><arg name="delta" type="i" direction="in"/><arg name="orientation" type="s" direction="in"/></method>
    <signal name="NewIcon"/>
    <signal name="NewStatus"><arg name="status" type="s"/></signal>
  </interface>
</node>"""

MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" name="parentId" direction="in"/><arg type="i" name="recursionDepth" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="u" name="revision" direction="out"/><arg type="(ia{sv}av)" name="layout" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" name="ids" direction="in"/><arg type="as" name="propertyNames" direction="in"/>
      <arg type="a(ia{sv})" name="properties" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" name="id" direction="in"/><arg type="s" name="name" direction="in"/><arg type="v" name="value" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" name="id" direction="in"/><arg type="s" name="eventId" direction="in"/>
      <arg type="v" name="data" direction="in"/><arg type="u" name="timestamp" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg type="a(isvu)" name="events" direction="in"/><arg type="ai" name="idErrors" direction="out"/>
    </method>
    <method name="AboutToShow">
      <arg type="i" name="id" direction="in"/><arg type="b" name="needUpdate" direction="out"/>
    </method>
    <method name="AboutToShowGroup">
      <arg type="ai" name="ids" direction="in"/><arg type="ai" name="updatesNeeded" direction="out"/>
      <arg type="ai" name="idErrors" direction="out"/>
    </method>
    <signal name="LayoutUpdated"><arg type="u" name="revision"/><arg type="i" name="parent"/></signal>
    <signal name="ItemsPropertiesUpdated">
      <arg type="a(ia{sv})" name="updatedProps"/><arg type="a(ia{sv})" name="removedProps"/>
    </signal>
  </interface>
</node>"""


class Tray:
    def __init__(self, app, icon_name, on_settings, on_quit):
        self.app, self.icon_name = app, icon_name
        self.items = {1: ("Settings", on_settings), 2: None, 3: ("Quit EdgeDeck", on_quit)}  # None = separator
        self.conn = app.get_dbus_connection()
        if not self.conn:
            return
        item = Gio.DBusNodeInfo.new_for_xml(ITEM_XML).interfaces[0]
        menu = Gio.DBusNodeInfo.new_for_xml(MENU_XML).interfaces[0]
        self.conn.register_object(ITEM_PATH, item, self.item_call, self.item_prop, None)
        self.conn.register_object(MENU_PATH, menu, self.menu_call, self.menu_prop, None)
        # The tray host may start after us (at login), so register whenever it appears.
        Gio.bus_watch_name_on_connection(self.conn, "org.kde.StatusNotifierWatcher", Gio.BusNameWatcherFlags.NONE,
                                         self.register, None)

    def register(self, conn, name, owner):
        conn.call("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher",
                  "RegisterStatusNotifierItem", GLib.Variant("(s)", (self.app.get_application_id(),)),
                  None, Gio.DBusCallFlags.NONE, -1, None, None)

    # ----- org.kde.StatusNotifierItem -----
    def item_prop(self, conn, sender, path, iface, prop):
        return {
            "Category": GLib.Variant("s", "ApplicationStatus"),
            "Id": GLib.Variant("s", "edgedeck"),
            "Title": GLib.Variant("s", "EdgeDeck"),
            "Status": GLib.Variant("s", "Active"),
            "IconName": GLib.Variant("s", self.icon_name),
            "IconThemePath": GLib.Variant("s", ""),
            "ItemIsMenu": GLib.Variant("b", False),
            "Menu": GLib.Variant("o", MENU_PATH),
            "ToolTip": GLib.Variant("(sa(iiay)ss)", (self.icon_name, [], "EdgeDeck", "Click to open settings")),
        }.get(prop)

    def item_call(self, conn, sender, path, iface, method, params, inv):
        if method == "Activate":
            GLib.idle_add(self.items[1][1])
        inv.return_value(None)

    # ----- com.canonical.dbusmenu -----
    def entry(self, i):
        if i == 0:
            props = {"children-display": GLib.Variant("s", "submenu")}
            kids = [GLib.Variant("(ia{sv}av)", self.entry(k)) for k in self.items]
            return (0, props, kids)
        it = self.items[i]
        if it is None:
            return (i, {"type": GLib.Variant("s", "separator")}, [])
        return (i, {"label": GLib.Variant("s", it[0]), "enabled": GLib.Variant("b", True),
                    "visible": GLib.Variant("b", True)}, [])

    def menu_prop(self, conn, sender, path, iface, prop):
        return {"Version": GLib.Variant("u", 3), "TextDirection": GLib.Variant("s", "ltr"),
                "Status": GLib.Variant("s", "normal"), "IconThemePath": GLib.Variant("as", [])}.get(prop)

    def menu_call(self, conn, sender, path, iface, method, params, inv):
        if method == "GetLayout":
            inv.return_value(GLib.Variant("(u(ia{sv}av))", (1, self.entry(0))))
        elif method == "GetGroupProperties":
            ids = params.unpack()[0] or list(self.items)
            inv.return_value(GLib.Variant("(a(ia{sv}))", ([(i, self.entry(i)[1]) for i in ids if i in self.items or i == 0],)))
        elif method == "GetProperty":
            i, name = params.unpack()
            inv.return_value(GLib.Variant("(v)", (self.entry(i)[1].get(name, GLib.Variant("s", "")),)))
        elif method in ("Event", "EventGroup"):
            events = [params.unpack()[:2]] if method == "Event" else [(e[0], e[1]) for e in params.unpack()[0]]
            for i, ev in events:
                if ev == "clicked" and self.items.get(i):
                    GLib.idle_add(self.items[i][1])
            inv.return_value(None if method == "Event" else GLib.Variant("(ai)", ([],)))
        elif method == "AboutToShow":
            inv.return_value(GLib.Variant("(b)", (False,)))
        elif method == "AboutToShowGroup":
            inv.return_value(GLib.Variant("(aiai)", ([], [])))
        else:
            inv.return_value(None)
