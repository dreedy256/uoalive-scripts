# ==============================================================================
# SCRIPT: AutoMine.py
# SHARD: UOAlive (ServUO / ClassicUO + Razor Enhanced IronPython)
#
# CRITICAL INSTRUCTION FOR FUTURE AI / SCRIPT UPDATES:
# - NEVER drop any active behavioral requirements, pathing rules, or verified
#   shard quirks in this header. When an old mechanism is replaced by a better
#   design, update or replace only the obsolete note rather than leaving
#   contradictory instructions behind, and append any newly discovered rules.
#
# GOAL & PLAYSTYLE:
# - Hands-free mining loop: Steers along mountain cliffs/caves using true
#   1-tile Left-Hand-on-the-Wall maze navigation, enters safe walk-in caves
#   along the left wall, sweeps the interior left wall without bouncing
#   up-and-down, exits back onto the exterior left wall, locks onto active ore
#   veins on your left, and digs until empty.
# - Combat-Ready Startup & War-Mode Independent Execution:
#   Automatically enables War Mode (Player.SetWarMode(True)) and starts
#   autoAttack.py on script startup (and after every dismount) so autoAttack.py
#   works immediately without manual toggling. Toggling War Mode ON or OFF
#   (manually via Tab, during mounting, or by autoAttack.py) will NEVER stop
#   AutoMine.py. Use Razor Enhanced's Stop button when you want to halt.
# - 8 Core Left-Hand-on-the-Wall Maze Pathing Rules:
#   1. Strict 1-Tile Left-Hand Wall Contact: Always step 1 tile at a time using
#      8-way priority while maintaining strict 1-tile left-hand contact
#      (Left 90, Front-Left 45, or Back-Left 135) with an impassable cliff or
#      cave wall. Never count a wall 2 tiles away as valid contact—which
#      eliminates up-and-down bouncing along straight walls.
#   2. Enter Mining Caves, Block Dungeons: Automatically turn left into
#      open-world walk-in mining caves and safe mountain cave archways
#      (is_safe_cave_archway), while blocking all known dungeon entrances
#      (KNOWN_DUNGEON_ENTRANCES) and dungeon warning statics (skulls, bones,
#      spiderwebs, braziers).
#   3. Interior Cave Sweep & Clean Exit: Inside a cave, mine floor/wall veins
#      on your left while following the interior left wall all the way around
#      and back out the entrance without getting trapped in narrow 2-tile
#      nooks (LAST_POS + RECENT_EDGES anti-oscillation memory).
#   4. Seamless Cave Exit: Upon exiting a cave archway, immediately re-latch
#      onto the exterior left-hand wall and continue traversing.
#   5. No Cross-Road Jumping: Only mine veins on your left, front-left, or
#      directly ahead within 2 tiles (find_left_wall_veins_here); never cross
#      a narrow road or gorge to mine the opposite right-hand wall.
#   6. Hairpin / V-Spur Wrapping: Wrap cleanly around sharp V-shaped rock spurs
#      and 180-degree hairpin turns without walking off the wall into open
#      space.
#   7. Long-Wall Traversal & Vein Cooldowns: Traverse long continuous walls
#      smoothly without zig-zagging, marking empty 8x8 vein clusters on a
#      time-based cooldown (DEPLETED_COOLDOWN_SEC) so caves and routes can be
#      looped continuously.
#   8. Anti-Oscillation & Dead-End Pocket Escape: Track LAST_POS, recent
#      directed edges (RECENT_EDGES), and a 12-step sliding window
#      (STEP_HISTORY / is_stuck_in_loop) so if the character bounces across <= 3
#      unique tiles over 8+ steps, escape_stuck_pocket() pathfinds 4-6 tiles
#      out toward the open exit onto a fresh wall-adjacent tile without losing
#      wall contact.
# - Proactive Monster & Ambush Protection (9-Step Order of Operations):
#   1. Detects ambushes ("You have been ambushed!", UOAlive Encounter status
#      gump 0x2e29c88e), HP loss, or ANY wandering Gray/Criminal/Orange/Red
#      monster (Notoriety 3-6, filtering out passive wildlife like timber
#      wolves/panthers/cougars/deer) within 16 tiles on your Z-level BEFORE it
#      can swing at you or your pet.
#   2. Immediately says "all stop" then "all follow me" so if a monster agros
#      your Fire Beetle first, the beetle halts and returns instead of running
#      off; fast-smelts ore directly onto your beetle if overloaded so carry
#      weight never blocks mounting.
#   3. Drops War Mode (Player.SetWarMode(False)) so ServUO permits mounting.
#   4. Mounts your Fire Beetle (Mobiles.UseMobile(beetle)) to keep it safe.
#   5. Re-enables War Mode (Player.SetWarMode(True)).
#   6. Ensures autoAttack.py is running (Misc.ScriptRun("autoAttack.py")).
#   7. Stays mounted while all monsters are killed and the area/Encounter gump
#      (0x2e29c88e) stays clear for 5 seconds.
#   8. Dismounts (Mobiles.UseMobile(Player.Serial)) so you can mine again.
#   9. Verifies War Mode is still ON and autoAttack.py is still running, then
#      immediately resumes left-hand wall mining.
# - Delegates routine smelting to AutoSmelt.py (Single Source of Truth):
#   Whenever routine smelting is needed outside of an ambush, AutoMine.py calls
#   Misc.ScriptRun("AutoSmelt.py") and waits via Misc.ScriptStatus("AutoSmelt.py")
#   until AutoSmelt.py completes.
# - Immediate Overload Prevention (Combat/Escape Ready):
#   As soon as Player.Weight > Player.MaxWeight (overloaded) AND smeltable ore
#   exists in your backpack, immediately runs AutoSmelt.py (at startup, before
#   each dig, right after any successful dig, at the end of a dry scan, and on
#   any mid-swing "Your backpack is full" message) so you are never caught
#   overloaded if a monster attacks once you lose Young status.
# - Smart weight stop: Stops cleanly at (Player.MaxWeight + 168) (safely
#   below ServUO's ~MaxWeight + 175 hard item-loss cap) if weight remains too
#   high even after AutoSmelt.py runs.
# - Protects Jacob's Pickaxe: Never uses equipped hand items and skips any
#   tool with "jacob" in its name/properties.
# - Auto-crafts shovels: Uses Tinker's Tools / tool kit (0x1EB8/0x1EBC) + Iron
#   Ingots (0x1BF2, Hue 0x0) via dynamic Tinkering Menu detection (Action 202).
#   Reuses an already-open Tinkering gump without double-clicking the tool in a
#   flashing loop, detects worn-out tools cleanly, and retries up to 6 attempts.
#
# TECHNICAL NOTES & SHARD QUIRKS SOLVED (DO NOT RE-INTRODUCE):
# 1. Dependency on AutoSmelt.py: AutoSmelt.py must exist in the same Razor
#    Enhanced Scripts folder. Always guard routine calls with has_smeltable_ore()
#    so AutoMine.py does not repeatedly launch AutoSmelt.py when only ingots or
#    a single 1-piece 0x19B7 small ore remain.
# 2. Dynamic Tinkering Gump Serial & Shovel Button = 202:
#    ServUO assigns dynamic gump serials to the Tinkering Menu (e.g., 0x313345f4,
#    0x2fbe382e). NEVER hardcode a single gump ID, NEVER send unverified category
#    button IDs (which can disconnect the client), and check Gumps.AllGumpIDs()
#    for an already-open "TINKERING MENU" before calling Items.UseItem(tinker_tool)
#    so the gump does not flash open/closed repeatedly.
# 3. TargetExecute Overloads for Land vs. Static Cave Floors:
#    - Outdoor mountain terrain uses 3 args: Target.TargetExecute(tx, ty, tz)
#    - Static cave floors MUST use 4 args: Target.TargetExecute(tx, ty, tz, static_id)
#      because ServUO validates the static graphic ID on static harvest targets.
# 4. Cave Roof Filtering & Void Terrain Override:
#    - Caves often have high roof statics at the same (X, Y). Filter statics to
#      within +/- 15 Z of Player.Position.Z so the script targets the floor
#      under your feet instead of the cave ceiling.
#    - Inside caves, the underlying land tile is black void (0x0001 / 0x0244),
#      which ServUO flags as Impassable. Always check has_walkable_cave_floor_at()
#      BEFORE checking Statics.GetLandFlag(..., "Impassable") so cave floors are
#      recognized as walkable.
# 5. Weight & Item-Loss Caps:
#    - UOAlive logs: "System: You are overloaded. Carrying stones / Max stones : X / Y"
#    - ServUO hard item-loss cap is ~MaxWeight + 175 (e.g., ~600 at 425 MaxWeight).
#    - Immediate smelting triggers whenever Player.Weight > Player.MaxWeight;
#      hard stop triggers at MaxWeight + 168 (~7-stone safety cushion).
#    - Ore ItemIDs: 0x19B7 (1-ore graphic, needs Amount >= 2 to smelt),
#      0x19B8 (2-ore), 0x19B9 (4-ore), 0x19BA (3-ore).
#    - Fire Beetle (0x00A9) is a mobile forge ONLY on UOAlive (has no saddlebag
#      container; beetle.Backpack is None).
#    - Razor Enhanced API quirk: Mobile.DistanceTo() expects a Mobile object, NOT
#      Player. Use Player.DistanceTo(beetle).
#    - Razor Enhanced API quirk: Mobiles.Filter.Notorieties requires List[Byte],
#      NOT List[Int32]. Always pass List[Byte]([Byte(3), ...]).
# 6. Dual-Terrain Left-Hand Wall-Following Navigation & 8x8 Vein Grid:
#    - Supports both cave floor statics (CAVE_FLOOR_IDS) and outdoor mountain/rock
#      land tiles (ROCK_LAND_IDS).
#    - UO ore veins spawn on an 8x8 grid; marking a 3-tile radius around empty
#      spots on a time-based cooldown (DEPLETED_COOLDOWN_SEC) prevents wasting
#      time walking 1 tile into the same depleted vein while allowing route loops.
# 7. Fire Beetle Auto-Follow & Pet Recall:
#    - Before routine smelting, checks if Fire Beetle is > 2 tiles away and
#      says "All Follow Me" so AutoSmelt.py never falls back to a manual prompt.
#    - During an ambush, says "all stop" then "all follow me" so a pet that got
#      attacked first returns immediately instead of chasing mobs away.
# 8. Fast Emergency Smelt, Mount, War Mode & autoAttack.py Handshake:
#    - During an ambush, fast_smelt_emergency() bulk-smelts Iron Ore (and any
#      heavy colored stacks if still above MaxWeight) directly onto the Fire
#      Beetle in ~1 second so mounting is never blocked by carry weight.
#    - ServUO prevents mounting while War Mode is ON. The script drops War Mode,
#      mounts the Fire Beetle, re-enables War Mode, starts autoAttack.py, waits
#      until all ambush mobs/gumps clear, dismounts, and re-verifies War Mode +
#      autoAttack.py before resuming mining.
# 9. Passive Wildlife & WarMode Filtering:
#    - Added panther/cougar body IDs (0x00D6, 0x0040, 0x003F) to PASSIVE_ANIMAL_BODIES
#      and required Notoriety 3 (gray) mobiles to either have m.WarMode == True
#      or be within 3 tiles so unprovoked wildlife on nearby ridges never
#      triggers false ambush recoveries.
# 10. UOAlive Encounter Gump Detection (0x2e29c88e):
#     - UOAlive's ambush encounter status window ("Encounter! X monsters remain!")
#       uses Gump ID 0x2e29c88e and briefly closes/re-opens each time a monster
#       dies. Checking ENCOUNTER_GUMP_ID alongside text keywords and requiring
#       a 5-second clear delay ensures AutoMine.py never dismounts early.
# 11. 1-Tile Player.Walk() Movement & Straight-Wall Anti-Bounce:
#     - Razor Enhanced's Player.PathFindTo() can stall on 1-tile steps inside
#       caves; use Player.Walk(dir_name) first with Player.PathFindTo() fallback.
#     - Require strict 1-tile left-wall contact (never 2 tiles) and prioritize
#       continuing Straight (turn_offset 0) when already hugging a straight wall
#       so the character never bounces up-and-down along walls.
# 12. Stuck-Pocket Loop Detector & Escape Handler:
#     - Tracks STEP_HISTORY (last 12 step coordinates). If >= 8 steps occur
#       across <= 3 unique tiles, escape_stuck_pocket() picks a walkable tile
#       4-6 tiles away (outside STEP_HISTORY, within 1-2 tiles of a wall, and
#       biased away from the pocket's walls), pathfinds out using cave-safe Z,
#       aligns FACING_IDX, and clears loop history.
#
# MODULE LAYOUT (all files live in the same Razor Enhanced Scripts folder):
#   AutoMine.py             - this file: startup checks + the main mining loop
#   AutoMine_config.py      - constants / tunables
#   AutoMine_state.py       - shared navigation state (facing, step history)
#   AutoMine_api.py         - Razor Enhanced API imports (single place to fix)
#   AutoMine_beetle.py      - Fire Beetle, mount/dismount, War Mode, autoAttack.py
#   AutoMine_weight.py      - weight limits + smelting (AutoSmelt.py)
#   AutoMine_combat.py      - ambush detection and response
#   AutoMine_tools.py       - pickaxe lookup + shovel crafting
#   AutoMine_terrain.py     - wall / walkable / cave tile classification
#   AutoMine_navigation.py  - left-hand-wall stepping + stuck-pocket escape
#   AutoMine_mining.py      - vein finding + dig routine
#   AutoSmelt.py / autoAttack.py are separate scripts started with Misc.ScriptRun().
# ==============================================================================

