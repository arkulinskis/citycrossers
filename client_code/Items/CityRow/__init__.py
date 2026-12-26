from anvil import *

from ._anvil_designer import CityRowTemplate
from ... import state, ui


class CityRow(CityRowTemplate):
    """What coloured the map: a walk (links to it) or a GPX file (x-remove(fid)). item = {id, name|title, squares, new, start?}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it, d = self.item, self.dom_nodes
        walk = bool(it.get("title"))
        state.text(d["link"], it.get("title"))
        d["link"].setAttribute("href", "#walk/%s" % it["id"])
        state.show(d["link"], walk)
        state.text(d["plain"], it.get("name"))
        state.show(d["plain"], not walk)
        state.text(d["sub"], "%s%s new" % (ui.fmt_date(it["start"]) + " · " if it.get("start") else "", it["new"]))
        state.show(d["x"], not walk)

    def x_click(self, event):
        self.parent.raise_event("x-remove", fid=self.item["id"])
