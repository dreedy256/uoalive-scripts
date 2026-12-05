# ==============================================================================
# MODULE: AutoMineNavigation.py
# PURPOSE: True 1-tile left-hand wall-following maze navigation, safe walk-in
#          cave entry vs. dungeon exclusion, and single-tile stepping.
# ==============================================================================

from AutoMineVeins import CAVE_FLOOR_IDS, ROCK_LAND_IDS

# 8-Way Compass Directions (Clockwise starting North)
# 0:N, 1:NE, 2:E, 3:SE, 4:S, 5:SW, 6:W, 7:NW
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

# Black void / cave archway land IDs used on mountain cave entrances
CAVE_ARCHWAY_LAND_IDS = {0x0001, 0x0002, 0x0244}

# Known Britannia / Felucca / Trammel Dungeon Entrances (X, Y) to avoid entering
KNOWN_DUNGEON_ENTRANCES = [
    (2499, 922),   # Covetous
    (1301, 1080),  # Despise
    (514, 1561),   # Shame
    (1176, 2637),  # Destard
    (4111, 434),   # Deceit
    (4721, 3824),  # Hythloth
    (2043, 238),   # Wrong
    (2923, 3409),  # Fire Dungeon (Mainland)
    (5760, 2908),  # Fire Dungeon (Lost Lands)
    (1999, 81),    # Ice Dungeon
    (4596, 3630),  # Daemon Temple
    (5450, 3142),  # Terathan Keep
    (536, 992),    # Wind Entrance
    (1434, 1697),  # Solen Hive (Britain)
    (2606, 763),   # Solen Hive (Vesper/Minoc)
    (1689, 2786),  # Solen Hive (Trinsic)
    (730, 1451),   # Solen Hive (Yew)
]

# Dungeon warning statics (skulls, bones, spiderwebs, braziers) near dungeon mouths
DUNGEON_WARNING_STATIC_IDS = (
    set(range(0x0EE3, 0x0EF0)) |  # Spiderwebs
    set(range(0x1B09, 0x1B1D)) |  # Bone piles & skulls
    set(range(0x0E31, 0x0E34)) |  # Braziers
    {0x122A, 0x122B, 0x122C, 0x122D, 0x122E, 0x122F}  # Blood tiles
)

DUNGEON_EXCLUSION_RADIUS = 10
DUNGEON_WARNING_RADIUS = 3
DUNGEON_WARNING_MAX_Z_DIFF = 20
MIN_ARCHWAY_ROCK_NEIGHBORS = 2
CAVE_FLOOR_MAX_Z_DIFF = 15
IMPASSABLE_STATIC_MAX_Z_DIFF = 12
MAX_STEP_Z_DIFF = 16
STEP_POLL_ATTEMPTS = 12
STEP_POLL_PAUSE_MS = 120
DEFAULT_FACING_IDX = 7