import sys

# Only needed if "import AutoMine_..." fails with "No module named". Paste the full
# path of your Razor Enhanced Scripts folder between the quotes, e.g.
# r"C:\Users\You\Documents\Razor Enhanced\Scripts"
SCRIPT_DIR = r""
if SCRIPT_DIR and SCRIPT_DIR not in sys.path:
    sys.path.append(SCRIPT_DIR)

from AutoMine_api import Misc, Player
from AutoMine_state import state
from AutoMine_beetle import ensure_combat_ready, ensure_dismounted
from AutoMine_combat import detect_ambush, handle_ambush
from AutoMine_mining import (
    find_left_wall_veins_here,
    mark_vein_depleted,
    try_mine_target,
)
from AutoMine_navigation import clear_loop_history, step_left_hand_maze
from AutoMine_tools import ensure_tool
from AutoMine_weight import handle_weight_limit

state.reset()

if Player.Mount is not None:
    ensure_dismounted()

ensure_combat_ready()

if not handle_weight_limit():
    Player.HeadMessage(38, "Backpack is near max capacity! Unload items before mining.")
    Misc.ScriptStop("AutoMine.py")

if ensure_tool() is None:
    Player.HeadMessage(38, "Could not find or craft a shovel! Stopping.")
    Misc.ScriptStop("AutoMine.py")

