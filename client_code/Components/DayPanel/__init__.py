from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import DayPanelTemplate
from ... import state, ui


class DayPanel(DayPanelTemplate):
    """What matters on a walk page right now, and nothing else (server: api_day.py):
      before   the host's weather call, "still in?", joining partway;
      road     where the group is (the host taps the stops; a position only when the host chooses to share one), the walker's
               own choices, home safe;
      after    home safe for two days, and whether the pace promise was kept.
    show(walk) draws it. Raises x-reload (something changed: load the walk again) and x-day (new live times: walk["day"]).
    While the walk is on it asks the server again every 30 seconds, only for people going."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.w = state.loose(None)
        self.sharing = False
        self._ok = anvil.js.report_exceptions(self._position)
        self._err = anvil.js.report_exceptions(self._position_error)
        self._arrived = anvil.js.report_exceptions(self._arrive)
        self._auto_err = anvil.js.report_exceptions(self._auto_error)

    # ------------------------------------------------------------ draw
    def show(self, walk):
        self.w = walk
        w, d = walk, self.dom_nodes
        day = w["day"]
        phase, host, inside = day["phase"], w["is_host"], day["inside"]
        walker = inside and not host
        self._call(day)
        on = bool(w.get("confirm_needed"))
        self.confirm_box.visible = on
        if on:
            moved = (day.get("call") or {}).get("do") == "move"
            state.text(d["confirm_title"], "New time: still in?" if moved else "%s's walk: still in?" % ui.day_word(w["start"]))
            first = (w.get("host") or {}).get("name", "The host").split(" ")[0]
            state.text(d["confirm_sub"], "%s. %s sees your answer. If you can't make it, your spot goes to the next person "
                                         "waiting." % (ui.fmt_when(w["start"]), first))
        road = inside and phase == "road"
        self.road_box.visible = road
        if road:
            self._road()
        elif self.sharing:
            self._stop_sharing(tell=False)
        # joining partway, heading home early
        self.walker_box.visible = walker and phase in ("before", "road") and len(day["spots"]) > 2
        self.early_button.visible = phase == "road" and not day.get("left_early")
        names = dict(zip(day["spots"], [s["name"] for s in w["stops_full"]]))
        bits = []
        if names.get(day.get("join_spot")):
            bits.append("joining at %s" % names[day["join_spot"]])
        if names.get(day.get("leave_spot")):
            bits.append("leaving at %s" % names[day["leave_spot"]])
        if day.get("left_early"):
            text = "You headed home early, and the host knows. Thanks for walking."
        elif bits:
            text = "You're %s." % " and ".join(bits)
        else:
            text = "Not walking all of it? Pick where you join or leave."
        state.text(d["part_text"], text)
        self._home(day, host)
        self.kept_box.visible = walker and phase == "after" and not day.get("promise_kept") and bool(w.get("promise"))
        self._kept(day, host and phase == "after" and bool(w.get("promise")))
        self.visible = any(b.visible for b in (self.call_box, self.confirm_box, self.road_box, self.walker_box, self.home_box,
                                               self.kept_box)) or bool(d["kept_total"].textContent)
        self.timer.interval = 30 if road else 0

    def _call(self, day):
        c, d = day.get("call"), self.dom_nodes
        on = bool(c) and day["phase"] in ("before", "road", "cancelled")
        self.call_box.visible = on
        if not on:
            return
        emo, title = {"go": ("☀️", "The host says go"), "move": ("🕘", "New time: %s" % ui.fmt_when(self.w["start"])),
                      "cancel": ("🌧️", "Cancelled by the host")}[c["do"]]
        if c["do"] == "move" and c.get("was"):
            title += " (was %s)" % ui.fmt_when(c["was"])
        for k in ("go", "move", "cancel"):
            self.call_box.classes["ccw-call-" + k] = k == c["do"]
        state.text(d["call_e"], emo)
        state.text(d["call_title"], title)
        state.text(d["call_note"], c.get("note"))
        state.show(d["call_note"], bool(c.get("note")))

    def _road(self):
        w, d, day = self.w, self.dom_nodes, self.w["day"]
        stops, spots, p, host = w["stops_full"], day["spots"], day.get("progress"), w["is_host"]
        n = len(stops)
        i = spots.index(p["spot"]) if p and p["spot"] in spots else -1
        times = ui.live_times(stops, w["pace"], day)
        if i < 0:
            title = "Meet at %s, %s" % (stops[0]["name"] if stops else "the start", ui.fmt_time(w["start"]))
            sub = "Tap when you're there." if host else "The host taps each stop as you go, and it shows here."
        elif p["moving"] and i < n - 1:
            title = "Walking to %s" % stops[i + 1]["name"]
            sub = "Left %s at %s. There about %s." % (stops[i]["name"], ui.fmt_time(p["at"]), times[i + 1][2])
        elif i == n - 1:
            title = "At the finish: %s" % stops[i]["name"]
            sub = "Since %s. %s" % (ui.fmt_time(p["seen"].get(p["spot"]) or p["at"]),
                                     "Close the walk with the roll call when everyone has said goodbye." if host else "Well walked.")
        else:
            title = "At %s" % stops[i]["name"]
            sub = "Since %s. Next: %s, about %s." % (ui.fmt_time(p["seen"].get(p["spot"]) or p["at"]), stops[i + 1]["name"], times[i + 1][2])
        state.text(d["where"], title)
        state.text(d["where_sub"], sub)
        self.host_box.visible = host
        if host:
            nxt = i + 1
            self.next_button.visible = nxt < n
            if nxt < n:
                self.next_button.text = "We're at %s" % stops[nxt]["name"]
            self.leaving_button.visible = 0 <= i < n - 1 and not p["moving"]
            self.leaving_button.text = "Leaving %s" % stops[i]["name"] if i >= 0 else ""
            self.stop_dd.items = [("Another stop…", "")] + [("%d. %s" % (k + 1, s["name"]), spots[k]) for k, s in enumerate(stops)] + (
                [("Not started yet", "none")] if i >= 0 else [])
            self.stop_dd.selected_value = ""
        self._share_row()
        self.auto_box.visible = any(x.get("url") for x in day.get("notes") or [])

    def _share_row(self):
        w, d, day = self.w, self.dom_nodes, self.w["day"]
        host, live = w["is_host"], day.get("live")
        on = self.sharing if host else bool(live)
        state.show(d["share_row"], on or (host and bool(day.get("sharing_with"))))
        state.show(d["share_dot"], on)
        state.cls(d["share_row"], "on", on)
        self.share_button.visible = host and not on
        self.share_stop_button.visible = host and on
        n = day.get("sharing_with") or 0
        if host and on:
            text = "Sharing this phone's position with %s going. Only the latest point is kept, and it is erased when you stop." % ui.plural(n, "person", "people")
        elif host:
            text = "Optional: show %s going where you are, while this page is open." % ui.plural(n, "person", "people")
        elif live:
            text = "The host is sharing a position: the 📍 on the map, %s." % ui.ago(live["at"])
        else:
            text = ""
        state.text(d["share_text"], text)

    def _home(self, day, host):
        d = self.dom_nodes
        on = bool(day.get("home_open")) and day["inside"]
        crew = day.get("home") or []
        if host:
            on = on and bool(crew)
        self.home_box.visible = on
        if not on:
            return
        self.home_button.visible = not host and not day["home_safe"]
        self.home_undo_button.visible = not host and day["home_safe"]
        note = "This is a tick for the host. The app doesn't alert anyone and is not an emergency service."
        who = ""
        if host:
            left = [c["name"] + (" (left early)" if c["early"] else "") for c in crew if not c["safe"]]
            title = "Everyone is home safe" if not left else "Home safe: %d of %d" % (len(crew) - len(left), len(crew))
            who = "Not yet: %s." % ", ".join(left) if left else ""
            note = ("If you're worried, phone them. In an emergency call your local number. The app doesn't alert anyone by itself, "
                    "and nobody's location is shown.") if left else ""
            self.ask_home_button.visible = bool(left)
        else:
            self.ask_home_button.visible = False
            title = "The host knows you're home safe" if day["home_safe"] else "Home already? Let the host know."
        state.text(d["home_title"], title)
        state.text(d["home_who"], who)
        state.show(d["home_who"], bool(who))
        state.text(d["home_note"], note)
        state.show(d["home_note"], bool(note))

    def _kept(self, day, on):
        k, text = day.get("kept"), ""
        if on and k and k["n"]:
            if "yes" in k:
                text = "Your pace promise: %d said kept, %d mostly, %d not kept." % (k["yes"], k["mostly"], k["no"])
            else:
                text = "Your pace promise: %s so far. You see the total from %d." % (ui.plural(k["n"], "answer"), k["min"])
        state.text(self.dom_nodes["kept_total"], text)
        state.show(self.dom_nodes["kept_total"], bool(text))

    # ------------------------------------------------------------ actions
    def _day(self, res):
        if res is state.FAIL:
            return
        self.w["day"] = res
        self.show(self.w)
        self.raise_event("x-day")

    @handle("timer", "tick")
    def timer_tick(self, **event_args):
        if self.w is None or window.document.hidden:
            return
        res = state.call("walk_live", self.w["id"], quiet=True)
        if res is state.FAIL:
            return
        if res["status"] != self.w["status"] or res["start"] != self.w["start"]:
            self.raise_event("x-reload")
        else:
            self._day(res["day"])

    def _progress(self, spot, moving=False):
        self._day(state.call("walk_progress", self.w["id"], spot, moving))

    @handle("next_button", "click")
    def next_button_click(self, **event_args):
        day = self.w["day"]
        p, spots = day.get("progress"), day["spots"]
        self._progress(spots[spots.index(p["spot"]) + 1 if p and p["spot"] in spots else 0])

    @handle("leaving_button", "click")
    def leaving_button_click(self, **event_args):
        self._progress(self.w["day"]["progress"]["spot"], True)

    @handle("stop_dd", "change")
    def stop_dd_change(self, **event_args):
        v = self.stop_dd.selected_value
        if v:
            self._progress(None if v == "none" else v)

    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        if window.ccw.share(self._ok, self._err):
            self.sharing = True
            self._share_row()

    @handle("share_stop_button", "click")
    def share_stop_button_click(self, **event_args):
        self._stop_sharing()

    def _stop_sharing(self, tell=True):
        window.ccw.shareStop()
        self.sharing = False
        if state.call("share_position", self.w["id"], quiet=True) is state.FAIL:
            state.toast("Your phone has stopped sharing. The last point disappears by itself within 10 minutes.", "warning")
        elif tell:
            state.toast("Stopped, and the last point is erased.", "info")
        if self.w["day"].get("live"):
            self.w["day"]["live"] = None
            self.raise_event("x-day")
        self._share_row()

    def _position(self, lat, lng):
        if not self.sharing:
            return
        if state.call("share_position", self.w["id"], lat, lng, quiet=True) is not state.FAIL:
            self.w["day"]["live"] = {"lat": lat, "lng": lng, "at": ui.now_local()}
            self.raise_event("x-day")

    def _position_error(self, msg):
        self.sharing = False
        self._share_row()
        state.toast(str(msg), "error")
        state.call("share_position", self.w["id"], quiet=True)

    @handle("auto_check", "change")
    def auto_check_change(self, **event_args):
        if not self.auto_check.checked:
            window.ccw.arriveStop()
            return
        import json
        day = self.w["day"]
        at = dict(zip(day["spots"], self.w["stops_full"]))
        L = [{"id": n["id"], "lat": at[n["spot"]]["lat"], "lng": at[n["spot"]]["lng"]} for n in day.get("notes") or []
             if n.get("url") and n["spot"] in at]
        if not window.ccw.arrive(json.dumps(L), self._arrived, self._auto_err):
            self.auto_check.checked = False

    def _arrive(self, nid):
        window.ccw.tap(str(nid))

    def _auto_error(self, msg):
        self.auto_check.checked = False
        state.toast(str(msg), "error")

    def _confirm(self, coming):
        if not coming and not state.ask("Free your spot? The next person on the waitlist gets it, and the host is told.",
                                        yes="Yes, free my spot"):
            return
        if state.call("confirm_spot", self.w["id"], coming) is state.FAIL:
            return
        state.toast("Brilliant, see you at the start 🥾" if coming else "Thanks for letting the group know. Your spot is free.",
                    "ok" if coming else "info")
        self.raise_event("x-reload")

    @handle("confirm_yes_button", "click")
    def confirm_yes_button_click(self, **event_args):
        self._confirm(True)

    @handle("confirm_no_button", "click")
    def confirm_no_button_click(self, **event_args):
        self._confirm(False)

    @handle("part_button", "click")
    def part_button_click(self, **event_args):
        import anvil
        from ...Dialogs.Partway import Partway
        if anvil.alert(Partway(walk=self.w), buttons=[], role="app-dialog"):
            self.raise_event("x-reload")

    @handle("early_button", "click")
    def early_button_click(self, **event_args):
        if state.ask("Heading home now? The host is told you left. You still count as having walked.", yes="Tell the host"):
            if state.call("leave_early", self.w["id"]) is not state.FAIL:
                self.raise_event("x-reload")

    def _safe(self, on):
        if state.call("home_safe", self.w["id"], on) is not state.FAIL:
            self.w["day"]["home_safe"] = on
            self.show(self.w)

    @handle("home_button", "click")
    def home_button_click(self, **event_args):
        self._safe(True)

    @handle("home_undo_button", "click")
    def home_undo_button_click(self, **event_args):
        self._safe(False)

    @handle("ask_home_button", "click")
    def ask_home_button_click(self, **event_args):
        n = state.call("ask_home", self.w["id"])
        if n is not state.FAIL:
            state.toast("Asked %s. They see it the next time they open the app." % ui.plural(n, "person", "people"), "info", timeout=6)

    def _answer(self, what):
        if state.call("promise_kept", self.w["id"], what) is not state.FAIL:
            state.toast("Thanks, that helps the next walk.")
            self.w["day"]["promise_kept"] = what
            self.show(self.w)

    @handle("kept_yes_button", "click")
    def kept_yes_button_click(self, **event_args):
        self._answer("yes")

    @handle("kept_mostly_button", "click")
    def kept_mostly_button_click(self, **event_args):
        self._answer("mostly")

    @handle("kept_no_button", "click")
    def kept_no_button_click(self, **event_args):
        self._answer("no")

    def leave(self):
        """The page is closing: stop using this phone's position and sound, and erase the shared point."""
        self.timer.interval = 0
        if self.sharing:
            self._stop_sharing(tell=False)
        if getattr(window, "ccw", None):
            window.ccw.leave()