class WallNavigator(object):
    def __init__(self, player, statics, misc, vein_scanner=None, *args, **kwargs):
        self.player = player
        self.statics = statics
        self.misc = misc
        self.vein_scanner = vein_scanner
        self.facing_idx = DEFAULT_FACING_IDX

        self.dungeon_exclusion_radius = DUNGEON_EXCLUSION_RADIUS
        self.dungeon_warning_radius = DUNGEON_WARNING_RADIUS
        self.dungeon_warning_max_z_diff = DUNGEON_WARNING_MAX_Z_DIFF
        self.min_archway_rock_neighbors = MIN_ARCHWAY_ROCK_NEIGHBORS
        self.cave_floor_max_z_diff = CAVE_FLOOR_MAX_Z_DIFF
        self.impassable_static_max_z_diff = IMPASSABLE_STATIC_MAX_Z_DIFF
        self.max_step_z_diff = MAX_STEP_Z_DIFF
        self.step_poll_attempts = STEP_POLL_ATTEMPTS
        self.step_poll_pause_ms = STEP_POLL_PAUSE_MS

    def is_near_known_dungeon(self, x, y):
        r = self.dungeon_exclusion_radius
        for dx, dy in KNOWN_DUNGEON_ENTRANCES:
            if abs(x - dx) <= r and abs(y - dy) <= r:
                return True
        return False

    def has_dungeon_warning_statics(self, x, y, radius=None):
        if radius is None:
            radius = self.dungeon_warning_radius
        facet = self.player.Map
        pz = self.player.Position.Z
        for ox in range(-radius, radius + 1):
            for oy in range(-radius, radius + 1):
                statics = self.statics.GetStaticsTileInfo(x + ox, y + oy, facet)
                if statics:
                    for s in statics:
                        if (
                            s.StaticID in DUNGEON_WARNING_STATIC_IDS
                            and abs(s.StaticZ - pz) <= self.dungeon_warning_max_z_diff
                        ):
                            return True
        return False

    def is_safe_cave_archway(self, x, y):
        if self.is_near_known_dungeon(x, y) or self.has_dungeon_warning_statics(x, y):
            return False

        facet = self.player.Map
        land_id = self.statics.GetLandID(x, y, facet)
        if land_id not in CAVE_ARCHWAY_LAND_IDS:
            return False

        rock_neighbors = 0
        for ox, oy in DIRS_8:
            nid = self.statics.GetLandID(x + ox, y + oy, facet)
            if nid in ROCK_LAND_IDS:
                rock_neighbors += 1

        return rock_neighbors >= self.min_archway_rock_neighbors

    def is_walkable_maze_tile(self, x, y):
        if self.is_near_known_dungeon(x, y):
            return False

        if self.is_safe_cave_archway(x, y):
            return True

        facet = self.player.Map
        pz = self.player.Position.Z
        land_id = self.statics.GetLandID(x, y, facet)

        statics = self.statics.GetStaticsTileInfo(x, y, facet)
        has_cave_floor = False
        if statics:
            for s in statics:
                if s.StaticID in CAVE_FLOOR_IDS:
                    surface_z = s.StaticZ + self.statics.GetTileHeight(s.StaticID)
                    if abs(surface_z - pz) <= self.cave_floor_max_z_diff:
                        has_cave_floor = True
                elif s.StaticID != 0 and self.statics.GetTileFlag(s.StaticID, "Impassable"):
                    if abs(s.StaticZ - pz) <= self.impassable_static_max_z_diff:
                        return False

        if has_cave_floor:
            return True

        if self.statics.GetLandFlag(land_id, "Impassable"):
            return False

        land_z = self.statics.GetLandZ(x, y, facet)
        if abs(land_z - pz) > self.max_step_z_diff:
            return False

        return True

    def is_wall_tile(self, x, y):
        if self.is_safe_cave_archway(x, y):
            return False
        return not self.is_walkable_maze_tile(x, y)

    def has_left_wall_contact(self, x, y, facing_idx):
        left_90 = DIRS_8[(facing_idx - 2) % 8]
        front_left = DIRS_8[(facing_idx - 1) % 8]
        back_left = DIRS_8[(facing_idx - 3) % 8]

        for dx, dy in (left_90, front_left, back_left):
            if self.is_wall_tile(x + dx, y + dy):
                return True

        if self.is_wall_tile(x + left_90[0] * 2, y + left_90[1] * 2):
            return True

        return False

    def initialize_facing_from_nearby_wall(self):
        px = self.player.Position.X
        py = self.player.Position.Y

        for dist in (1, 2, 3):
            for idx, (dx, dy) in enumerate(DIRS_8):
                if self.is_wall_tile(px + dx * dist, py + dy * dist):
                    self.facing_idx = (idx + 2) % 8
                    return

    def rotate_clockwise_on_block(self):
        self.facing_idx = (self.facing_idx + 1) % 8

    def choose_next_left_wall_step(self):
        px = self.player.Position.X
        py = self.player.Position.Y

        turn_order = (-2, -1, 0, 1, 2, -3, 3, 4)

        for delta in turn_order:
            cand_dir = (self.facing_idx + delta) % 8
            dx, dy = DIRS_8[cand_dir]
            nx, ny = px + dx, py + dy
            if self.is_walkable_maze_tile(nx, ny) and self.has_left_wall_contact(nx, ny, cand_dir):
                self.facing_idx = cand_dir
                return (nx, ny)

        for delta in turn_order:
            cand_dir = (self.facing_idx + delta) % 8
            dx, dy = DIRS_8[cand_dir]
            nx, ny = px + dx, py + dy
            if self.is_walkable_maze_tile(nx, ny):
                self.facing_idx = cand_dir
                return (nx, ny)

        return None

    def step_to_tile(self, dest_x, dest_y, ambush_check_fn=None, check_ambush_fn=None, *args, **kwargs):
        if self.player.Position.X == dest_x and self.player.Position.Y == dest_y:
            return "ARRIVED"

        checker = ambush_check_fn or check_ambush_fn
        dest_z = self.statics.GetLandZ(dest_x, dest_y, self.player.Map)
        self.player.PathFindTo(dest_x, dest_y, dest_z)

        for _ in range(self.step_poll_attempts):
            if self.player.IsGhost:
                return "BLOCKED"
            if checker is not None and checker():
                return "AMBUSH"
            if self.player.Position.X == dest_x and self.player.Position.Y == dest_y:
                return "ARRIVED"
            self.misc.Pause(self.step_poll_pause_ms)

        if abs(self.player.Position.X - dest_x) <= 1 and abs(self.player.Position.Y - dest_y) <= 1:
            return "ARRIVED"

        return "BLOCKED"
