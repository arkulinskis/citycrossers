import json

from anvil import *
from anvil.js import window

from ._anvil_designer import CityMapTemplate
from ... import dialogs, lifetime, state, ui

SKINS = [("leaf", "Leaf"), ("berry", "Berry"), ("sea", "Sea"), ("night", "Sun")]


class CityMap(CityMapTemplate):
    """#city: the city crossing map (server: api_city.py). My squares are private; the club's come only from finished public group
    walks and carry no names. Squares, not streets: a walk's plan has straight lines between stops."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.who, self.skin, self.fitted = "both", "leaf", False
        self.data = state.loose({"mine": [], "club": [], "walks": [], "files": [], "club_walks": 0, "free_files": 5, "can_add": True})
        self.mv = self.map_view.setup(height="min(62vh, 600px)", scroll_zoom=True)
        self.who_panel.add_event_handler("x-pick", self._who)
        self.skins_panel.add_event_handler("x-pick", self._skin)
        self.files_panel.add_event_handler("x-remove", self._remove)
        self.load()

    def load(self):
        res = state.call("city_map")
        if res is not state.FAIL:
            self.data = res
        c, d = self.data, self.dom_nodes
        n = len(c["mine"])
        state.text(d["h"], "%s of your city" % ui.plural(n, "square") if n else "Your city, waiting")
        self.poster_button.visible = n > 0
        self.poster_button.text = "Make a poster" + (" · " + lifetime.badge() if lifetime.badge() else "")
        state.text(d["honest"], "Only you see your squares. They follow the planned route of walks where the roll call says you came, so they show the "
                                "area, not the exact streets. The club's squares come from %s and name nobody." % ui.plural(c["club_walks"], "finished public group walk"))
        state.text(d["free"], "%d of %d free files used." % (len(c["files"]), c["free_files"]) if lifetime.badge() else "")
        self.walks_panel.items, self.files_panel.items = c["walks"], c["files"]
        self.walks_empty.visible = not c["walks"]
        self.draw()

    def draw(self):
        c = self.data
        self.who_panel.items = [{"key": k, "label": label, "on": k == self.who} for k, label in
                                (("both", "Me and the club"), ("mine", "Only me"), ("club", "Only the club"))]
        lock = lifetime.badge()
        self.skins_panel.items = [{"key": k, "label": label + (" · " + lock if lock and k != "leaf" else ""), "on": k == self.skin} for k, label in SKINS]
        fit = not self.fitted and bool(c["mine"] or c["club"])
        spec = json.dumps({"mine": c["mine"] if self.who != "club" else [], "club": c["club"] if self.who != "mine" else [], "skin": self.skin, "fit": fit})
        self.fitted = self.fitted or fit
        self.mv.when_ready(lambda: window.ccw.squares(self.mv.map, spec))

    def _who(self, key="both", **event_args):
        self.who, self.fitted = key, False
        self.draw()

    def _skin(self, key="leaf", **event_args):
        if key != "leaf" and not lifetime.gate("This map colour"):
            return
        self.skin = key
        self.draw()

    @handle("poster_button", "click")
    def poster_button_click(self, **event_args):
        if lifetime.gate("The city poster"):
            dialogs.poster(self.data)

    def file_change(self, event):
        f = event.target.files[0] if event.target.files.length else None
        if f is None:
            return
        if not self.data["can_add"]:
            lifetime.offer("More than %d GPX files" % self.data["free_files"])
        else:
            try:
                g = window.ccw.gpx(f)
            except Exception as e:
                state.toast(state.clean_msg(e).replace("Error: ", ""), "error")
                g = None
            if g:
                n = state.call("add_track", g.name, list(g.cells), g.km)
                if n is not state.FAIL:
                    state.toast("%s added from %s." % (ui.plural(n, "square"), g.name))
                    self.fitted = False
                    self.load()
        event.target.value = ""

    def _remove(self, fid=None, **event_args):
        if state.ask("Remove this file's squares from your map?", yes="Remove them"):
            if state.call("delete_track", fid) is not state.FAIL:
                self.load()
