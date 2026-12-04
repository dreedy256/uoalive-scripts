# ==============================================================================
# AutoMine_navigation.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: Left-hand-wall maze stepping, loop/stuck detection and stuck-pocket escape.
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #11, 12 there.
# ==============================================================================

import math
from AutoMine_api import Misc, Player
from AutoMine_config import (
    DIRS_8,
    LOOP_DETECT_MIN_STEPS,
    LOOP_UNIQUE_TILE_MAX,
    MAX_RECENT_EDGES,
    MAX_RECENT_POS,
    STEP_HISTORY_LEN,
)
from AutoMine_state import state
from AutoMine_combat import detect_ambush, handle_ambush
from AutoMine_terrain import (
    is_safe_cave_archway,
    is_walkable_tile,
    is_wall_tile,
    resolve_walk_z,
)


def has_strict_1tile_left_wall(x, y, dir_idx):
    for rel in (-2, -1, -3):
        _, lx, ly = DIRS_8[(dir_idx + rel) % 8]
        if is_wall_tile(x + lx, y + ly):
            return True
    return False


def has_nearby_wall(x, y, max_radius=2):
    for ox in range(-max_radius, max_radius + 1):
        for oy in range(-max_radius, max_radius + 1):
            if ox == 0 and oy == 0:
                continue
            if is_wall_tile(x + ox, y + oy):
                return True
    return False


def count_adjacent_walls(x, y):
    walls = 0
    for _, ox, oy in DIRS_8:
        if is_wall_tile(x + ox, y + oy):
            walls += 1
    return walls


def record_step(from_pos, to_pos):
    state.last_pos = from_pos

    state.recent_edges.append((from_pos, to_pos))
    if len(state.recent_edges) > MAX_RECENT_EDGES:
        state.recent_edges.pop(0)

    state.recent_positions.append(to_pos)
    if len(state.recent_positions) > MAX_RECENT_POS:
        state.recent_positions.pop(0)

    if not state.step_history:
        state.step_history.append(from_pos)
    state.step_history.append(to_pos)
    while len(state.step_history) > STEP_HISTORY_LEN:
        state.step_history.pop(0)


def clear_loop_history():
    state.last_pos = None
    del state.recent_edges[:]
    del state.step_history[:]


def is_stuck_in_loop():
    if len(state.step_history) < LOOP_DETECT_MIN_STEPS:
        return False
    return len(set(state.step_history)) <= LOOP_UNIQUE_TILE_MAX


def vector_to_dir_idx(dx, dy):
    if dx == 0 and dy == 0:
        return state.facing_idx
    angle = math.atan2(dy, dx)
    idx = int(round((angle + (math.pi / 2.0)) / (math.pi / 4.0))) % 8
    return idx


def escape_stuck_pocket(last_hits_ref):

    px = Player.Position.X
    py = Player.Position.Y
    history_set = set(state.step_history)

    wall_dx_sum = 0.0
    wall_dy_sum = 0.0
    wall_count = 0
    for ox in range(-3, 4):
        for oy in range(-3, 4):
            if ox == 0 and oy == 0:
                continue
            if is_wall_tile(px + ox, py + oy):
                wall_dx_sum += ox
                wall_dy_sum += oy
                wall_count += 1

    open_vx = 0.0
    open_vy = 0.0
    if wall_count > 0:
        mag = math.hypot(wall_dx_sum, wall_dy_sum)
        if mag > 0.001:
            open_vx = -wall_dx_sum / mag
            open_vy = -wall_dy_sum / mag

    candidates = []
    for dx in range(-6, 7):
        for dy in range(-6, 7):
            dist = math.hypot(dx, dy)
            if dist < 4.0 or dist > 6.5:
                continue

            tx = px + dx
            ty = py + dy
            if (tx, ty) in history_set:
                continue
            if not is_walkable_tile(tx, ty):
                continue
            if not has_nearby_wall(tx, ty, max_radius=2):
                continue

            adj_walls = count_adjacent_walls(tx, ty)
            if adj_walls >= 4:
                continue

            ux = dx / dist
            uy = dy / dist
            open_alignment = (ux * open_vx) + (uy * open_vy)

            score = (open_alignment * 10.0) - (dist * 0.8)
            if adj_walls in (1, 2):
                score += 4.0
            elif adj_walls == 3:
                score += 1.0

            candidates.append((score, tx, ty))

    if not candidates:
        clear_loop_history()
        state.facing_idx = (state.facing_idx + 3) % 8
        return False

    candidates.sort(key=lambda item: item[0], reverse=True)
    Player.HeadMessage(53, "Stuck pocket detected - traversing out to fresh wall...")

    for _, tx, ty in candidates[:5]:
        tz = resolve_walk_z(tx, ty)
        Player.PathFindTo(tx, ty, tz)

        for _ in range(18):
            ambush_reason = detect_ambush(last_hits_ref[0])
            if ambush_reason is not None:
                handle_ambush(ambush_reason)
                last_hits_ref[0] = Player.Hits
                clear_loop_history()
                return True

            Misc.Pause(200)
            if abs(Player.Position.X - tx) <= 1 and abs(Player.Position.Y - ty) <= 1:
                break

        moved_dist = math.hypot(Player.Position.X - px, Player.Position.Y - py)
        if moved_dist >= 2.5:
            move_dir = vector_to_dir_idx(Player.Position.X - px, Player.Position.Y - py)
            chosen_facing = move_dir
            for offset in (0, -1, 1, -2, 2, -3, 3, 4):
                cand_dir = (move_dir + offset) % 8
                if has_strict_1tile_left_wall(Player.Position.X, Player.Position.Y, cand_dir):
                    chosen_facing = cand_dir
                    break

            state.facing_idx = chosen_facing
            clear_loop_history()
            record_step((px, py), (Player.Position.X, Player.Position.Y))
            return True

    clear_loop_history()
    state.facing_idx = (state.facing_idx + 3) % 8
    return False


