from anvil import *

from ._anvil_designer import PartwayTemplate
from ... import state, ui


class Partway(PartwayTemplate):
    """Join at a later stop, leave at an earlier one. walk = get_walk's dict. Closes with True once saved."""

    def __init__(self, walk=None, **properties):
        super().__init__(**properties)
        walk = state.loose(walk or {})
        self.walk = walk
        day, stops = walk["day"], walk["stops_full"]
        spots = day["spots"]
        rows, _end = ui.timeline(stops, walk["pace"], walk["start"])
        name = lambda i: "%s, about %s" % (stops[i]["name"], rows[i]["eta"])
        last = len(stops) - 1
        self.join_dd.items = [("The start: " + name(0), "")] + [(name(i), spots[i]) for i in range(1, last)]
        self.leave_dd.items = [(name(i), spots[i]) for i in range(1, last)] + [("The finish: " + name(last), "")]
        self.join_dd.selected_value = day.get("join_spot") if day.get("join_spot") in spots[1:last] else ""
        self.leave_dd.selected_value = day.get("leave_spot") if day.get("leave_spot") in spots[1:last] else ""

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        if state.call("set_partway", self.walk["id"], self.join_dd.selected_value or None, self.leave_dd.selected_value or None) is state.FAIL:
            return
        state.toast("Done, the host can see it.")
        self.raise_event("x-close-alert", value=True)

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