Player.HeadMessage(68, "Auto-Mining (1-Tile Left-Wall Maze + Loop Escape Active) Started!")
depleted_map = {}
last_hits_ref = [Player.Hits]
stuck_steps = 0

while not Player.IsGhost:
    ambush_reason = detect_ambush(last_hits_ref[0])
    if ambush_reason is not None:
        handle_ambush(ambush_reason)
        last_hits_ref[0] = Player.Hits
        continue

    last_hits_ref[0] = Player.Hits

    if not handle_weight_limit():
        Player.HeadMessage(38, "Backpack full even after smelting! Unload items before continuing.")
        break

    if ensure_tool() is None:
        Player.HeadMessage(38, "Out of tools and ingots! Stopping.")
        break

    local_veins = find_left_wall_veins_here(depleted_map)
    if local_veins:
        target_vein = local_veins[0]
        while not Player.IsGhost:
            status = try_mine_target(target_vein, last_hits_ref)
            last_hits_ref[0] = Player.Hits

            if status == "AMBUSH":
                break
            elif status == "FULL":
                Player.HeadMessage(38, "Backpack full! Stopping so no ore is lost.")
                Misc.ScriptStop("AutoMine.py")
            elif status == "NO_TOOL":
                Player.HeadMessage(38, "Out of tools and ingots! Stopping.")
                Misc.ScriptStop("AutoMine.py")
            elif status == "OK":
                continue
            else:
                mark_vein_depleted(depleted_map, target_vein.x, target_vein.y, radius=3)
                break
        continue

    step_status = step_left_hand_maze(last_hits_ref)
    if step_status == "AMBUSH":
        continue
    elif step_status in ("MOVED", "ESCAPED"):
        stuck_steps = 0
    else:
        stuck_steps += 1
        if stuck_steps >= 6:
            clear_loop_history()
            state.facing_idx = (state.facing_idx + 1) % 8
            stuck_steps = 0
            Misc.Pause(300)
