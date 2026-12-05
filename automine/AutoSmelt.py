# ==============================================================================
# SCRIPT: AutoSmelt.py
# SHARD: UOAlive (ServUO / ClassicUO + Razor Enhanced IronPython)
#
# *** IMPORTANT NOTE FOR AI ASSISTANTS / CODE REVIEWERS ***
# DO NOT REMOVE OR CONDENSE ANY COMMENTS IN THIS FILE. Keep all header
# documentation, technical notes, and inline comments intact whenever editing
# or returning this script. Always preserve the full comment block at the top.
#
# GOAL & PLAYSTYLE:
# - Auto-targets your Fire Beetle (Serial 0x17341008, or any nearby Fire Beetle
#   0x00A9 within 2 tiles) without prompting. Falls back to a manual forge
#   target prompt only if no Fire Beetle is within 2 tiles.
# - Dynamically checks your live Mining skill against each ore's 100% smelt
#   threshold on UOAlive (MinSkill + 25.0):
#     * Bulk-smelts plain Iron Ore (Hue 0x0000) and any colored ore whose
#       100% smelt threshold your current Mining skill meets or exceeds in
#       full stacks for fast clearing without fizzle losses.
#     * Splits higher-tier colored ores where your Mining skill is still below
#       the 100% threshold 1 piece at a time (or 2 for small 0x19B7 piles) to
#       maximize skill gains and prevent fizzle losses.
# - Smelts backpack ore piles FIRST to immediately free up carry weight, then
#   pulls from ore piles on the ground within 2 tiles of the forge/character.
# - Merges loose small ores (0x19B7) of matching Hue onto any existing stack
#   of that same Hue once at startup so 1-piece 0x19B7 piles don't get stranded.
#
# TECHNICAL NOTES & SHARD QUIRKS SOLVED (DO NOT RE-INTRODUCE):
# 1. UO Object Action Delay: Splitting/moving an item via Items.Move triggers
#    UO's ~650ms action cooldown ("You must wait to perform another action.").
#    Always pause 650ms after a split/move lands before calling Items.UseItem,
#    and retry if "You must wait to perform another action" appears.
# 2. Failed Smelt Retries: Failing a smelt check ("You burn away the impurities")
#    leaves a 1-ore piece to be retried; allow up to 5 attempts per serial.
# ==============================================================================

from System.Collections.Generic import List
from System import Int32

ORE_IDS = [0x19B9, 0x19B8, 0x19BA, 0x19B7]
SMALL_ORE_ID = 0x19B7  # Only this graphic requires 2 ore per ingot
IRON_HUE = 0x0000      # Plain Iron Ore hue

# Minimum Mining skill required for 100% smelt success (zero fizzle loss) on UOAlive
SMELT_100_THRESHOLDS = {
    0x0000: 75.0,   # Iron
    0x0973: 90.0,   # Dull Copper
    0x0966: 95.0,   # Shadow Iron
    0x096D: 100.0,  # Copper
    0x0972: 105.0,  # Bronze
    0x08A5: 110.0,  # Golden
    0x0979: 115.0,  # Agapite
    0x089F: 120.0,  # Verite
    0x08AB: 124.0,  # Valorite (requires +4/+5 Mining Gloves)
}

FIRE_BEETLE_SERIAL = 0x17341008
FIRE_BEETLE_BODY = 0x00A9

def can_bulk_smelt(hue):
    # Reads live skill (includes any future +skill gear/gloves automatically)
    current_mining = Player.GetSkillValue("Mining")
    # Default to 125.0 for unknown/custom hues so they safely smelt 1-by-1
    req_skill = SMELT_100_THRESHOLDS.get(hue, 125.0)
    return current_mining >= req_skill

def find_fire_beetle():
    beetle = Mobiles.FindBySerial(FIRE_BEETLE_SERIAL)
    if beetle is not None and Player.DistanceTo(beetle) <= 2:
        return beetle

    # Fallback: find any nearby Fire Beetle within 2 tiles
    f = Mobiles.Filter()
    f.Enabled = True
    f.RangeMax = 2
    f.Bodies = List[Int32]([FIRE_BEETLE_BODY])
    found = Mobiles.ApplyFilter(f)
    if found and len(found) > 0:
        return found[0]
    return None

def needed_amount(item_id):
    return 2 if item_id == SMALL_ORE_ID else 1

def get_ground_ores():
    filt = Items.Filter()
    filt.Enabled = True
    filt.OnGround = True
    filt.RangeMax = 2
    ground_items = Items.ApplyFilter(filt)
    ores = []
    if ground_items:
        for i in ground_items:
            if i.ItemID in ORE_IDS:
                ores.append(i)
    return ores

