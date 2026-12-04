# ==============================================================================
# AutoMine_tools.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: Pickaxe/shovel lookup (skips Jacob's) and Tinkering-gump shovel crafting.
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #2 there.
# ==============================================================================

from AutoMine_api import Gumps, Items, Journal, Misc, Player, Target
from AutoMine_config import (
    BTN_MAKE_SHOVEL,
    INGOT_ID,
    IRON_HUE,
    MAX_CRAFT_ATTEMPTS,
    TINKER_GUMP_ID,
    TINKER_TOOL_IDS,
    TOOL_IDS,
)


def is_jacobs_pickaxe(item):
    if item is None:
        return False
    if item.Name and "jacob" in item.Name.lower():
        return True
    props = Items.GetPropStringList(item.Serial)
    if props:
        for line in props:
            if "jacob" in line.lower():
                return True
    return False


def get_tool():
    for item in Player.Backpack.Contains:
        if item.ItemID in TOOL_IDS and not is_jacobs_pickaxe(item):
            return item
    return None


def count_tools():
    total = 0
    for item in Player.Backpack.Contains:
        if item.ItemID in TOOL_IDS and not is_jacobs_pickaxe(item):
            total += 1
    return total


def get_tinker_tool():
    for item in Player.Backpack.Contains:
        if item.ItemID in TINKER_TOOL_IDS:
            return item
    return None


def count_iron_ingots():
    total = 0
    for item in Player.Backpack.Contains:
        if item.ItemID == INGOT_ID and item.Hue == IRON_HUE:
            total += item.Amount
    return total


def find_open_tinker_gump():
    try:
        all_gumps = Gumps.AllGumpIDs()
        if not all_gumps:
            return 0
        if TINKER_GUMP_ID in all_gumps:
            return TINKER_GUMP_ID
        for gid in all_gumps:
            lines = Gumps.GetLineList(gid, False)
            if lines:
                for line in lines:
                    if "TINKERING MENU" in str(line).upper():
                        return gid
    except Exception:
        pass
    return 0


def craft_shovels(target_count=1):
    if get_tinker_tool() is None:
        Player.HeadMessage(38, "No Tinker's Tools (0x1EB8/0x1EBC) found in backpack!")
        return False

    if count_iron_ingots() < 4:
        Player.HeadMessage(38, "Not enough Iron Ingots in backpack to craft shovels!")
        return False

    if Target.HasTarget():
        Target.Cancel()
        Misc.Pause(200)

    Player.HeadMessage(68, "Crafting a fresh shovel...")
    attempts = 0
    active_gump = 0

    while not Player.IsGhost and count_tools() < target_count and attempts < MAX_CRAFT_ATTEMPTS:
        attempts += 1

        if count_iron_ingots() < 4:
            Player.HeadMessage(38, "Ran out of Iron Ingots while crafting shovels!")
            break

        tinker_tool = get_tinker_tool()
        if tinker_tool is None:
            Player.HeadMessage(38, "Ran out of Tinker's Tools while crafting shovels!")
            break

        tool_serial = tinker_tool.Serial

        active_gump = find_open_tinker_gump()
        if active_gump == 0:
            Journal.Clear()
            Misc.Pause(650)
            Items.UseItem(tool_serial)

            waited = 0
            while waited < 2500 and active_gump == 0:
                Misc.Pause(150)
                waited += 150
                active_gump = find_open_tinker_gump()

        if active_gump != 0:
            Gumps.SendAction(active_gump, BTN_MAKE_SHOVEL)
            Misc.Pause(2200)
        else:
            if Journal.Search("worn out") or Items.FindBySerial(tool_serial) is None:
                Player.HeadMessage(53, "Tinker's Tool broke; switching to next tool...")
            Misc.Pause(400)

    final_gump = find_open_tinker_gump()
    if final_gump != 0:
        Gumps.SendAction(final_gump, 0)
        Misc.Pause(300)

    if count_tools() < target_count:
        Player.HeadMessage(38, "Failed to craft a shovel after " + str(attempts) + " attempts.")

    return get_tool() is not None


def ensure_tool():
    tool = get_tool()
    if tool is not None:
        return tool
    if craft_shovels(1):
        return get_tool()
    return None
