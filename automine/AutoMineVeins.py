# ==============================================================================
# SCRIPT: AutoMineVeins.py
# SHARD: UOAlive (ServUO / ClassicUO + Razor Enhanced IronPython)
#
# PURPOSE:
# - Encapsulates ore vein detection for both outdoor mountain/rock land tiles
#   and static cave floors (with +/- Z roof filtering and stalagmite static
#   exclusions), left-wall/shoulder-contact targeting, and exact-tile
#   depleted vein cooldowns.
# - All tuning thresholds are defined as named constants.
# ==============================================================================

import math
import time

DIRS_8 = [
    (0, -1),   # 0: North
    (1, -1),   # 1: Northeast
    (1, 0),    # 2: East
    (1, 1),    # 3: Southeast
    (0, 1),    # 4: South
    (-1, 1),   # 5: Southwest
    (-1, 0),   # 6: West
    (-1, -1),  # 7: Northwest
]

DEFAULT_DEPLETED_COOLDOWN_SEC = 600
DEFAULT_DEPLETED_RADIUS = 0
CAVE_FLOOR_MAX_Z_DIFF = 15
ROCK_LAND_MAX_Z_DIFF = 20
VEIN_SCAN_RADIUS = 2

# Standard ServUO / ClassicUO Cave Floor Static IDs
CAVE_FLOOR_IDS = set(range(0x053B, 0x0554)) | {
    0x056A, 0x056B, 0x056C, 0x056D, 0x056E, 0x056F, 0x0570
}

# Impassable interior cave stalagmite / boulder statics (confirmed via probe)
STALAGMITE_STATIC_IDS = set(range(0x08E0, 0x08EB))

# Standard ServUO / ClassicUO Mountain & Rock Land IDs
ROCK_LAND_IDS = (
    set(range(0x00DC, 0x00E8)) |
    set(range(0x00EC, 0x00F8)) |
    set(range(0x00FC, 0x0108)) |
    set(range(0x010C, 0x0118)) |
    set(range(0x011E, 0x012A)) |
    set(range(0x0141, 0x0145)) |
    set(range(0x021F, 0x0244)) |
    set(range(0x024A, 0x0257)) |
    set(range(0x0259, 0x026D))
)


class MineTarget:
    def __init__(self, x, y, z, static_id):
        self.x = x
        self.y = y
        self.z = z
        self.static_id = static_id  # 0 = outdoor mountain land tile, >0 = cave floor static


class VeinScanner:
    def __init__(self, player, statics,
                 cooldown_sec=DEFAULT_DEPLETED_COOLDOWN_SEC,
                 depleted_radius=DEFAULT_DEPLETED_RADIUS,
                 scan_radius=VEIN_SCAN_RADIUS,
                 *args, **kwargs):
        self.player = player
        self.statics = statics
        self.cooldown_sec = cooldown_sec
        self.depleted_radius = depleted_radius
        self.scan_radius = scan_radius
        self.depleted_map = {}

    def get_mineable_target_at(self, tx, ty):
        facet = self.player.Map
        player_z = self.player.Position.Z

        statics = self.statics.GetStaticsTileInfo(tx, ty, facet)
        if statics:
            best_static = None
            best_diff = 999
            for s in statics:
                if s.StaticID in STALAGMITE_STATIC_IDS:
                    return None
                if s.StaticID in CAVE_FLOOR_IDS:
                    surface_z = s.StaticZ + self.statics.GetTileHeight(s.StaticID)
                    z_diff = abs(surface_z - player_z)
                    if z_diff <= CAVE_FLOOR_MAX_Z_DIFF and z_diff < best_diff:
                        best_diff = z_diff
                        best_static = MineTarget(tx, ty, surface_z, s.StaticID)
            if best_static is not None:
                return best_static

        land_id = self.statics.GetLandID(tx, ty, facet)
        if land_id in ROCK_LAND_IDS:
            land_z = self.statics.GetLandZ(tx, ty, facet)
            if abs(land_z - player_z) <= ROCK_LAND_MAX_Z_DIFF:
                return MineTarget(tx, ty, land_z, 0)

        return None

    def is_vein_on_cooldown(self, tx, ty, now=None):
        if now is None:
            now = time.time()
        exp = self.depleted_map.get((tx, ty))
        if exp is None:
            return False
        if now >= exp:
            del self.depleted_map[(tx, ty)]
            return False
        return True

    def mark_vein_depleted(self, tx, ty, radius=None):
        if radius is None:
            radius = self.depleted_radius
        exp = time.time() + self.cooldown_sec
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                self.depleted_map[(tx + dx, ty + dy)] = exp

    def find_left_wall_veins_here(self, facing_idx, dirs_8=None):
        """
        Scans all tiles within scan_radius that lie in the player's left
        half-plane, directly ahead, underfoot (cave floors), or 1 tile directly
        touching the player's shoulder—never reaching 2 tiles right across a
        road or narrow canyon.
        """
        if dirs_8 is None:
            dirs_8 = DIRS_8

        px = self.player.Position.X
        py = self.player.Position.Y
        now = time.time()

        fx, fy = dirs_8[facing_idx % 8]
        lx, ly = dirs_8[(facing_idx - 2) % 8]

        targets = []
        for ox in range(-self.scan_radius, self.scan_radius + 1):
            for oy in range(-self.scan_radius, self.scan_radius + 1):
                cheb = max(abs(ox), abs(oy))
                dot_left = ox * lx + oy * ly
                dot_fwd = ox * fx + oy * fy

                allowed = (
                    cheb <= 1 or
                    dot_left > 0 or
                    (dot_left == 0 and dot_fwd > 0)
                )
                if not allowed:
                    continue

                tx = px + ox
                ty = py + oy
                if self.is_vein_on_cooldown(tx, ty, now):
                    continue

                t = self.get_mineable_target_at(tx, ty)
                if t is not None:
                    targets.append(t)

        targets.sort(key=lambda t: math.hypot(t.x - px, t.y - py))
        return targets