def combine_small_ores():
    # Gather all ore stacks of the same color (Hue) across backpack and ground (within 2 tiles)
    all_ores = [i for i in Player.Backpack.Contains if i.ItemID in ORE_IDS] + get_ground_ores()

    by_hue = {}
    for item in all_ores:
        by_hue.setdefault(item.Hue, []).append(item)

    merged_any = False

    # For each color, merge any small (0x19B7) piles onto the largest pile of that same color
    for hue, items_of_hue in by_hue.items():
        if len(items_of_hue) < 2:
            continue

        dest = max(items_of_hue, key=lambda x: x.Amount)
        for item in items_of_hue:
            if item.Serial != dest.Serial and item.ItemID == SMALL_ORE_ID:
                d_obj = Items.FindBySerial(dest.Serial)
                s_obj = Items.FindBySerial(item.Serial)
                if d_obj is not None and s_obj is not None:
                    Items.Move(s_obj, d_obj.Serial, s_obj.Amount)
                    Misc.Pause(850)
                    merged_any = True

    return merged_any

def find_ready_piece():
    # 1. Any ore stack at 100% smelt skill in backpack is ready to bulk-smelt as-is
    for item in Player.Backpack.Contains:
        if item.ItemID in ORE_IDS and can_bulk_smelt(item.Hue):
            if item.Amount >= needed_amount(item.ItemID):
                return item

    # 2. Sub-100% colored ore: only ready when isolated to 1 piece (or 2 for 0x19B7)
    for item in Player.Backpack.Contains:
        if item.ItemID in ORE_IDS and not can_bulk_smelt(item.Hue):
            if item.Amount == needed_amount(item.ItemID):
                return item

    return None

def wait_for_ready_piece(timeout_ms=1800):
    elapsed = 0
    while elapsed < timeout_ms:
        p = find_ready_piece()
        if p is not None:
            # Wait out UO's post-move object action delay so UseItem isn't blocked
            Misc.Pause(650)
            return p
        Misc.Pause(150)
        elapsed += 150
    return None

def find_colored_backpack_stack():
    # Finds any backpack stack whose hue is still below your 100% smelt threshold
    for item in Player.Backpack.Contains:
        if item.ItemID in ORE_IDS and not can_bulk_smelt(item.Hue):
            if item.Amount > needed_amount(item.ItemID):
                return item
    return None

def find_ground_ore():
    for item in get_ground_ores():
        if item.Amount >= needed_amount(item.ItemID):
            return item
    return None

beetle = find_fire_beetle()
if beetle is not None:
    forge_target = beetle.Serial
else:
    forge_target = Target.PromptTarget("No Fire Beetle in range — click a Forge to smelt!")
    if forge_target == -1:
        Player.HeadMessage(38, "Smelting canceled.")
        Misc.ScriptStop("AutoSmelt.py")

mining_skill = Player.GetSkillValue("Mining")
Player.HeadMessage(68, "Starting Auto-Smelt (Mining: {:.1f})!".format(mining_skill))
combine_small_ores()

last_serial = None
stuck_count = 0
did_final_merge = False

while not Player.IsGhost:
    # 1. Check for bulk-ready ore or an isolated sub-100% ore piece in backpack
    piece = find_ready_piece()

    # 2. Split 1 piece (or 2 if 0x19B7) from sub-100% backpack stacks
    if piece is None:
        bp_stack = find_colored_backpack_stack()
        if bp_stack is not None:
            req = needed_amount(bp_stack.ItemID)
            Items.Move(bp_stack, Player.Backpack.Serial, req, 45, 65)
            piece = wait_for_ready_piece(1800)

    # 3. Once backpack stacks are cleared, pull from GROUND piles within 2 tiles
    if piece is None:
        ground_stack = find_ground_ore()
        if ground_stack is not None:
            # Pull full stack if at 100% smelt skill, or 1-by-1 (2 for 0x19B7) if below
            req = ground_stack.Amount if can_bulk_smelt(ground_stack.Hue) else needed_amount(ground_stack.ItemID)
            Items.Move(ground_stack, Player.Backpack.Serial, req, 45, 65)
            piece = wait_for_ready_piece(1800)

    # 4. Before quitting, run at most ONE final merge check for leftover 0x19B7 piles
    if piece is None:
        if not did_final_merge:
            did_final_merge = True
            if combine_small_ores():
                continue

        bp_ores = [i for i in Player.Backpack.Contains if i.ItemID in ORE_IDS]
        if bp_ores:
            Player.HeadMessage(53, "Finished! (1 single small ore left over - needs 2 to smelt)")
        else:
            Player.HeadMessage(68, "All backpack and ground ore piles finished!")
        break

    # Safety guard against looping infinitely on an un-smeltable serial
    if piece.Serial == last_serial:
        stuck_count += 1
        if stuck_count >= 5:
            Player.HeadMessage(38, "Stopped: ore piece could not be smelted.")
            break
    else:
        last_serial = piece.Serial
        stuck_count = 0

    # 5. Smelt the piece/stack on the Fire Beetle or Forge
    if Target.HasTarget():
        Target.Cancel()
        Misc.Pause(150)

    Items.UseItem(piece)
    if Target.WaitForTarget(1500, False):
        Target.TargetExecute(forge_target)
        Misc.Pause(750)
    else:
        # If UO object action delay blocked UseItem, wait out the cooldown and retry
        Misc.Pause(750)
        if stuck_count > 0:
            stuck_count -= 1
