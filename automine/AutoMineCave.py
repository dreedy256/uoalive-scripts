# ==============================================================================
# MODULE: AutoMineCave.py
# VERSION: 2.3.14
# SHARD: UOAlive (ServUO / ClassicUO + Razor Enhanced IronPython)
#
# PURPOSE:
# - Completely isolated cave entrance, interior frontier exploration, and
#   guaranteed exit module so AutoMineNavigation.py (exterior mountain wall
#   following) stays 100% untouched.
# - Handles:
#   1. Detecting safe walk-in mining cave entrances (CAVE_FLOOR statics or
#      cave archways) while filtering known dungeon entrances & warning statics.
#   2. Direct 1-tile directional Player.Walk(...) steps across static cave
#      archways (0x3B60-0x3B83) onto CAVE_FLOOR (0x053B-0x0553) so ClassicUO
#      never bounces at threshold tiles.
#   3. Frontier-based left-wall-first interior sweep with visited-tile memory
#      and impassable stalagmite exclusions (0x08E0-0x08EA) so central pillars
#      never trap the character in an infinite loop.
#   4. Automatic mid-cave startup/resume (resume_in_cave) with live BFS exit
#      discovery (_find_outdoor_exit_tile) AND full cave cooldown upon exit so
#      WallNavigator never immediately re-enters a cleared cave.
#   5. Cave-only 2/3-tile repeating-pattern loop detector & escape.
# ==============================================================================

import time
from collections import deque

MODULE_VERSION = "2.3.14"

DEFAULT_MAX_CAVE_STEPS = 160
CAVE_COOLDOWN_SEC = 600
CAVE_ENTRANCE_SCAN_RADIUS = 4
CAVE_ENTRY_DEPTH = 3

LOOP_HISTORY_LEN = 8
LOOP_MAX_UNIQUE_TILES = 3
STEP_POLL_ATTEMPTS = 12
STEP_POLL_PAUSE_MS = 110

CAVE_FLOOR_IDS = set(range(0x053B, 0x0554))
CAVE_ARCHWAY_LAND_IDS = {0x0001, 0x0002, 0x0244}
CAVE_ARCHWAY_STATIC_IDS = set(range(0x3B60, 0x3B84))
STALAGMITE_STATIC_IDS = set(range(0x08E0, 0x08EB))

DUNGEON_WARNING_STATIC_IDS = {
    0x0EE3, 0x0EE4, 0x0EE5, 0x0EE6,  # Cobwebs
    0x1B09, 0x1B0A, 0x1B0B, 0x1B0C,  # Bone piles
    0x1B17, 0x1B18, 0x1B19, 0x1B1A,  # Skulls/bones
    0x0E31, 0x0E32, 0x0E33,          # Braziers
}

KNOWN_DUNGEON_ENTRANCES = [
    (1299, 1080),  # Covetous
    (2499, 921),   # Deceit
    (511, 1565),   # Despise
    (4111, 434),   # Destard
    (1176, 2637),  # Hythloth
    (4721, 3824),  # Shame
    (2043, 238),   # Wrong
    (2923, 3409),  # Fire Dungeon
    (5209, 2324),  # Ice Dungeon
    (5451, 3143),  # Terathan Keep
    (1419, 3745),  # Solen Hive
]
DUNGEON_EXCLUSION_RADIUS = 12
DUNGEON_WARNING_RADIUS = 4

DIRS = [
    ("North", 0, -1),
    ("NorthEast", 1, -1),
    ("East", 1, 0),
    ("SouthEast", 1, 1),
    ("South", 0, 1),
    ("SouthWest", -1, 1),
    ("West", -1, 0),
    ("NorthWest", -1, -1),
]


