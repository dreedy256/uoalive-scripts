# ==============================================================================
# SCRIPT: AutoMine.py
# VERSION: 2.3.22
# SHARD: UOAlive (ServUO / ClassicUO + Razor Enhanced IronPython)
#
# CRITICAL INSTRUCTION FOR FUTURE AI / SCRIPT UPDATES:
# - NEVER DROP OR DILUTE ANY ACTIVE BEHAVIORAL RULES, PATHING REQUIREMENTS, OR
#   VERIFIED SHARD QUIRKS IN THIS HEADER.
# - When replacing superseded logic with a better implementation, update or
#   remove obsolete notes from the old approach so contradictory instructions
#   do not remain, while keeping all active rules and shard quirks intact.
# - ALWAYS format numeric thresholds, buffers, and counts dynamically from
#   named variables/constants in messages and logs (never hardcode literals).
# - DEBUGGING & VERSIONING RULE: Whenever diagnosing issues or updating code,
#   bump VERSION and print loaded module versions + diagnostic traces to the
#   Razor Enhanced console pane (print) so fixes can be verified immediately.
# - CLIENT CRASH PREVENTION (MANDATORY):
#   1. NEVER call Gumps.ResetGump() or Gumps.CloseGump() while a craft gump is
#      open or in flight (corrupts Razor Enhanced's gump table and crashes
#      ClassicUO).
#   2. NEVER send negative gump button IDs (button_id < 0) to Gumps.SendAction.
#   3. NEVER write recursive container-traversal loops or tight packet-lookup
#      loops over sub-containers; use Items.FindAllByID(..., depth=2) instead.
#
# GOAL & PLAYSTYLE:
# - Hands-free mining loop: Steers along mountain cliffs using true left-hand
#   wall-following maze navigation (AutoMineNavigation.py -> WallNavigator),
#   hands off safe walk-in mining caves to an isolated cave frontier explorer
#   (AutoMineCave.py -> CaveNavigator) without altering mountain wall math,
#   locks onto active ore veins on the left/shoulder (AutoMineVeins.py ->
#   VeinScanner), and digs until empty.
# - Startup Combat Readiness & War-Mode Independent Execution:
#   Automatically enables War Mode and launches autoAttack.py on startup if not
#   already active. Toggling War Mode ON or OFF later (manually via Tab, during
#   mounting, or by autoAttack.py) will NEVER stop AutoMine.py.
# - Proactive Monster & Ambush Protection (AutoMineAmbush.py -> AmbushManager):
#   1. Detects ambushes ("You have been ambushed!", ambush status gump), HP
#      loss, or hostile Gray/Criminal/Orange/Red monsters (Notoriety 3-6,
#      filtering passive wildlife unless in WarMode) within 16 tiles & +/-12 Z.
#   2. Unconditionally says "all stop" then "all follow me" so your Fire
#      Beetle stops and returns immediately; fast-smelts ore onto the beetle
#      if overloaded so carry weight never blocks mounting.
#   3. Drops War Mode -> mounts Fire Beetle -> re-enables War Mode -> ensures
#      autoAttack.py is running -> waits 5s after area/gump clears -> dismounts
#      -> re-verifies War Mode + autoAttack.py -> resumes mining.
# - Delegates routine smelting to AutoSmelt.py (Single Source of Truth):
#   Proactively triggers AutoSmelt.py whenever remaining carry capacity is
#   SMELT_WEIGHT_BUFFER stones or less ((Player.MaxWeight - Player.Weight) <=
#   SMELT_WEIGHT_BUFFER) AND smeltable ore exists in your backpack, preventing
#   Felucca double-yield overload stamina drain and lost ore.
# - Smart weight stop: Stops cleanly at (Player.MaxWeight + HARD_STOP_BUFFER)
#   (safely below ServUO's ~MaxWeight + 175 hard item-loss cap).
# - Protects Jacob's Pickaxe & auto-crafts shovels using strictly plain Iron
#   ingots (ItemID 0x1BF2, Hue 0), auto-smelting plain Iron ore first if Iron
#   ingots are below 4, and never giving up prematurely while Iron ingots or
#   Iron ore remain.
# ==============================================================================

import sys
import time
import importlib

SCRIPT_VERSION = "2.3.22"

