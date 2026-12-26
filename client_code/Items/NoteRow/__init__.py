from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import NoteRowTemplate
from ... import state


class NoteRow(NoteRowTemplate):
    """The host's voice note at a stop: play or stop it, read the words, and (host) remove it.
    item = {id, title, words, seconds, url, mine}. One player for the whole page (theme/assets/cc-walk.js)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it, d = self.item, self.dom_nodes
        state.text(d["title"], it["title"])
        state.text(d["words"], it.get("words"))
        state.show(d["words"], bool(it.get("words")))
        secs = int(round(it.get("seconds") or 0))
        state.text(d["secs"], "%d:%02d" % (secs // 60, secs % 60) if it.get("url") else "")
        state.show(d["play"], bool(it.get("url")))
        d["play"].setAttribute("data-note", str(it["id"]))
        state.show(d["remove"], bool(it.get("mine")))
        self._state("end")

    def _state(self, what):
        on = str(what) == "play"
        state.text(self.dom_nodes["mark"], "■" if on else "▶")
        self.dom_nodes["play"].setAttribute("aria-label", ("Stop " if on else "Play ") + self.item["title"])
        if str(what) == "error":
            state.toast("That note couldn't be played. Refresh the page and try again.", "error")

    def play_click(self, event):
        window.ccw.play(str(self.item["id"]), self.item["url"], anvil.js.report_exceptions(self._state))

    def remove_click(self, event):
        self.parent.raise_event("x-remove", nid=self.item["id"])
