# ==============================================================================
# AutoMine_state.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: Shared mutable navigation state (facing, last position, step/edge memory).
#          Replaces the old global variables so every module sees the same values.
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #11, 12 there.
# ==============================================================================

class MineState(object):
    def __init__(self):
        self.reset()

    def reset(self):
        self.facing_idx = 7          # index into DIRS_8 (7 = Northwest)
        self.last_pos = None
        self.recent_edges = []
        self.recent_positions = []
        self.step_history = []


state = MineState()
