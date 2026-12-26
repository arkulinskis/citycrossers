from anvil import *

from ._anvil_designer import GroupOrderTemplate
from ... import state, ui


class GroupOrder(GroupOrderTemplate):
    """One order for a food stop: everybody types theirs, the host gets a list to read out. No payment, nothing is sent to the
    café. order = group_order's answer, stop = the stop's dict (its partner deal shows the group perk). Closes with True."""

    def __init__(self, walk_id=None, spot=None, stop=None, order=None, **properties):
        super().__init__(**properties)
        self.walk_id, self.spot, self.stop = walk_id, spot, stop or {}
        state.text(self.dom_nodes["title"], "Group order at %s" % self.stop.get("name"))
        self._draw(order)

    def _draw(self, o):
        self.o = o
        d = self.dom_nodes
        deals = self.stop.get("deals") or []
        perk = ui.group_perk(deals)
        if perk:
            deal = [x for x in deals if x.get("group_perk")][0]
            short = int(deal.get("group_min") or 2) - o["going"]
            perk = "%s%s%s" % ("Partner. " if deal.get("partner") else "", perk[2:], ". You're %d, so ask for it." % o["going"] if short <= 0
                               else ". %d more needed." % short)
            if deal.get("demo"):
                perk += " (An example place: not a real café or deal.)"
        state.text(d["perk"], perk)
        state.show(d["perk"], bool(perk))
        self.item_box.text = o["mine"]
        self.mine_part.visible = o["open"]
        state.text(d["count"], "%d of %d have ordered." % (o["n"], o["going"]) + ("" if o["is_host"] else " Only the host sees who ordered what."))
        self.ticket.visible = bool(o["tally"])
        self.copy_button.visible = bool(o["tally"])
        self.tally_panel.items = [{"a": "%d ×" % x["n"], "b": x["item"]} for x in o["tally"]]
        self.lines_panel.items = [{"a": x["who"], "b": x["item"]} for x in o["lines"]]

    def _save(self):
        res = state.call("order_item", self.walk_id, self.spot, self.item_box.text)
        if res is not state.FAIL:
            state.toast("On the list." if res["mine"] else "Nothing for you, noted.")
            self._draw(res)

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        self._save()

    @handle("item_box", "pressed_enter")
    def item_box_pressed_enter(self, **event_args):
        self._save()

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        if state.copy_text("\n".join("%d x %s" % (x["n"], x["item"]) for x in self.o["tally"])):
            state.toast("Copied.")

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=True)