class CaveNavigator:
    def __init__(self, player, statics, misc=None, max_cave_steps=DEFAULT_MAX_CAVE_STEPS, *args, **kwargs):
        self.player = player
        self.statics = statics
        self.misc = misc
        self.max_cave_steps = int(max_cave_steps)

        self.in_cave = False
        self.entry_anchor = None
        self.portal_tile = None
        self.visited_cave_tiles = set()
        self.cave_cooldowns = {}
        self.step_history = deque(maxlen=LOOP_HISTORY_LEN)
        self.cave_steps_taken = 0
        self.exiting_cave = False
        self.exit_target = None

        print("[AutoMineCave] Initialized version " + str(MODULE_VERSION))

    def _log(self, msg):
        print("[Cave v" + str(MODULE_VERSION) + "] " + str(msg))

    def _cleanup_cooldowns(self):
        now = time.time()
        expired = [k for k, exp in self.cave_cooldowns.items() if now >= exp]
        for k in expired:
            del self.cave_cooldowns[k]

    def _is_portal_on_cooldown(self, x, y):
        self._cleanup_cooldowns()
        for (cx, cy), exp in self.cave_cooldowns.items():
            if max(abs(x - cx), abs(y - cy)) <= 4 and time.time() < exp:
                return True
        return False

    def _mark_cave_cooldown(self, x, y):
        self.cave_cooldowns[(x, y)] = time.time() + CAVE_COOLDOWN_SEC

    def _is_near_dungeon(self, x, y):
        for dx, dy in KNOWN_DUNGEON_ENTRANCES:
            if max(abs(x - dx), abs(y - dy)) <= DUNGEON_EXCLUSION_RADIUS:
                return True
        facet = self.player.Map
        for ox in range(-DUNGEON_WARNING_RADIUS, DUNGEON_WARNING_RADIUS + 1):
            for oy in range(-DUNGEON_WARNING_RADIUS, DUNGEON_WARNING_RADIUS + 1):
                try:
                    st_list = self.statics.GetStaticsTileInfo(x + ox, y + oy, facet)
                except Exception:
                    st_list = []
                for s in st_list:
                    if s.StaticID in DUNGEON_WARNING_STATIC_IDS:
                        return True
        return False

    def has_cave_floor_at(self, x, y):
        facet = self.player.Map
        try:
            st_list = self.statics.GetStaticsTileInfo(x, y, facet)
        except Exception:
            st_list = []
        for s in st_list:
            if s.StaticID in CAVE_FLOOR_IDS:
                return True
        return False

    def is_on_cave_floor(self, x=None, y=None):
        px = self.player.Position.X if x is None else x
        py = self.player.Position.Y if y is None else y
        return self.has_cave_floor_at(px, py)

    def is_walkable_cave_tile(self, x, y):
        facet = self.player.Map
        try:
            st_list = self.statics.GetStaticsTileInfo(x, y, facet)
        except Exception:
            st_list = []

        has_floor = False
        for s in st_list:
            if s.StaticID in STALAGMITE_STATIC_IDS:
                return False
            if s.StaticID in CAVE_FLOOR_IDS:
                has_floor = True
                continue
            if s.StaticID in CAVE_ARCHWAY_STATIC_IDS:
                continue
            try:
                if self.statics.GetTileFlag(s.StaticID, "Impassable"):
                    return False
            except Exception:
                pass

        if has_floor:
            return True

        try:
            land_id = self.statics.GetLandID(x, y, facet)
            if land_id in CAVE_ARCHWAY_LAND_IDS:
                return True
            if self.statics.GetLandFlag(land_id, "Impassable"):
                return False
            return True
        except Exception:
            return False

    def is_outdoor_tile(self, x, y):
        if self.has_cave_floor_at(x, y):
            return False
        facet = self.player.Map
        try:
            st_list = self.statics.GetStaticsTileInfo(x, y, facet)
        except Exception:
            st_list = []
        for s in st_list:
            if s.StaticID in CAVE_ARCHWAY_STATIC_IDS:
                return False
            try:
                if self.statics.GetTileFlag(s.StaticID, "Impassable"):
                    return False
            except Exception:
                pass
        try:
            land_id = self.statics.GetLandID(x, y, facet)
            if land_id in CAVE_ARCHWAY_LAND_IDS:
                return False
            if self.statics.GetLandFlag(land_id, "Impassable"):
                return False
            return True
        except Exception:
            return False

    def find_nearby_cave_entrance(self):
        px = self.player.Position.X
        py = self.player.Position.Y

        if self._is_near_dungeon(px, py):
            return None

        best_portal = None
        best_dist = 999

        for ox in range(-CAVE_ENTRANCE_SCAN_RADIUS, CAVE_ENTRANCE_SCAN_RADIUS + 1):
            for oy in range(-CAVE_ENTRANCE_SCAN_RADIUS, CAVE_ENTRANCE_SCAN_RADIUS + 1):
                tx = px + ox
                ty = py + oy
                if not self.has_cave_floor_at(tx, ty):
                    continue
                if not self.is_walkable_cave_tile(tx, ty):
                    continue
                if self._is_portal_on_cooldown(tx, ty):
                    continue
                if self._is_near_dungeon(tx, ty):
                    continue

                # Ensure at least 1 adjacent walkable cave floor tile exists (real tunnel, not stray tile)
                has_interior_neighbor = False
                for _, dx, dy in DIRS:
                    nx, ny = tx + dx, ty + dy
                    if self.has_cave_floor_at(nx, ny) and self.is_walkable_cave_tile(nx, ny):
                        has_interior_neighbor = True
                        break
                if not has_interior_neighbor:
                    continue

                dist = max(abs(ox), abs(oy))
                if dist < best_dist:
                    best_dist = dist
                    best_portal = (tx, ty)

        if best_portal is None:
            return None

        # Trace 2-3 tiles deeper into the cave floor corridor from best_portal
        cur_x, cur_y = best_portal
        seen = {(px, py), best_portal}
        for _ in range(CAVE_ENTRY_DEPTH):
            next_step = None
            for _, dx, dy in DIRS:
                nx, ny = cur_x + dx, cur_y + dy
                if (nx, ny) in seen:
                    continue
                if self.has_cave_floor_at(nx, ny) and self.is_walkable_cave_tile(nx, ny):
                    next_step = (nx, ny)
                    break
            if next_step is None:
                break
            seen.add(next_step)
            cur_x, cur_y = next_step

        return ((px, py), best_portal) if (cur_x, cur_y) == best_portal else ((px, py), (cur_x, cur_y))

    def _dir_towards(self, sx, sy, tx, ty):
        dx = 0 if tx == sx else (1 if tx > sx else -1)
        dy = 0 if ty == sy else (1 if ty > sy else -1)
        for name, ddx, ddy in DIRS:
            if ddx == dx and ddy == dy:
                return name, ddx, ddy
        return None, 0, 0

    def _walk_one_step(self, dir_name):
        sx = self.player.Position.X
        sy = self.player.Position.Y
        self.player.Walk(dir_name)
        for _ in range(STEP_POLL_ATTEMPTS):
            if self.player.Position.X != sx or self.player.Position.Y != sy:
                return True
            if self.misc:
                self.misc.Pause(STEP_POLL_PAUSE_MS)
            else:
                time.sleep(STEP_POLL_PAUSE_MS / 1000.0)
        return (self.player.Position.X != sx or self.player.Position.Y != sy)

    def _record_step_and_check_loop(self):
        pos = (self.player.Position.X, self.player.Position.Y)
        self.step_history.append(pos)
        if len(self.step_history) >= LOOP_HISTORY_LEN:
            if len(set(self.step_history)) <= LOOP_MAX_UNIQUE_TILES:
                self._log("Detected repeating loop during cave transit at " + str(pos))
                return True
        return False

    def step_to_tile(self, target_tile, check_ambush_fn=None, max_steps=14):
        tx, ty = target_tile
        for _ in range(max_steps):
            if check_ambush_fn and check_ambush_fn():
                continue
            cx = self.player.Position.X
            cy = self.player.Position.Y
            if cx == tx and cy == ty:
                return True

            if self._record_step_and_check_loop():
                return False

            primary_dir, pdx, pdy = self._dir_towards(cx, cy, tx, ty)
            if not primary_dir:
                return False

            # Build candidate directions sorted by closeness to target
            candidates = []
            for d_name, ddx, ddy in DIRS:
                nx, ny = cx + ddx, cy + ddy
                if not self.is_walkable_cave_tile(nx, ny):
                    continue
                score = abs(tx - nx) + abs(ty - ny)
                if d_name == primary_dir:
                    score -= 1
                candidates.append((score, d_name))
            candidates.sort(key=lambda item: item[0])

            moved = False
            for _, d_name in candidates:
                if self._walk_one_step(d_name):
                    moved = True
                    self.cave_steps_taken += 1
                    if self.has_cave_floor_at(self.player.Position.X, self.player.Position.Y):
                        self.visited_cave_tiles.add((self.player.Position.X, self.player.Position.Y))
                    break

            if not moved:
                return False

        return (self.player.Position.X == tx and self.player.Position.Y == ty)

    def begin_cave_entry(self, entry_tile, floor_tile, check_ambush_fn=None):
        self.in_cave = True
        self.exiting_cave = False
        self.exit_target = None
        self.entry_anchor = entry_tile
        self.portal_tile = floor_tile
        self.visited_cave_tiles = set()
        self.step_history.clear()
        self.cave_steps_taken = 0

        self._log(
            "Entering cave from " + str(entry_tile)
            + " toward interior target " + str(floor_tile)
        )

        entered = self.step_to_tile(floor_tile, check_ambush_fn=check_ambush_fn, max_steps=14)
        if not entered and not self.is_on_cave_floor():
            self._log(
                "Entry transit blocked or looping at "
                + str((self.player.Position.X, self.player.Position.Y))
                + "; aborting cave entry"
            )
            self._mark_cave_cooldown(floor_tile[0], floor_tile[1])
            self._mark_cave_cooldown(entry_tile[0], entry_tile[1])
            self._finish_cave("entry_aborted")
            return False

        self.visited_cave_tiles.add((self.player.Position.X, self.player.Position.Y))
        return True

    def resume_in_cave(self):
        px = self.player.Position.X
        py = self.player.Position.Y
        self.in_cave = True
        self.exiting_cave = False
        self.exit_target = None
        self.entry_anchor = None
        self.portal_tile = (px, py)
        self.visited_cave_tiles = {(px, py)}
        self.step_history.clear()
        self.cave_steps_taken = 0
        self._log("Resuming inside cave at " + str((px, py)) + " (max steps: " + str(self.max_cave_steps) + ")")

    def _find_outdoor_exit_tile(self):
        start = (self.player.Position.X, self.player.Position.Y)
        queue = deque([start])
        seen = {start}
        best_outdoor = None

        while queue and len(seen) < 900:
            cx, cy = queue.popleft()
            for _, dx, dy in DIRS:
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in seen:
                    continue
                seen.add((nx, ny))
                if self.is_outdoor_tile(nx, ny):
                    best_outdoor = (nx, ny)
                    break
                if self.has_cave_floor_at(nx, ny) and self.is_walkable_cave_tile(nx, ny):
                    queue.append((nx, ny))
            if best_outdoor is not None:
                break

        if best_outdoor is not None:
            self._log("Located outdoor exit tile via BFS: " + str(best_outdoor))
        return best_outdoor

    def _find_nearest_frontier_step(self):
        start = (self.player.Position.X, self.player.Position.Y)
        queue = deque([(start, None)])
        seen = {start}

        while queue and len(seen) < 900:
            (cx, cy), first_step = queue.popleft()
            for d_name, dx, dy in DIRS:
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in seen:
                    continue
                if not self.has_cave_floor_at(nx, ny) or not self.is_walkable_cave_tile(nx, ny):
                    continue
                seen.add((nx, ny))
                step_dir = d_name if first_step is None else first_step
                if (nx, ny) not in self.visited_cave_tiles:
                    return step_dir
                queue.append(((nx, ny), step_dir))
        return None

    def _finish_cave(self, reason):
        px = self.player.Position.X
        py = self.player.Position.Y
        self._mark_cave_cooldown(px, py)
        if self.entry_anchor is not None:
            self._mark_cave_cooldown(self.entry_anchor[0], self.entry_anchor[1])
        if self.portal_tile is not None:
            self._mark_cave_cooldown(self.portal_tile[0], self.portal_tile[1])
        self._log("Finishing cave (" + str(reason) + ") after " + str(self.cave_steps_taken) + " steps")
        self.in_cave = False
        self.exiting_cave = False
        self.exit_target = None
        self.step_history.clear()

    def step_cave(self, check_ambush_fn=None):
        if not self.in_cave:
            return False

        if check_ambush_fn and check_ambush_fn():
            return True

        px = self.player.Position.X
        py = self.player.Position.Y
        self.visited_cave_tiles.add((px, py))

        # Trigger exit mode if step budget reached or loop detected
        if not self.exiting_cave:
            if self.cave_steps_taken >= self.max_cave_steps:
                self.exiting_cave = True
            elif self._record_step_and_check_loop():
                self.exiting_cave = True
                self.step_history.clear()

        if self.exiting_cave:
            if not self.is_on_cave_floor(px, py):
                self._finish_cave("exited_to_outdoor")
                return False

            if self.exit_target is None:
                self.exit_target = self.entry_anchor if self.entry_anchor is not None else self._find_outdoor_exit_tile()

            if self.exit_target is None:
                self._finish_cave("no_exit_found")
                return False

            reached = self.step_to_tile(self.exit_target, check_ambush_fn=check_ambush_fn, max_steps=8)
            if reached or not self.is_on_cave_floor():
                self._finish_cave("frontier_complete")
                return False
            return True

        # Left-wall-hugging frontier preference:
        # Prefer unvisited cave floor tiles adjacent to a cave wall first, then open middle floor
        unvisited_neighbors = []
        for idx, (d_name, dx, dy) in enumerate(DIRS):
            nx, ny = px + dx, py + dy
            if (nx, ny) in self.visited_cave_tiles:
                continue
            if not self.has_cave_floor_at(nx, ny) or not self.is_walkable_cave_tile(nx, ny):
                continue

            # Check if (nx, ny) hugs a cave wall (has at least one non-cave-floor neighbor)
            wall_neighbors = 0
            for _, wdx, wdy in DIRS:
                if not self.has_cave_floor_at(nx + wdx, ny + wdy):
                    wall_neighbors += 1
            priority = 0 if wall_neighbors > 0 else 1
            unvisited_neighbors.append((priority, idx, d_name))

        unvisited_neighbors.sort(key=lambda item: (item[0], item[1]))

        for _, _, d_name in unvisited_neighbors:
            if self._walk_one_step(d_name):
                self.cave_steps_taken += 1
                self.visited_cave_tiles.add((self.player.Position.X, self.player.Position.Y))
                return True

        # No immediate unvisited neighbor: BFS to nearest unvisited frontier cave floor tile
        bfs_dir = self._find_nearest_frontier_step()
        if bfs_dir is not None:
            if self._walk_one_step(bfs_dir):
                self.cave_steps_taken += 1
                self.visited_cave_tiles.add((self.player.Position.X, self.player.Position.Y))
                return True

        # Entire reachable cave floor swept -> switch to exit mode
        self.exiting_cave = True
        self.step_history.clear()
        if self.exit_target is None:
            self.exit_target = self.entry_anchor if self.entry_anchor is not None else self._find_outdoor_exit_tile()
        return True
