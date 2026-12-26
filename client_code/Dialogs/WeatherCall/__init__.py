from anvil import *

from ._anvil_designer import WeatherCallTemplate
from ... import state, ui

CALLS = [("go", "☀️ Go", "We walk as planned"), ("move", "🕘 Move", "Another time"), ("cancel", "🌧️ Cancel", "Not this time")]
EFFECT = {
    "go": "Everyone going, waiting or invited gets a message in the app, and the walk's page and public page say it's on.",
    "move": "Everyone gets the new time in the app and is asked “Still in?” again. Anyone who can't make it frees their place with one tap, "
            "and it goes to the next person waiting.",
    "cancel": "Everyone gets a message in the app, and the walk's page and public page say it's cancelled. This can't be undone.",
}


class WeatherCall(WeatherCallTemplate):
    """The host's weather call: go, move or cancel. The forecast is shown to help; nothing is ever decided by the app.
    walk = {id, title, start, going?}, forecast = walk_forecast's dict or None. Closes with the call made, or None."""

    def __init__(self, walk=None, forecast=None, **properties):
        super().__init__(**properties)
        self.walk, self.pick = walk or {}, "go"
        f = forecast if isinstance(forecast, dict) else None
        sky = "Forecast: %s, %s°C%s." % (f["label"].lower(), round(f["temp"]), ", %s%% chance of rain" % f["rain"] if f.get("rain") is not None else "") \
            if f else "No forecast can be shown right now."
        state.text(self.dom_nodes["sub"], "“%s”, %s. %s You decide." % (self.walk.get("title"), ui.fmt_when(self.walk.get("start")), sky))
        d = ui.local(self.walk.get("start"))
        self.when_picker.date = d.replace(tzinfo=None) if d else None
        self.opts_panel.add_event_handler("x-pick", self._pick)
        self._draw()

    def _draw(self):
        self.opts_panel.items = [{"key": k, "title": t, "sub": s, "on": k == self.pick} for k, t, s in CALLS]
        self.when_part.visible = self.pick == "move"
        self.note_box.placeholder = {"go": "e.g. Bring a rain jacket, showers until ten", "move": "e.g. The storm passes by noon",
                                     "cancel": "e.g. Too icy on the towpath, next week instead"}[self.pick]
        state.text(self.dom_nodes["effect"], EFFECT[self.pick])
        self.send_button.role = ["cc-btn", "danger"] if self.pick == "cancel" else ["cc-btn"]
        self.send_button.text = {"go": "Tell everyone it's on", "move": "Move it and tell everyone", "cancel": "Cancel the walk"}[self.pick]

    def _pick(self, key="go", **event_args):
        self.pick = key
        self._draw()

    @handle("send_button", "click")
    def send_button_click(self, **event_args):
        new = self.when_picker.date if self.pick == "move" else None
        if self.pick == "move" and new is None:
            state.toast("Pick the new time first.", "warning")
            return
        done = state.busy(self.send_button, "Telling everyone…")
        res = state.call("weather_call", self.walk["id"], self.pick, new, self.note_box.text, state.browser_tz(new) if new else None)
        done()
        if res is state.FAIL:
            return
        state.toast({"go": "It's on ☀️ Everyone sees it in the app", "move": "Moved, and everyone is asked again 🕘", "cancel": "Cancelled. Everyone sees it in the app."}[self.pick])
        self.raise_event("x-close-alert", value=self.pick)

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
