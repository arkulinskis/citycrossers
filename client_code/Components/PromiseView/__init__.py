from anvil import *

from ._anvil_designer import PromiseViewTemplate
from ... import state, ui


class PromiseView(PromiseViewTemplate):
    """The host's pace promise in plain words. Only what the host stated: anything else is listed as "not stated"."""

    def show(self, promise, wear=""):
        said, missing = ui.promise_rows(promise)
        if wear:
            said.append({"e": "🧥", "label": "What to wear or bring:", "value": wear})
        self.rows_panel.items = said
        text = ""
        if missing and len(missing) == len(ui.PROMISE):
            text = "The host hasn't stated a pace promise for this walk. Ask before you join if it matters to you."
        elif missing:
            text = "Not stated: %s." % ", ".join(missing)
        state.text(self.dom_nodes["missing"], text)
        state.show(self.dom_nodes["missing"], bool(text))
