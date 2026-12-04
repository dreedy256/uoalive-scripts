# ==============================================================================
# AutoMine_weight.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: Weight checks and smelting (calls AutoSmelt.py; emergency smelt onto the beetle).
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #1, 5, 7, 8 there.
# ==============================================================================

from AutoMine_api import Items, Misc, Player, Target
from AutoMine_config import (
    HARD_STOP_BUFFER,
    IRON_HUE,
    ORE_IDS,
    SMALL_ORE_ID,
    SMELT_SCRIPT_NAME,
)
from AutoMine_beetle import (
    ensure_combat_ready,
    ensure_fire_beetle_nearby,
    find_fire_beetle,
    recall_fire_beetle,
)


def is_overloaded():
    return Player.Weight > Player.MaxWeight


def is_too_heavy():
    return Player.Weight >= (Player.MaxWeight + HARD_STOP_BUFFER)


def has_smeltable_ore():
    for item in Player.Backpack.Contains:
        if item.ItemID in ORE_IDS:
            req = 2 if item.ItemID == SMALL_ORE_ID else 1
            if item.Amount >= req:
                return True
    return False


def fast_smelt_emergency():
    beetle = find_fire_beetle(max_range=18)
    if beetle is None:
        return False

    if Player.DistanceTo(beetle) > 2:
        recall_fire_beetle(wait_ms=2500)
        beetle = find_fire_beetle(max_range=18)

    if beetle is None or Player.DistanceTo(beetle) > 2:
        return False

    smelted_any = False
    iron_piles = [
        i for i in Player.Backpack.Contains
        if i.ItemID in ORE_IDS and i.Hue == IRON_HUE and i.Amount >= (2 if i.ItemID == SMALL_ORE_ID else 1)
    ]
    for pile in iron_piles:
        if Player.IsGhost:
            break
        obj = Items.FindBySerial(pile.Serial)
        if obj is None:
            continue
        if Target.HasTarget():
            Target.Cancel()
            Misc.Pause(100)
        Items.UseItem(obj)
        if Target.WaitForTarget(1200, False):
            Target.TargetExecute(beetle.Serial)
            smelted_any = True
            Misc.Pause(700)

    if is_overloaded():
        colored_piles = [
            i for i in Player.Backpack.Contains
            if i.ItemID in ORE_IDS and i.Hue != IRON_HUE and i.Amount >= (2 if i.ItemID == SMALL_ORE_ID else 1)
        ]
        for pile in colored_piles:
            if not is_overloaded() or Player.IsGhost:
                break
            obj = Items.FindBySerial(pile.Serial)
            if obj is None:
                continue
            if Target.HasTarget():
                Target.Cancel()
                Misc.Pause(100)
            Items.UseItem(obj)
            if Target.WaitForTarget(1200, False):
                Target.TargetExecute(beetle.Serial)
                smelted_any = True
                Misc.Pause(700)

    return smelted_any


def run_auto_smelt():
    if not has_smeltable_ore():
        return False

    if Target.HasTarget():
        Target.Cancel()
        Misc.Pause(150)

    ensure_fire_beetle_nearby(max_wait_ms=4000)

    Player.HeadMessage(68, "Overloaded! Running AutoSmelt.py...")
    if not Misc.ScriptStatus(SMELT_SCRIPT_NAME):
        Misc.ScriptRun(SMELT_SCRIPT_NAME)
        Misc.Pause(400)

    waited_ms = 0
    while Misc.ScriptStatus(SMELT_SCRIPT_NAME) and not Player.IsGhost and waited_ms < 60000:
        Misc.Pause(250)
        waited_ms += 250

    Misc.Pause(300)
    ensure_combat_ready()
    return True


def handle_weight_limit(force_smelt=False):
    if force_smelt or is_overloaded():
        run_auto_smelt()
    return not is_too_heavy()
