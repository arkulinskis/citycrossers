from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import AlbumTemplate
from ... import state, ui


class Album(AlbumTemplate):
    """The walk's shared pictures, only for people the roll call says came (server: api_media.py). load(walk_id).
    Pictures are redrawn in the browser before they are sent, so the place, date and camera never leave the device."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.walk_id = state.loose(None)
        self.photos_panel.add_event_handler("x-down", self._down)

    def load(self, walk_id):
        self.walk_id = walk_id
        a = state.call("walk_album", walk_id, quiet=True)
        d = self.dom_nodes
        state.text(d["busy"], "")
        if a is state.FAIL:
            state.text(d["info"], "The album couldn't be loaded. Refresh the page to try again.")
            state.show(d["add"], False)
            return
        state.show(d["add"], a["open"] and a["ready"] and a["left"] > 0)
        if not a["ready"]:
            text = "Pictures aren't switched on yet."
        elif not a["open"]:
            text = "This album has closed and its pictures are erased."
        else:
            text = ("Only the people who walked can see these. Anyone in a picture can take it down with ✕. "
                    "Everything is erased on %s." % ui.fmt_date(a["until"], year=True))
        state.text(d["info"], text)
        self.photos_panel.items = a["photos"]
        self.photos_panel.visible = bool(a["photos"])

    def files_change(self, event):
        files = event.target.files
        n = int(files.length)
        done = 0
        for i in range(n):
            state.text(self.dom_nodes["busy"], "Adding picture %d of %d…" % (i + 1, n))
            try:
                blob = window.ccw.photo(files[i])
            except Exception as e:
                state.toast(state.clean_msg(e).replace("Error: ", ""), "error")
                continue
            if state.call("add_photo", self.walk_id, anvil.js.to_media(blob)) is state.FAIL:
                break
            done += 1
        event.target.value = ""
        if done:
            state.toast("Added %s." % ui.plural(done, "picture"))
        self.load(self.walk_id)

    def _down(self, pid=None, **event_args):
        if state.ask("Take this picture down for everyone? It is erased at once and can't be brought back.", yes="Take it down"):
            if state.call("take_down_photo", pid) is not state.FAIL:
                self.load(self.walk_id)
