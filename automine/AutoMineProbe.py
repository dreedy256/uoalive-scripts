# ==============================================================================
# AutoMineProbe.py  --  DIAGNOSTIC TOOL for AutoMine (Class Architecture)
#
# Purpose: Stand where AutoMine misbehaves or skips a rock spot and run this
#          ONCE. It does not move, mine, or attack. It outputs how WallNavigator
#          and VeinScanner classify the tiles around you directly to the Razor
#          Enhanced Script Editor bottom console window (via standard print()).
# ==============================================================================

import importlib
import AutoMineVeins
import AutoMineNavigation

importlib.reload(AutoMineVeins)
importlib.reload(AutoMineNavigation)

from AutoMineVeins import VeinScanner, CAVE_FLOOR_IDS, ROCK_LAND_IDS
from AutoMineNavigation import WallNavigator, CAVE_ARCHWAY_LAND_IDS

RADIUS = 7


def safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


veins = VeinScanner(Player, Statics)
nav = WallNavigator(Player, Statics, Misc, Target, veins)

px = Player.Position.X
py = Player.Position.Y
pz = Player.Position.Z
facet = Player.Map

print("=== AutoMine probe ===")
print("position (%d, %d) z=%d facet=%s" % (px, py, pz, facet))

script_rows = []
land_rows = []
static_rows = []
land_info = {}      # land id -> [count, impassable, sample z]
static_info = {}    # static id -> [count, impassable, height]

for y in range(py - RADIUS, py + RADIUS + 1):
    srow = ""
    lrow = ""
    trow = ""
    for x in range(px - RADIUS, px + RADIUS + 1):
        # --- what AutoMine thinks ---
        if x == px and y == py:
            srow += "@"
        elif safe(lambda: nav.is_safe_cave_archway(x, y), False):
            srow += "A"
        elif safe(lambda: veins.get_mineable_target_at(x, y) is not None, False):
            srow += "R"
        elif safe(lambda: nav.is_wall_tile(x, y), False):
            srow += "#"
        elif safe(lambda: nav.is_walkable_maze_tile(x, y), False):
            srow += "."
        else:
            srow += "x"

        # --- raw land tile ---
        land_id = safe(lambda: Statics.GetLandID(x, y, facet), -1)
        if land_id in CAVE_ARCHWAY_LAND_IDS:
            lrow += "V"
        elif land_id in ROCK_LAND_IDS:
            lrow += "R"
        else:
            lrow += "L"
        if land_id not in land_info:
            imp = safe(lambda: Statics.GetLandFlag(land_id, "Impassable"), "?")
            lz = safe(lambda: Statics.GetLandZ(x, y, facet), "?")
            land_info[land_id] = [0, imp, lz]
        land_info[land_id][0] += 1

        # --- raw statics ---
        statics = safe(lambda: Statics.GetStaticsTileInfo(x, y, facet), None)
        mark = "."
        if statics:
            for s in statics:
                sid = s.StaticID
                if sid not in static_info:
                    simp = safe(lambda: Statics.GetTileFlag(sid, "Impassable"), "?")
                    sh = safe(lambda: Statics.GetTileHeight(sid), "?")
                    static_info[sid] = [0, simp, sh]
                static_info[sid][0] += 1
                if sid in CAVE_FLOOR_IDS:
                    mark = "f"
                elif static_info[sid][1] is True and mark == ".":
                    mark = "S"
                elif mark == ".":
                    mark = "s"
        trow += mark

    script_rows.append(srow)
    land_rows.append(lrow)
    static_rows.append(trow)

print("")
print("--- 1) What AutoMine thinks (north is up) ---")
print("@ you  R mineable target  A cave archway  # wall  . walkable  x neither")
for r in script_rows:
    print(r)

print("")
print("--- 2) Raw LAND tiles ---")
print("V archway/void id  R in ROCK_LAND_IDS  L other land")
for r in land_rows:
    print(r)

print("")
print("--- 3) Raw STATICS ---")
print("f cave-floor static  S impassable static  s other static  . none")
for r in static_rows:
    print(r)

print("")
print("--- 4) Land tile IDs in this area (id, count, Impassable flag, z, sets) ---")
for lid in sorted(land_info, key=lambda k: -land_info[k][0]):
    cnt, imp, lz = land_info[lid]
    sets = []
    if lid in CAVE_ARCHWAY_LAND_IDS:
        sets.append("ARCHWAY")
    if lid in ROCK_LAND_IDS:
        sets.append("ROCK")
    print("  land 0x%04X  x%-3d impassable=%s  z=%s  %s" % (
        lid if lid >= 0 else 0, cnt, imp, lz, "/".join(sets) or "-"))

print("")
print("--- 5) Static IDs in this area (id, count, Impassable flag, height, sets) ---")
if not static_info:
    print("  (none)")
for sid in sorted(static_info, key=lambda k: -static_info[sid][0]):
    cnt, simp, sh = static_info[sid]
    print("  static 0x%04X  x%-3d impassable=%s  height=%s  %s" % (
        sid, cnt, simp, sh, "CAVE_FLOOR" if sid in CAVE_FLOOR_IDS else "-"))

print("")
print("=== end of probe: copy everything from '=== AutoMine probe ===' to here ===")
