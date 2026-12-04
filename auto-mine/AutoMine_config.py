# ==============================================================================
# AutoMine_config.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: All tunable constants: weight limits, ids, hues, serials, scan ranges, tile sets.
#          Edit values here (e.g. FIRE_BEETLE_SERIAL, ENTER_CAVES_ALLOWED).
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #5, 6, 9, 10 there.
# ==============================================================================

HARD_STOP_BUFFER = 168
DEPLETED_COOLDOWN_SEC = 420      # Re-enable mined 8x8 veins after 7 minutes for looping
ENTER_CAVES_ALLOWED = True       # Set False if you ever want strictly exterior-only mining
DIRS_8 = [
    ("North",     0, -1),
    ("Northeast", 1, -1),
    ("East",      1,  0),
    ("Southeast", 1,  1),
    ("South",     0,  1),
    ("Southwest",-1,  1),
    ("West",     -1,  0),
    ("Northwest",-1, -1),
]
MAX_RECENT_EDGES = 28
MAX_RECENT_POS = 40
STEP_HISTORY_LEN = 12
LOOP_DETECT_MIN_STEPS = 8
LOOP_UNIQUE_TILE_MAX = 3
AMBUSH_SCAN_RANGE = 16
AMBUSH_MAX_Z_DIFF = 12
AMBUSH_CLEAR_DELAY_MS = 5000
AUTO_ATTACK_SCRIPT = "autoAttack.py"
ENCOUNTER_GUMP_ID = 0x2e29c88e
TOOL_IDS = [0x0E86, 0x0F39]
TINKER_TOOL_IDS = [0x1EB8, 0x1EBC]
ORE_IDS = [0x19B7, 0x19B8, 0x19B9, 0x19BA]
SMALL_ORE_ID = 0x19B7
INGOT_ID = 0x1BF2
IRON_HUE = 0x0000
FIRE_BEETLE_SERIAL = 0x17341008
FIRE_BEETLE_BODY = 0x00A9
SMELT_SCRIPT_NAME = "AutoSmelt.py"
TINKER_GUMP_ID = 0x313345f4
BTN_MAKE_SHOVEL = 202
MAX_CRAFT_ATTEMPTS = 6
PASSIVE_ANIMAL_BODIES = {
    0x0005, 0x0006, 0x0017, 0x0019, 0x001B, 0x0030, 0x003F, 0x0040,
    0x0041, 0x0051, 0x0058, 0x0064, 0x00C8, 0x00C9, 0x00CB, 0x00CC,
    0x00CD, 0x00CF, 0x00D0, 0x00D1, 0x00D3, 0x00D4, 0x00D6, 0x00D8,
    0x00D9, 0x00DF, 0x00E1, 0x00E2, 0x00E4, 0x00E7, 0x00E8, 0x00E9,
    0x00EA, 0x00ED, 0x0114, 0x0115, 0x0122, 0x0123, 0x0124, 0x0317,
}
CAVE_FLOOR_IDS = set(range(0x053B, 0x0554)) | {
    0x056A, 0x056B, 0x056C, 0x056D, 0x056E, 0x056F, 0x0570
}
ROCK_LAND_IDS = (
    set(range(0x00DC, 0x00E8)) | set(range(0x00EC, 0x00F8)) |
    set(range(0x00FC, 0x0108)) | set(range(0x010C, 0x0118)) |
    set(range(0x011E, 0x012A)) | set(range(0x0141, 0x0145)) |
    set(range(0x021F, 0x0244)) | set(range(0x024A, 0x0257)) |
    set(range(0x0259, 0x026D))
)
VOID_LAND_IDS = {0x0001, 0x0002, 0x0244}
KNOWN_DUNGEON_ENTRANCES = (
    (2499, 921), (1298, 1080), (4111, 434), (1176, 2637),
    (4721, 3824), (514, 1561), (2043, 238), (2923, 3409),
    (1999, 81), (5451, 3143), (4596, 3630), (2574, 476),
)
DUNGEON_WARNING_STATIC_IDS = (
    set(range(0x1AE0, 0x1AE5)) | set(range(0x1B09, 0x1B11)) |
    set(range(0x0EE3, 0x0EE7)) | {0x0E31, 0x19AB}
)
AMBUSH_GUMP_KEYWORDS = ("AMBUSH", "ENCOUNTER", "MONSTERS LEFT", "REMAINING", "SURVIVE", "WAVE")
AMBUSH_TRIGGER_PHRASES = ("you have been ambushed", "is attacking you", "you have uncovered")
COMBAT_ACTIVITY_PHRASES = ("you have been ambushed", "is attacking you", "hits you", "you hit", "corpse")
