# ==============================================================================
# AutoMine_terrain.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: Map/tile classification: walls, walkable tiles, cave floors, cave archways, dungeon blocking.
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #3, 4, 6 there.
# ==============================================================================

from AutoMine_api import Player, Statics
from AutoMine_config import (
    CAVE_FLOOR_IDS,
    DUNGEON_WARNING_STATIC_IDS,
    ENTER_CAVES_ALLOWED,
    KNOWN_DUNGEON_ENTRANCES,
    ROCK_LAND_IDS,
    VOID_LAND_IDS,
)


def is_near_known_dungeon(x, y):
    for dx, dy in KNOWN_DUNGEON_ENTRANCES:
        if abs(x - dx) <= 10 and abs(y - dy) <= 10:
            return True
    return False


def has_dungeon_warning_statics(x, y):
    facet = Player.Map
    player_z = Player.Position.Z
    for ox in range(-3, 4):
        for oy in range(-3, 4):
            statics = Statics.GetStaticsTileInfo(x + ox, y + oy, facet)
            if statics:
                for s in statics:
                    if s.StaticID in DUNGEON_WARNING_STATIC_IDS and abs(s.StaticZ - player_z) <= 20:
                        return True
    return False


def has_walkable_cave_floor_at(x, y):
    facet = Player.Map
    player_z = Player.Position.Z
    statics = Statics.GetStaticsTileInfo(x, y, facet)
    if not statics:
        return False
    for s in statics:
        if s.StaticID in CAVE_FLOOR_IDS and not Statics.GetTileFlag(s.StaticID, "Impassable"):
            surface_z = s.StaticZ + Statics.GetTileHeight(s.StaticID)
            if abs(surface_z - player_z) <= 15:
                return True
    return False


def is_safe_cave_archway(x, y):
    if not ENTER_CAVES_ALLOWED:
        return False
    if is_near_known_dungeon(x, y) or has_dungeon_warning_statics(x, y):
        return False

    facet = Player.Map
    player_z = Player.Position.Z
    land_id = Statics.GetLandID(x, y, facet)

    if has_walkable_cave_floor_at(x, y):
        return True

    if land_id in VOID_LAND_IDS:
        rock_neighbors = 0
        for ox in range(-2, 3):
            for oy in range(-2, 3):
                if ox == 0 and oy == 0:
                    continue
                nid = Statics.GetLandID(x + ox, y + oy, facet)
                if nid in ROCK_LAND_IDS or has_walkable_cave_floor_at(x + ox, y + oy):
                    if abs(Statics.GetLandZ(x + ox, y + oy, facet) - player_z) <= 25:
                        rock_neighbors += 1
        return rock_neighbors >= 3

    return False


def is_wall_tile(x, y):
    if has_walkable_cave_floor_at(x, y) or is_safe_cave_archway(x, y):
        return False

    facet = Player.Map
    player_z = Player.Position.Z

    land_id = Statics.GetLandID(x, y, facet)
    if land_id in ROCK_LAND_IDS or Statics.GetLandFlag(land_id, "Impassable"):
        if abs(Statics.GetLandZ(x, y, facet) - player_z) <= 25:
            return True

    statics = Statics.GetStaticsTileInfo(x, y, facet)
    if statics:
        for s in statics:
            if s.StaticID != 0 and Statics.GetTileFlag(s.StaticID, "Impassable"):
                if abs(s.StaticZ - player_z) <= 15:
                    return True

    return False


def is_walkable_tile(x, y):
    if is_near_known_dungeon(x, y) or has_dungeon_warning_statics(x, y):
        return False

    facet = Player.Map
    player_z = Player.Position.Z

    statics = Statics.GetStaticsTileInfo(x, y, facet)
    if statics:
        for s in statics:
            if s.StaticID != 0 and Statics.GetTileFlag(s.StaticID, "Impassable"):
                if abs(s.StaticZ - player_z) <= 15:
                    return False

    if has_walkable_cave_floor_at(x, y) or is_safe_cave_archway(x, y):
        return True

    land_id = Statics.GetLandID(x, y, facet)
    if Statics.GetLandFlag(land_id, "Impassable"):
        return False

    if abs(Statics.GetLandZ(x, y, facet) - player_z) > 18:
        return False

    return True


def resolve_walk_z(x, y):
    facet = Player.Map
    player_z = Player.Position.Z
    statics = Statics.GetStaticsTileInfo(x, y, facet)
    if statics:
        best_z = None
        best_diff = 999
        for s in statics:
            if s.StaticID in CAVE_FLOOR_IDS and not Statics.GetTileFlag(s.StaticID, "Impassable"):
                surface_z = s.StaticZ + Statics.GetTileHeight(s.StaticID)
                diff = abs(surface_z - player_z)
                if diff <= 15 and diff < best_diff:
                    best_diff = diff
                    best_z = surface_z
        if best_z is not None:
            return best_z
    return Statics.GetLandZ(x, y, facet)