def attempt_single_step(dir_idx, target_x, target_y):
    dir_name, _, _ = DIRS_8[dir_idx]
    Player.Walk(dir_name)
    Misc.Pause(240)
    if Player.Position.X == target_x and Player.Position.Y == target_y:
        return True

    Player.Walk(dir_name)
    Misc.Pause(240)
    if Player.Position.X == target_x and Player.Position.Y == target_y:
        return True

    tz = resolve_walk_z(target_x, target_y)
    Player.PathFindTo(target_x, target_y, tz)
    for _ in range(8):
        Misc.Pause(150)
        if Player.Position.X == target_x and Player.Position.Y == target_y:
            return True
    return False


def step_left_hand_maze(last_hits_ref):

    ambush_reason = detect_ambush(last_hits_ref[0])
    if ambush_reason is not None:
        handle_ambush(ambush_reason)
        last_hits_ref[0] = Player.Hits
        return "AMBUSH"

    if is_stuck_in_loop():
        if escape_stuck_pocket(last_hits_ref):
            return "ESCAPED"

    px = Player.Position.X
    py = Player.Position.Y
    curr_pos = (px, py)

    turn_offsets = (-2, -1, 0, 1, 2, -3, 3, 4)

    candidates = []
    for priority_rank, offset in enumerate(turn_offsets):
        cand_dir = (state.facing_idx + offset) % 8
        _, dx, dy = DIRS_8[cand_dir]
        nx = px + dx
        ny = py + dy

        if not is_walkable_tile(nx, ny):
            continue

        next_pos = (nx, ny)
        left_contact = has_strict_1tile_left_wall(nx, ny, cand_dir)

        _, l90_x, l90_y = DIRS_8[(cand_dir - 2) % 8]
        direct_left_wall = is_wall_tile(nx + l90_x, ny + l90_y)

        cave_entry = is_safe_cave_archway(nx, ny) and not is_safe_cave_archway(px, py)

        is_immediate_backtrack = (state.last_pos is not None and next_pos == state.last_pos)
        edge_repeats = state.recent_edges.count((curr_pos, next_pos))
        pos_repeats = state.recent_positions.count(next_pos)

        score = priority_rank * 2.0

        if direct_left_wall:
            score -= 10.0
        elif left_contact:
            score -= 6.5
        else:
            score += 12.0

        if offset == 0 and direct_left_wall:
            score -= 4.5

        if cave_entry:
            score -= 15.0

        if is_immediate_backtrack:
            score += 25.0

        score += edge_repeats * 18.0
        score += pos_repeats * 3.0

        candidates.append((score, cand_dir, nx, ny))

    if not candidates:
        state.facing_idx = (state.facing_idx + 4) % 8
        return "BLOCKED"

    candidates.sort(key=lambda item: item[0])

    for _, chosen_dir, nx, ny in candidates:
        if attempt_single_step(chosen_dir, nx, ny):
            state.facing_idx = chosen_dir
            record_step(curr_pos, (nx, ny))
            return "MOVED"

    state.facing_idx = (state.facing_idx + 2) % 8
    return "BLOCKED"
