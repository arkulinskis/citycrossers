from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import VoiceNoteTemplate
from ... import state


class VoiceNote(VoiceNoteTemplate):
    """The host records a short story for a stop (cc-walk.js uses the browser's recorder), or writes it. Closes with True."""

    def __init__(self, walk_id=None, spot=None, name="", **properties):
        super().__init__(**properties)
        self.walk_id, self.spot = walk_id, spot
        self.media, self.seconds = state.loose(None), 0
        state.text(self.dom_nodes["title"], "A story at %s" % name)
        self.stop_button.visible = False
        state.show(self.dom_nodes["listen"], False)
        self.record_button.visible = bool(window.ccw.rec.supported())
        self._t = anvil.js.report_exceptions(self._tick)

    def _tick(self, secs):
        s = int(secs)
        state.text(self.dom_nodes["secs"], "%d:%02d" % (s // 60, s % 60))
        if secs >= 90 and self.stop_button.visible:
            self._stop()

    @handle("record_button", "click")
    def record_button_click(self, **event_args):
        try:
            window.ccw.rec.start(self._t)
        except Exception as e:
            state.toast(state.clean_msg(e).replace("Error: ", ""), "error")
            return
        self.media = None
        state.show(self.dom_nodes["listen"], False)
        state.cls(self.dom_nodes["rec"], "on", True)
        self.record_button.visible, self.stop_button.visible = False, True

    def _stop(self):
        self.stop_button.visible = False
        r = window.ccw.rec.stop()
        state.cls(self.dom_nodes["rec"], "on", False)
        self.record_button.visible, self.record_button.text = True, "🎙️ Record again"
        if r:
            self.media, self.seconds = anvil.js.to_media(r.blob), r.seconds
            self.dom_nodes["listen"].src = window.ccw.url(r.blob)
            state.show(self.dom_nodes["listen"], True)

    @handle("stop_button", "click")
    def stop_button_click(self, **event_args):
        self._stop()

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        if self.stop_button.visible:
            self._stop()
        if self.media is None and len((self.words_box.text or "").strip()) < 3:
            state.toast("Record something, or write a few words.", "warning")
            return
        done = state.busy(self.save_button, "Saving…")
        res = state.call("add_note", self.walk_id, self.spot, self.title_box.text, self.words_box.text, self.media, self.seconds)
        done()
        if res is not state.FAIL:
            state.toast("Pinned. People going can play it at the stop.")
            self.raise_event("x-close-alert", value=True)

    @handle("", "hide")
    def form_hide(self, **event_args):
        window.ccw.rec.cancel()

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