for _mod_name in ("AutoMineNavigation", "AutoMineVeins", "AutoMineAmbush", "AutoMineCave"):
    if _mod_name in sys.modules:
        del sys.modules[_mod_name]

import AutoMineNavigation
import AutoMineVeins
import AutoMineAmbush
import AutoMineCave

try:
    reload(AutoMineNavigation)
    reload(AutoMineVeins)
    reload(AutoMineAmbush)
    reload(AutoMineCave)
except NameError:
    importlib.reload(AutoMineNavigation)
    importlib.reload(AutoMineVeins)
    importlib.reload(AutoMineAmbush)
    importlib.reload(AutoMineCave)

from AutoMineNavigation import WallNavigator
from AutoMineVeins import VeinScanner
from AutoMineAmbush import AmbushManager
from AutoMineCave import CaveNavigator

SMELT_WEIGHT_BUFFER = 25
HARD_STOP_BUFFER = 140
MINING_TOOL_IDS = [0x0F39, 0x0E86]  # Shovel, Pickaxe
JACOBS_PICKAXE_NAME = "jacob"
TINKER_TOOLS_ID = 0x1EB8
INGOT_ID = 0x1BF2
PLAIN_IRON_HUE = 0
SHOVEL_INGOT_COST = 4
ORE_IDS = [0x19B7, 0x19B8, 0x19B9, 0x19BA]
BACKPACK_SEARCH_DEPTH = 2

TINKER_BTN_MAKE_LAST = 21
TINKER_TOOLS_CATEGORY_CANDIDATES = [15, 22, 29, 36]
TINKER_SHOVEL_ITEM_CANDIDATES = [16, 23, 30, 37, 2]
MAX_STALLED_CRAFT_ATTEMPTS = 3
MAX_VEINS_PER_STEP = 12

DIG_COOLDOWN_MS = 1150
GUMP_WAIT_MS = 2500
SMELT_SCRIPT_NAME = "AutoSmelt.py"
AUTO_ATTACK_SCRIPT_NAME = "autoAttack.py"

DEPLETED_PHRASES = [
    "there is no metal here to mine",
    "target cannot be seen",
    "you can't mine that",
    "you cannot mine that",
    "that is too far away",
]
TOOL_WORN_PHRASES = [
    "you have worn out your tool",
    "broke your",
]
WAIT_PHRASES = [
    "you must wait to perform another action",
]


def _get_mod_version(mod, default="baseline"):
    return getattr(mod, "MODULE_VERSION", getattr(mod, "SCRIPT_VERSION", default))


