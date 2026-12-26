from anvil import *

from ._anvil_designer import PhotoTileTemplate
from ... import state


class PhotoTile(PhotoTileTemplate):
    """A picture in a walk's album. Everybody in the album can take any picture down. item = {id, url, caption, by}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it, d = self.item, self.dom_nodes
        d["img"].setAttribute("src", it["url"])
        d["img"].setAttribute("alt", it["caption"] or "Picture from the walk, added by %s" % it["by"])
        state.text(d["cap"], "%s%s" % (it["caption"] + " · " if it["caption"] else "", it["by"]))

    def down_click(self, event):
        self.parent.raise_event("x-down", pid=self.item["id"])
