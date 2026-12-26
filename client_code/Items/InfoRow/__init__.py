from anvil import *

from ._anvil_designer import InfoRowTemplate
from ... import state


class InfoRow(InfoRowTemplate):
    """One plain fact: emoji, label, value (the pace promise, what to wear). item = {e, label, value}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        for k in ("e", "label", "value"):
            state.text(self.dom_nodes[k], self.item.get(k))
