# ==============================================================================
# AutoMine_mining.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: Finding left-wall veins, the 8x8 depleted-vein cooldown map and the dig routine.
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #3, 4, 6 there.
# ==============================================================================

import math
import time
from AutoMine_api import Items, Journal, Misc, Player, Statics, Target
from AutoMine_config import (
    CAVE_FLOOR_IDS,
    DEPLETED_COOLDOWN_SEC,
    DIRS_8,
    ROCK_LAND_IDS,
)
from AutoMine_state import state
from AutoMine_beetle import ensure_dismounted
from AutoMine_combat import detect_ambush, handle_ambush
from AutoMine_tools import ensure_tool
from AutoMine_weight import handle_weight_limit, is_overloaded, run_auto_smelt


class MineTarget:
    def __init__(self, x, y, z, static_id):
        self.x = x
        self.y = y
        self.z = z
        self.static_id = static_id


def get_mineable_target_at(tx, ty):
    facet = Player.Map
    player_z = Player.Position.Z

    statics = Statics.GetStaticsTileInfo(tx, ty, facet)
    if statics:
        best_static = None
        best_diff = 999
        for s in statics:
            if s.StaticID in CAVE_FLOOR_IDS:
                surface_z = s.StaticZ + Statics.GetTileHeight(s.StaticID)
                z_diff = abs(surface_z - player_z)
                if z_diff <= 15 and z_diff < best_diff:
                    best_diff = z_diff
                    best_static = MineTarget(tx, ty, surface_z, s.StaticID)
        if best_static is not None:
            return best_static

    land_id = Statics.GetLandID(tx, ty, facet)
    if land_id in ROCK_LAND_IDS:
        land_z = Statics.GetLandZ(tx, ty, facet)
        if abs(land_z - player_z) <= 20:
            return MineTarget(tx, ty, land_z, 0)

    return None


def prune_expired_depleted(depleted_map):
    now = time.time()
    expired = [coord for coord, ts in depleted_map.items() if (now - ts) >= DEPLETED_COOLDOWN_SEC]
    for coord in expired:
        del depleted_map[coord]


def mark_vein_depleted(depleted_map, tx, ty, radius=3):
    now = time.time()
    for dx in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            depleted_map[(tx + dx, ty + dy)] = now


def find_left_wall_veins_here(depleted_map):
    prune_expired_depleted(depleted_map)

    px = Player.Position.X
    py = Player.Position.Y
    _, fx, fy = DIRS_8[state.facing_idx]
    _, lx, ly = DIRS_8[(state.facing_idx - 2) % 8]

    veins = []
    seen = set()

    for dx in range(-2, 3):
        for dy in range(-2, 3):
            tx = px + dx
            ty = py + dy
            if (tx, ty) in seen or (tx, ty) in depleted_map:
                continue
            seen.add((tx, ty))

            left_dot = dx * lx + dy * ly
            fwd_dot = dx * fx + dy * fy

            if left_dot < 0 and not (dx == fx and dy == fy):
                continue

            target = get_mineable_target_at(tx, ty)
            if target is not None:
                dist = math.hypot(dx, dy)
                priority = dist - (1.5 * left_dot) - (0.5 * fwd_dot)
                veins.append((priority, target))

    veins.sort(key=lambda item: item[0])
    return [v[1] for v in veins]


def try_mine_target(target, last_hits_ref):
    ambush_reason = detect_ambush(last_hits_ref[0])
    if ambush_reason is not None:
        handle_ambush(ambush_reason)
        last_hits_ref[0] = Player.Hits
        return "AMBUSH"

    if Player.Mount is not None:
        ensure_dismounted()

    if not handle_weight_limit():
        return "FULL"

    tool = ensure_tool()
    if tool is None:
        return "NO_TOOL"

    if Target.HasTarget():
        Target.Cancel()
        Misc.Pause(150)

    Journal.Clear()
    Items.UseItem(tool)

    if Target.WaitForTarget(2000, False):
        if not Journal.Search("Where do you wish to dig"):
            Target.Cancel()
            if ensure_tool() is None:
                return "NO_TOOL"
            return "EMPTY"

        if target.static_id != 0:
            Target.TargetExecute(target.x, target.y, target.z, target.static_id)
        else:
            Target.TargetExecute(target.x, target.y, target.z)
    else:
        return "TIMEOUT"

    Misc.Pause(500)

    ambush_reason = detect_ambush(last_hits_ref[0])
    if ambush_reason is not None:
        handle_ambush(ambush_reason)
        last_hits_ref[0] = Player.Hits
        return "AMBUSH"

    if (Journal.Search("You can't mine there") or
        Journal.Search("Target cannot be seen") or
        Journal.Search("That is too far away") or
        Journal.Search("There is no metal here to mine")):
        return "EMPTY"

    Misc.Pause(1700)

    ambush_reason = detect_ambush(last_hits_ref[0])
    if ambush_reason is not None:
        handle_ambush(ambush_reason)
        last_hits_ref[0] = Player.Hits
        return "AMBUSH"

    if (Journal.Search("Your backpack is full") or
        Journal.Search("ore you mined is lost")):
        if handle_weight_limit(force_smelt=True):
            return "OK"
        return "FULL"

    if (Journal.Search("You dig some") or
        Journal.Search("You loosen some rocks") or
        Journal.Search("put it in your backpack")):
        if is_overloaded():
            run_auto_smelt()
        return "OK"

    return "EMPTY"
