import json

import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import PictureTemplate
from ... import lifetime, state, ui

LOOKS = [("cream", "Cream"), ("leaf", "Leaf"), ("tangerine", "Tangerine"), ("night", "Night"), ("ticket", "Ticket")]


class Picture(PictureTemplate):
    """A picture to keep or send, drawn in the browser (ccw.card). kind:
      "card"   bring a friend: the route, the date and what to wear, with a link that stops when the walk is over. Never the
               meeting note or who is going.
      "recap"  a finished walk: my distance, stops and how many walked (no names).
      "city"   my city map as a poster (part of the one-time unlock).
    The cream design is free; the other recap designs are part of the unlock. Closes with None."""

    def __init__(self, kind="card", walk=None, city=None, token=None, **properties):
        super().__init__(**properties)
        self.kind, self.walk, self.city, self.look = kind, state.loose(walk or {}), state.loose(city or {}), "cream"
        self.url = "%s/b/%s" % (anvil.server.get_app_origin().rstrip("/"), token) if token else ""
        d = self.dom_nodes
        head = {"card": ("Bring a friend", "The route, the date and what to wear. It never shows the exact meeting spot or who is going, and the link stops working when the walk is over."),
                "recap": ("Your walk as a picture", "Your numbers and the route. No names, no faces."),
                "city": ("Your city as a poster", "Only the squares, with no street names and nothing that says where you live.")}[kind]
        state.text(d["title"], head[0])
        state.text(d["sub"], head[1])
        state.text(d["link"], self.url)
        self.copy_button.visible = self.off_button.visible = bool(self.url)
        self.looks_part.visible = kind != "card"
        self.looks_panel.add_event_handler("x-pick", self._look)
        self.pic = state.loose(None)
        self._shown = False

    @handle("", "show")
    def form_show(self, **event_args):
        if not self._shown:
            self._shown = True
            self._draw()

    def _spec(self):
        w = self.walk or {}
        if self.kind == "city":
            c = self.city
            return {"look": self.look, "title": "%d squares of my city" % len(c["mine"]), "cells": c["mine"],
                    "facts": [[str(len(c["walks"])), "group walks"], [str(len(c["mine"])), "squares walked"]],
                    "line": "Each square is about 200 metres wide.", "foot": "citycrossers.com"}
        stops = [{"lat": s["lat"], "lng": s["lng"], "emoji": ui.emoji(s["kind"])} for s in w.get("stops_full") or []]
        spec = {"look": self.look, "title": w["title"], "when": ui.fmt_when(w["start"]), "stops": stops, "foot": "citycrossers.com"}
        if self.kind == "card":
            pace = ui.pace_of(w["pace"])
            wear = w.get("wear")
            spec.update({"tag": "Come along?", "facts": [[ui.km(w["distance_km"]), "%s pace" % pace[1].lower()], [ui.fmt_dur(w["duration_min"]), "with breaks"],
                                                         [str(w["food_stops"]), "food stops"]],
                         "line": "Wear or bring: %s" % wear if wear else "Comfy shoes, water and something for the rain."})
        else:
            going = len(w["members"]["going"])
            km = w["distance_km"] or 0
            day = w.get("day") or {}
            if day.get("join_spot") or day.get("leave_spot"):
                spots, legs = day["spots"], ui.route_stats(w["stops_full"], w["pace"])["legs"]
                a = spots.index(day["join_spot"]) if day.get("join_spot") in spots else 0
                b = spots.index(day["leave_spot"]) if day.get("leave_spot") in spots else len(spots) - 1
                km = sum(legs[a:b])
            spec.update({"tag": "We walked it", "facts": [[ui.km(km), "walked"], [str(len(stops)), "stops"], [str(going), "walkers"]],
                         "line": " → ".join(s["name"] for s in w["stops_full"])})
        return spec

    def _draw(self):
        lock = lifetime.badge()
        self.looks_panel.items = [{"key": k, "label": label + (" · " + lock if lock and k != "cream" else ""), "on": k == self.look} for k, label in LOOKS]
        try:
            self.pic = window.ccw.card(json.dumps(self._spec()))
        except Exception as e:
            print("picture failed: %r" % (e,))
            state.toast("The picture couldn't be made on this device.", "error")
            return
        self.dom_nodes["img"].setAttribute("src", self.pic.url)
        self.dom_nodes["img"].setAttribute("alt", self._spec()["title"])

    def _look(self, key="cream", **event_args):
        if key != "cream" and not lifetime.gate("This picture design"):
            return
        self.look = key
        self._draw()

    def _name(self):
        return "citycrossers-%s.png" % self.kind

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        if self.pic:
            window.ccw.save(self.pic.url, self._name())

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        if state.copy_text(self.url):
            state.toast("Link copied.")

    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        if not self.pic:
            return
        w = self.walk or {}
        text = {"card": "Come for a walk? “%s”, %s." % (w.get("title"), ui.fmt_when(w.get("start"))), "recap": "“%s”" % w.get("title"),
                "city": "My city so far"}[self.kind]
        res = str(window.ccw.send(self.pic.blob, self._name(), text, self.url or None))
        if res == "no":  # no share sheet on this device
            if self.url and state.copy_text("%s %s" % (text, self.url)):
                state.toast("This device has no share menu, so the message and link are copied.", "info")
            else:
                window.ccw.save(self.pic.url, self._name())
                state.toast("This device has no share menu, so the picture is saved.", "info")

    @handle("off_button", "click")
    def off_button_click(self, **event_args):
        if state.ask("Switch this link off? Friends who have it can't open the walk with it any more.", yes="Switch it off"):
            if state.call("make_card", self.walk["id"], False) is not state.FAIL:
                state.toast("The link is off.", "info")
                self.raise_event("x-close-alert", value=None)

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
