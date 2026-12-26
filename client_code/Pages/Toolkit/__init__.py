import anvil
from anvil import *

from ._anvil_designer import ToolkitTemplate
from ... import dialogs, lifetime, router, state, ui


class Toolkit(ToolkitTemplate):
    """#toolkit: the organiser's one screen (server: api_host.py). Templates on top (post again, delete; the first few are free),
    then one walk at a time: meeting point, wear, pace promise, reminder, limit, who is going, requests and the waitlist."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.data = state.loose({"walks": [], "templates": [], "past": [], "free_templates": 3})
        self.w = state.loose(None)
        self.walks_panel.add_event_handler("x-pick", self._pick)
        self.templates_panel.add_event_handler("x-post", self._post)
        self.templates_panel.add_event_handler("x-delete", self._delete)
        for p in (self.requests_panel, self.waitlist_panel):
            p.add_event_handler("x-act", self._person)
        self.remind_dd.items = [("A day before", 24), ("Two days before", 48), ("Three days before", 72)]
        self.load()

    def load(self, pick=None):
        res = state.call("toolkit")
        if res is not state.FAIL:
            self.data = res
        d = self.data
        keep = pick or (self.w or {}).get("id")
        self.w = ([w for w in d["walks"] if w["id"] == keep] or d["walks"] or [None])[0]
        self.templates_panel.items = d["templates"]
        self.tpl_empty.visible = not d["templates"]
        n = len(d["templates"])
        state.text(self.dom_nodes["tpl_count"], "%d of %d free" % (n, d["free_templates"]) if lifetime.badge() and n else "")
        self.past_dd.items = [(p["title"], p["id"]) for p in d["past"]]
        self.past_box.visible = bool(d["past"])
        self.tpl_box.visible = bool(d["templates"] or d["walks"] or d["past"])
        self.render()

    def render(self):
        w, d = self.w, self.dom_nodes
        self.empty_box.visible = w is None
        self.walk_box.visible = w is not None
        if w is None:
            return
        self.walks_panel.items = [{"key": x["id"], "label": "%s, %s" % (x["title"], ui.fmt_date(x["start"])), "on": x["id"] == w["id"], "cls": "",
                                   "count": len(x["people"]["requested"])} for x in self.data["walks"]]
        state.text(d["title"], w["title"])
        d["open"].setAttribute("href", "#walk/" + w["id"])
        state.text(d["facts"], "%s (%s) · from %s · %s · %s · %s" % (
            ui.fmt_when(w["start"]), ui.fmt_rel(w["start"]).lower(), w["meet_at"] or "a start to choose", ui.km(w["distance_km"]),
            "open to everyone" if w["visibility"] == "public" else "friends only", ui.plural(w["notes"], "voice note")))
        self.strip.show(w["stops"])
        c = w.get("call")
        state.text(d["call"], "No weather call yet." if not c else {"go": "You said go.", "move": "You moved it to %s." % ui.fmt_when(w["start"])}.get(c["do"], ""))
        self.meeting_box.text, self.wear_box.text = w["meeting_note"], w["wear"]
        self.promise.load(w["promise"])
        self.remind_dd.selected_value, self.remind_box.text = w["remind_h"], w["remind_text"]
        people = w["people"]
        going, ok = people["going"], len([p for p in people["going"] if p["confirmed"]])
        state.text(d["limit"], w["max_walkers"])
        state.text(d["limit_note"], "you and %s, %s left" % (ui.plural(len(going), "other"), ui.plural(max(0, w["max_walkers"] - len(going) - 1), "place")))
        state.text(d["going_h"], "%d of %d confirmed" % (ok, len(going)) if going else "Nobody else yet")
        self.remind_button.visible = ok < len(going) and w["phase"] == "before"
        self.going_panel.items = [{"card": p, "size": 34, "sub": "✓ Still in" if p["confirmed"] else "No answer yet"} for p in going]
        req, wait = people["requested"], people["waitlist"]
        self.req_box.visible, self.wait_box.visible = bool(req), bool(wait)
        came = lambda p: "🎯 Came to %d of %d walks" % (p["show_up"]["came"], p["show_up"]["total"]) if p.get("show_up") else None
        self.requests_panel.items = [{"card": p, "size": 34, "note": p.get("message"), "sub": came(p),
                                      "under": [("✓ Accept", "approve", ["cc-btn", "sm"]), ("Decline", "reject", ["cc-btn", "ghost", "sm"])]} for p in req]
        state.text(d["wait_h"], "Waitlist, %d" % len(wait))
        self.waitlist_panel.items = [{"card": p, "size": 34, "sub": came(p)} for p in wait]

    def _pick(self, key=None, **event_args):
        self.w = [w for w in self.data["walks"] if w["id"] == key][0]
        self.render()

    # ------------------------------------------------------------ the walk
    def _fields(self):
        return {"meeting_note": self.meeting_box.text, "wear": self.wear_box.text, "promise": self.promise.value,
                "remind_h": self.remind_dd.selected_value, "remind_text": self.remind_box.text}

    def _save(self, fields, msg=None):
        res = state.call("toolkit_save", self.w["id"], fields)
        if res is state.FAIL:
            return False
        self.data["walks"] = [res if w["id"] == res["id"] else w for w in self.data["walks"]]
        self.w = res
        self.render()
        if msg:
            state.toast(msg)
        return True

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        self._save(self._fields(), "Saved.")

    def _limit(self, by):
        waiting = len(self.w["people"]["waitlist"])
        fields = self._fields()  # what is typed stays typed
        fields["max_walkers"] = self.w["max_walkers"] + by
        if self._save(fields):
            moved = waiting - len(self.w["people"]["waitlist"])
            if moved > 0:
                state.toast("%s moved up from the waitlist." % ui.plural(moved, "person", "people"))

    @handle("less_button", "click")
    def less_button_click(self, **event_args):
        self._limit(-1)

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        self._limit(1)

    @handle("remind_button", "click")
    def remind_button_click(self, **event_args):
        if self.remind_box.text != self.w["remind_text"] and not self._save(self._fields()):
            return
        n = state.call("remind_now", self.w["id"])
        if n is not state.FAIL:
            state.toast("%s asked, in the app." % ui.plural(n, "person", "people"))

    @handle("call_button", "click")
    def call_button_click(self, **event_args):
        f = state.call("walk_forecast", self.w["id"], quiet=True)
        if dialogs.weather_call(self.w, None if f is state.FAIL else f):
            self.load()

    @handle("edit_button", "click")
    def edit_button_click(self, **event_args):
        router.go("edit/" + self.w["id"])

    def _person(self, action=None, uid=None, **event_args):
        if action in ("approve", "reject"):
            if state.call("host_decide", self.w["id"], uid, action == "approve") is not state.FAIL:
                state.toast("Welcome aboard! 🎉" if action == "approve" else "Declined", "ok" if action == "approve" else "info")
                self.load()

    # ------------------------------------------------------------ templates
    def _template(self, walk_id, title):
        if not self.data.get("can_add", True):
            lifetime.offer("More than %d templates" % self.data["free_templates"])
            return
        from ...Dialogs.Prompt import Prompt
        name = anvil.alert(Prompt(title="Name this template", sub="Only you see it. Empty keeps “%s”." % title, placeholder="e.g. First Saturday canal walk",
                                  yes="Save it", label="Template name"), buttons=[], role="app-dialog")
        if name is None or name is False:
            return
        if state.call("template_save", walk_id, name) is not state.FAIL:
            state.toast("Saved. Post it again whenever you like.")
            self.load()

    @handle("template_button", "click")
    def template_button_click(self, **event_args):
        if self._save(self._fields()):
            self._template(self.w["id"], self.w["title"])

    @handle("past_button", "click")
    def past_button_click(self, **event_args):
        pid = self.past_dd.selected_value
        if pid:
            self._template(pid, [p["title"] for p in self.data["past"] if p["id"] == pid][0])

    def _post(self, t=None, **event_args):
        t = t or {}
        from ...Dialogs.PostTemplate import PostTemplate
        wid = anvil.alert(PostTemplate(t=t), buttons=[], role="app-dialog")
        if wid:
            state.toast("Posted. Your crew can see it now." if t["crew"] else "Posted.")
            state.refresh_me()
            self.load(pick=wid)

    def _delete(self, t=None, **event_args):
        t = t or {}
        if state.ask("Delete the template “%s”? Walks you posted from it stay." % t["name"], yes="Delete it"):
            if state.call("template_delete", t["id"]) is not state.FAIL:
                self.load()
