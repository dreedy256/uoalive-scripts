# ==============================================================================
# AutoMine_api.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: One place that pulls in the Razor Enhanced API objects and .NET types.
#          Every other AutoMine_*.py file imports them from here. If an import
#          error ever mentions RazorEnhanced or System, this is the only file to fix.
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #(none) there.
# ==============================================================================

from RazorEnhanced import Player, Items, Misc, Mobiles, Target, Journal, Gumps, Statics
from System.Collections.Generic import List
from System import Int32, Byte
