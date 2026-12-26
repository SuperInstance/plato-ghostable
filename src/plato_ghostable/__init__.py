"""Ghostable trait — mark tiles/agents for lifecycle: active, ghost, resurrected.
Part of the PLATO framework."""
from .ghostable import (
    AfterlifeReef,
    DecayEvent,
    Ghostable,
    GhostableSystem,
    GhostState,
    GhostTile,
    ResurrectionCondition,
    TileState,
)

__version__ = "0.1.0"
__all__ = [
    "AfterlifeReef",
    "DecayEvent",
    "Ghostable",
    "GhostableSystem",
    "GhostState",
    "GhostTile",
    "ResurrectionCondition",
    "TileState",
]
