from anvil import *

from ._anvil_designer import PromiseEditTemplate
from ... import state, ui


class PromiseEdit(PromiseEditTemplate):
    """The host states the pace promise: six questions, each may stay "Not stated". load(promise), then .value (a dict)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self._dd = {k: getattr(self, k + "_dd") for k, _e, _l, _o in ui.PROMISE}
        for k, _e, _l, options in ui.PROMISE:
            self._dd[k].items = [("Not stated", "")] + [(text[0].upper() + text[1:], v) for v, text in options]

    def load(self, promise):
        for k, dd in self._dd.items():
            dd.selected_value = str((promise or {}).get(k) or "")

    @property
    def value(self):
        return {k: dd.selected_value for k, dd in self._dd.items() if dd.selected_value}
