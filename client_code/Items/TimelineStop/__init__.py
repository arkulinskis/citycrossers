from anvil import *

from ._anvil_designer import TimelineStopTemplate
from ... import state, ui


class TimelineStop(TimelineStopTemplate):
    """A stop in a walk's timeline: the walk there (km, minutes), the stop's kind, arrival time, km in, break,
    partner deal and rating; a stop that is a map place opens it (x-place(pid=...)); and its conversation topic
    (ui.topic_for: the same on every device, 🔀 shows another one).
    On the walk page for people going: the live time, the host's voice notes, and the group order at food stops
    (x-order(spot), x-note(spot), x-remove(nid)).
    item = {stop, leg (km or None), leg_min, eta, km_in, walk_id?, i? (no walk_id = no topic), link? (False = no place link),
    live?: (state, text), notes?: [...], order?: {n, mine}, spot?, can_note?}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it, d = self.item, self.dom_nodes
        s = it["stop"]
        if it.get("leg") is not None:
            state.text(d["leg"], "🚶 %.1f km · ~%s" % (it["leg"], ui.fmt_dur(it.get("leg_min"))))
        state.show(d["leg"], it.get("leg") is not None)
        emo, kname = ui.kind(s.get("kind"))
        d["bubble"].className = "bubble " + (s.get("kind") or "")
        state.text(d["bubble"], emo)
        linked = bool(s.get("place_id")) and it.get("link", True)
        state.text(d["link"], s.get("name"))
        state.text(d["name"], s.get("name"))
        state.show(d["link"], linked)
        state.show(d["name"], not linked)
        deals = s.get("deals") or []
        state.text(d["deal"], ui.deal_tag(deals[0]) if deals else "")
        state.show(d["deal"], bool(deals))
        perk = ui.group_perk(deals)
        state.text(d["perk"], perk)
        state.show(d["perk"], bool(perk))
        state.text(d["rating"], "★ %s" % s["rating"] if s.get("rating") else "")
        state.show(d["rating"], bool(s.get("rating")))
        where, when = it.get("live") or ("", "")
        d["cell"].className = "tl-cell" + (" ccw-" + where if where else "")
        state.text(d["live"], when)
        state.show(d["live"], bool(when))
        eta = "" if when else (it.get("eta") or "")
        km_in = " · %.1f km in" % it["km_in"] if it.get("km_in") else ""
        state.text(d["eta"], "%s%s%s" % (eta + " · " if eta else "", kname, km_in))
        brk = s.get("break_min")
        state.text(d["brk"], "%s min break" % brk if brk else "")
        state.show(d["brk"], bool(brk))
        state.text(d["note"], s.get("note"))
        state.show(d["note"], bool(s.get("note")))
        notes = it.get("notes") or []
        self.notes_panel.items = notes
        self.notes_panel.visible = bool(notes)
        self.notes_panel.add_event_handler("x-remove", lambda nid=None, **e: self.parent.raise_event("x-remove", nid=nid))
        order = it.get("order")
        self.order_button.visible = order is not None
        if order is not None:
            mine = order.get("mine")
            self.order_button.text = ("🥐 Yours: %s" % mine if mine else "🥐 Group order") + (
                " · %d in" % order["n"] if order.get("n") else "")
        self.note_button.visible = bool(it.get("can_note"))
        state.show(d["acts"], order is not None or bool(it.get("can_note")))
        self._turns = 0
        state.show(d["topic_row"], bool(it.get("walk_id")))
        self._topic()

    def _topic(self):
        it = self.item
        if it.get("walk_id"):
            state.text(self.dom_nodes["topic"], ui.topic_for(it["walk_id"], it.get("i", 0), it["stop"].get("kind"), self._turns))

    def shuffle_click(self, event):
        self._turns += 1
        self._topic()

    def place_click(self, event):
        event.preventDefault()
        self.parent.raise_event("x-place", pid=self.item["stop"].get("place_id"))

    @handle("order_button", "click")
    def order_button_click(self, **event_args):
        self.parent.raise_event("x-order", spot=self.item.get("spot"), stop=self.item["stop"])

    @handle("note_button", "click")
    def note_button_click(self, **event_args):
        self.parent.raise_event("x-note", spot=self.item.get("spot"), stop=self.item["stop"])
