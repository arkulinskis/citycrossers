from anvil import *

from ._anvil_designer import OrderLineTemplate
from ... import state


class OrderLine(OrderLineTemplate):
    """One line of the group order: item = {a, b} ("3 ×", "flat white" or "Ana", "flat white")."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.text(self.dom_nodes["a"], self.item["a"])
        state.text(self.dom_nodes["b"], self.item["b"])