class AutoMiner(object):
    def __init__(self):
        self.nav = WallNavigator(Player, Statics, Misc)
        self.veins = VeinScanner(Player, Statics)
        self.ambush = AmbushManager(Player, Mobiles, Items, Journal, Gumps, Target, Misc)
        self.cave = CaveNavigator(Player, Statics, Misc)
        self.last_hits = Player.Hits
        self.last_smelt_time = 0.0

        print(
            "[AutoMine v{0}] Loaded versions: AutoMine={0} | Nav={1} | Veins={2} | Ambush={3} | Cave={4}".format(
                SCRIPT_VERSION,
                _get_mod_version(AutoMineNavigation),
                _get_mod_version(AutoMineVeins),
                _get_mod_version(AutoMineAmbush),
                _get_mod_version(AutoMineCave),
            )
        )

    def _should_stop(self):
        try:
            return bool(Misc.ReadSharedValue("stop"))
        except Exception:
            return False

    def _find_backpack_items(self, item_ids, hue=-1):
        if not Player.Backpack:
            return []
        found = []
        seen_serials = set()
        for iid in item_ids:
            try:
                matches = Items.FindAllByID(iid, hue, Player.Backpack.Serial, BACKPACK_SEARCH_DEPTH)
                if matches:
                    for it in matches:
                        if it and it.Serial not in seen_serials:
                            seen_serials.add(it.Serial)
                            found.append(it)
            except Exception as err:
                print("[AutoMine v{0}] Backpack search warning: {1}".format(SCRIPT_VERSION, err))
        return found

    def count_plain_iron_ingots(self):
        total = 0
        for it in self._find_backpack_items([INGOT_ID], PLAIN_IRON_HUE):
            total += int(getattr(it, "Amount", 1))
        return total

    def has_plain_iron_ore(self):
        return len(self._find_backpack_items(ORE_IDS, PLAIN_IRON_HUE)) > 0

    def has_any_smeltable_ore(self):
        return len(self._find_backpack_items(ORE_IDS, -1)) > 0

    def ensure_startup_combat_readiness(self):
        try:
            if not Player.WarMode:
                Player.SetWarMode(True)
                Misc.Pause(250)
        except Exception as err:
            print("[AutoMine v{0}] Startup WarMode warning: {1}".format(SCRIPT_VERSION, err))

        try:
            if not Misc.ScriptStatus(AUTO_ATTACK_SCRIPT_NAME):
                Misc.ScriptRun(AUTO_ATTACK_SCRIPT_NAME)
                Misc.Pause(250)
        except Exception as err:
            print("[AutoMine v{0}] Startup autoAttack warning: {1}".format(SCRIPT_VERSION, err))

    def check_ambush(self):
        try:
            res = self.ambush.detect_ambush(self.last_hits)
            if isinstance(res, tuple) and len(res) >= 1:
                detected = bool(res[0])
                reason = res[1] if len(res) > 1 else ""
            elif isinstance(res, bool):
                detected = res
                reason = "ambush_detected"
            else:
                detected = False
                reason = ""
        except Exception as err:
            print("[AutoMine v{0}] Ambush check warning: {1}".format(SCRIPT_VERSION, err))
            detected = False
            reason = ""

        self.last_hits = Player.Hits
        if detected:
            Player.HeadMessage(38, "Ambush/Hostile detected ({0}) - engaging defense!".format(reason))
            try:
                self.ambush.handle_ambush()
            except Exception as err:
                print("[AutoMine v{0}] Ambush handler warning: {1}".format(SCRIPT_VERSION, err))
            self.last_hits = Player.Hits
            return True
        return False

    def run_auto_smelt(self):
        if not self.has_any_smeltable_ore():
            return False
        if time.time() - self.last_smelt_time < 2.5:
            return False
        self.last_smelt_time = time.time()
        Player.HeadMessage(68, "Running {0}...".format(SMELT_SCRIPT_NAME))
        try:
            Misc.ScriptRun(SMELT_SCRIPT_NAME)
            wait_elapsed = 0
            while Misc.ScriptStatus(SMELT_SCRIPT_NAME) and wait_elapsed < 15000 and not self._should_stop():
                Misc.Pause(250)
                wait_elapsed += 250
            return True
        except Exception as err:
            print("[AutoMine v{0}] AutoSmelt warning: {1}".format(SCRIPT_VERSION, err))
            return False
            veins = self.veins.find_left_wall_veins_here(facing)
            if not veins:
                return True

            dig_loops += 1
            result = self.try_mine_target(veins[0])
            if result == "no_tool":
                return False
            if result == "tool_worn":
                if self.ensure_tool() is None:
                    return False

        return True

    def run(self):
        Misc.SetSharedValue("stop", False)
        self.ensure_startup_combat_readiness()
        Player.HeadMessage(
            68,
            "Auto-Mining v{0} Started (Smelt Buffer: {1} stones)!".format(SCRIPT_VERSION, SMELT_WEIGHT_BUFFER),
        )

        if self.cave.is_on_cave_floor() and not self.cave.in_cave:
            self.cave.resume_in_cave()

        while not self._should_stop():
            if self.check_ambush():
                continue
            if not self.check_weight_and_smelt():
                break
            if self.ensure_tool() is None:
                break
            if not self.mine_all_veins_here():
                break

            if self.cave.in_cave:
                self.cave.step_cave(self.check_ambush)
                if not self.cave.in_cave:
                    try:
                        self.nav.initialize_facing_from_nearby_wall()
                    except Exception:
                        pass
                continue

            if self.cave.is_on_cave_floor():
                self.cave.resume_in_cave()
                continue

            entrance = self.cave.find_nearby_cave_entrance()
            if entrance is not None:
                entry_tile, floor_tile = entrance
                Player.HeadMessage(68, "Entering cave (max steps: {0})...".format(self.cave.max_cave_steps))
                self.cave.begin_cave_entry(entry_tile, floor_tile, self.check_ambush)
                continue

            self.nav.step_left_hand_wall(self.check_ambush)

        Player.HeadMessage(68, "Auto-Mining v{0} Stopped.".format(SCRIPT_VERSION))


if __name__ == "__main__":
    miner = AutoMiner()
    miner.run()
