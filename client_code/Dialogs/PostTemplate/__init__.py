import datetime

from anvil import *

from ._anvil_designer import PostTemplateTemplate
from ... import state, ui


class PostTemplate(PostTemplateTemplate):
    """Post a walk from a saved template: the date is already next week's, the crew can be invited. Closes with the new walk's id."""

    def __init__(self, t=None, **properties):
        super().__init__(**properties)
        t = state.loose(t or {})
        self.t = t
        state.text(self.dom_nodes["title"], "Post “%s”" % t["name"])
        state.text(self.dom_nodes["sub"], "Route, meeting point, limit, pace promise, reminder and voice notes come along. Change anything afterwards.")
        now = ui.now_local().replace(tzinfo=None)
        h, m = [int(x) for x in t["time"].split(":")]
        d = datetime.datetime(now.year, now.month, now.day, h, m)
        if isinstance(t.get("weekday"), (int, float)):
            d += datetime.timedelta(days=(int(t["weekday"]) - d.weekday()) % 7)
        while d < now + datetime.timedelta(hours=12):
            d += datetime.timedelta(days=7)
        self.when_picker.date = d
        self.when_picker.min_date = now.date()
        self.crew_box.visible = t["crew"] > 0
        self.crew_box.text = "Invite last time's crew (%d)" % t["crew"]

    @handle("post_button", "click")
    def post_button_click(self, **event_args):
        when = self.when_picker.date
        if not when:
            state.toast("Pick a date and time.", "warning")
            return
        done = state.busy(self.post_button, "Posting…")
        wid = state.call("template_post", self.t["id"], when, state.browser_tz(when), bool(self.crew_box.visible and self.crew_box.checked))
        done()
        if wid is not state.FAIL:
            self.raise_event("x-close-alert", value=wid)

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
