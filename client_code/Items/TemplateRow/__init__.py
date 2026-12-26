from anvil import *

from ._anvil_designer import TemplateRowTemplate
from ... import state, ui


class TemplateRow(TemplateRowTemplate):
    """A saved walk template (toolkit()["templates"]). Raises x-post(t=...) and x-delete(t=...)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        t, d = self.item, self.dom_nodes
        state.text(d["name"], t["name"])
        day = ui.FULL_DAYS[t["weekday"]] + "s, " if isinstance(t.get("weekday"), (int, float)) else ""
        state.text(d["sub"], "%s%s · %s · up to %d walkers%s" % (day, t["time"], ui.km(t["km"]), t["max_walkers"],
                                                                 " · posted %s" % ui.plural(t["used"], "time") if t["used"] else ""))
        self.strip.show(t["stops"], limit=9)

    @handle("post_button", "click")
    def post_button_click(self, **event_args):
        self.parent.raise_event("x-post", t=self.item)

    def delete_click(self, event):
        self.parent.raise_event("x-delete", t=self.item)
