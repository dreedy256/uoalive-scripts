# ==============================================================================
# MODULE: AutoMineAmbush.py
# SHARD: UOAlive (ServUO / ClassicUO + Razor Enhanced IronPython)
#
# CRITICAL INSTRUCTION FOR FUTURE AI / SCRIPT UPDATES:
# - NEVER DROP OR DILUTE ANY ACTIVE BEHAVIORAL RULES, PATHING REQUIREMENTS, OR
#   VERIFIED SHARD QUIRKS IN THIS HEADER.
# - Format all numeric thresholds and status messages dynamically from named
#   constants or instance variables rather than hardcoding numbers in strings.
#
# PURPOSE:
# - Proactive Monster & Ambush Protection (9-Step Order of Operations):
#   1. Detects ambushes ("You have been ambushed!", ambush status gump),
#      HP loss, or hostile Gray/Criminal/Orange/Red monsters (Notoriety 3-6,
#      filtering out passive wildlife like timber wolves/panthers/deer unless
#      actively in WarMode) within AMBUSH_SCAN_RANGE tiles and +/- Z BEFORE
#      they swing.
#   2. Immediately says "all stop" then "all follow me" BEFORE smelting or
#      mounting so if a monster agros your Fire Beetle first, the beetle halts
#      and returns instead of running off to fight.
#   3. Fast-smelts ore directly onto your beetle if overloaded so carry weight
#      never blocks mounting.
#   4. Drops War Mode (Player.SetWarMode(False)) so ServUO permits mounting.
#   5. Mounts your Fire Beetle (Mobiles.UseMobile(beetle)) to keep it safe.
#   6. Re-enables War Mode (Player.SetWarMode(True)).
#   7. Ensures autoAttack.py is running (Misc.ScriptRun("autoAttack.py")).
#   8. Stays mounted while all monsters are killed and the area/ambush gump
#      stays clear for AMBUSH_CLEAR_DELAY_MS.
#   9. Dismounts (Mobiles.UseMobile(Player.Serial)), re-verifies War Mode +
#      autoAttack.py, and resumes left-hand wall mining.
# ==============================================================================

from System.Collections.Generic import List
from System import Int32, Byte

AMBUSH_SCAN_RANGE = 16
AMBUSH_MAX_Z_DIFF = 12
AMBUSH_CLEAR_DELAY_MS = 5000
AMBUSH_POLL_PAUSE_MS = 500
GRAY_HOSTILE_PROXIMITY_RANGE = 3

BEETLE_INTERACT_RANGE = 2
BEETLE_SEARCH_RANGE = 18
PET_RECALL_WAIT_MS = 3500
PET_RECALL_RETRY_MS = 1500
PET_COMMAND_GAP_MS = 250
PET_POLL_MS = 250

MOUNT_WARMODE_PAUSE_MS = 400
MOUNT_ACTION_PAUSE_MS = 750
DISMOUNT_PAUSE_MS = 750
WARMODE_SETTLE_PAUSE_MS = 200
SCRIPT_START_PAUSE_MS = 250

SMELT_TARGET_TIMEOUT_MS = 1200
SMELT_ACTION_PAUSE_MS = 700
SMALL_ORE_MIN_SMELT_AMOUNT = 2

AUTO_ATTACK_SCRIPT = "autoAttack.py"
FIRE_BEETLE_SERIAL = 0x17341008
FIRE_BEETLE_BODY = 0x00A9

ORE_IDS = [0x19B7, 0x19B8, 0x19B9, 0x19BA]
SMALL_ORE_ID = 0x19B7
IRON_HUE = 0x0000

PASSIVE_ANIMAL_BODIES = {
    0x0005,  # Eagle
    0x0006,  # Bird
    0x0017,  # Dire Wolf
    0x0019,  # Grey Wolf
    0x001B,  # Grey Wolf
    0x0030,  # Scorpion
    0x003F,  # Cougar
    0x0040,  # Leopard / Panther variant
    0x0041,  # Snow Leopard
    0x0051,  # Bullfrog
    0x0058,  # Mountain Goat
    0x0064,  # Silver Wolf
    0x00C8,  # Horse
    0x00C9,  # Cat
    0x00CB,  # Pig
    0x00CC,  # Horse
    0x00CD,  # Rabbit
    0x00CF,  # Sheep
    0x00D0,  # Chicken
    0x00D1,  # Goat
    0x00D3,  # Brown Bear
    0x00D4,  # Grizzly Bear
    0x00D6,  # Panther
    0x00D8,  # Cow
    0x00D9,  # Dog
    0x00DF,  # Lamb
    0x00E1,  # Timber Wolf
    0x00E2,  # Horse
    0x00E4,  # Horse
    0x00E7,  # Cow
    0x00E8,  # Bull
    0x00E9,  # Bull
    0x00EA,  # Great Hart (Stag)
    0x00ED,  # Hind (Deer)
    0x0114,  # Reptalon
    0x0115,  # Cu Sidhe
    0x0122,  # Boar
    0x0123,  # Pack Horse
    0x0124,  # Pack Llama
    0x0317,  # Giant Beetle
}

AMBUSH_GUMP_KEYWORDS = (
    "AMBUSH",
    "ENCOUNTER",
    "MONSTERS LEFT",
    "REMAINING",
    "SURVIVE",
    "WAVE",
)

AMBUSH_TRIGGER_PHRASES = (
    "you have been ambushed",
    "is attacking you",
    "you have uncovered",
)

COMBAT_ACTIVITY_PHRASES = (
    "you have been ambushed",
    "is attacking you",
    "hits you",
    "you hit",
    "corpse",
)


class AmbushManager:
    def __init__(self, player, items, misc, mobiles, target, journal, gumps,
                 fire_beetle_serial=FIRE_BEETLE_SERIAL,
                 auto_attack_script=AUTO_ATTACK_SCRIPT,
                 scan_range=AMBUSH_SCAN_RANGE,
                 max_z_diff=AMBUSH_MAX_Z_DIFF,
                 clear_delay_ms=AMBUSH_CLEAR_DELAY_MS,
                 hard_stop_buffer=168,
                 *args, **kwargs):
        self.player = player
        self.items = items
        self.misc = misc
        self.mobiles = mobiles
        self.target = target
        self.journal = journal
        self.gumps = gumps
        self.fire_beetle_serial = fire_beetle_serial
        self.auto_attack_script = auto_attack_script
        self.scan_range = scan_range
        self.max_z_diff = max_z_diff
        self.clear_delay_ms = clear_delay_ms
        self.hard_stop_buffer = hard_stop_buffer

    def is_overloaded(self):
        return self.player.Weight > self.player.MaxWeight

    def find_fire_beetle(self, max_range=BEETLE_SEARCH_RANGE):
        beetle = self.mobiles.FindBySerial(self.fire_beetle_serial)
        if beetle is not None and self.player.DistanceTo(beetle) <= max_range:
            return beetle

        f = self.mobiles.Filter()
        f.Enabled = True
        f.RangeMax = max_range
        f.Bodies = List[Int32]([FIRE_BEETLE_BODY])
        found = self.mobiles.ApplyFilter(f)
        if found and len(found) > 0:
            return found[0]
        return None

    def recall_fire_beetle(self, wait_ms=PET_RECALL_WAIT_MS):
        """
        Immediately issues "all stop" followed by "all follow me" so a Fire Beetle
        that got aggroed or started chasing a monster halts and returns to you
        before mounting or emergency smelting.
        """
        if self.player.Mount is not None:
            return True

        self.player.ChatSay(68, "all stop")
        self.misc.Pause(PET_COMMAND_GAP_MS)
        self.player.ChatSay(68, "all follow me")

        beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)
        if beetle is None:
            return False

        if self.player.DistanceTo(beetle) <= BEETLE_INTERACT_RANGE:
            return True

        waited = 0
        last_reissue = 0
        while waited < wait_ms and not self.player.IsGhost:
            beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)
            if beetle is None:
                return False
            if self.player.DistanceTo(beetle) <= BEETLE_INTERACT_RANGE:
                return True
            if (waited - last_reissue) >= PET_RECALL_RETRY_MS:
                self.player.ChatSay(68, "all stop")
                self.misc.Pause(PET_COMMAND_GAP_MS)
                self.player.ChatSay(68, "all follow me")
                last_reissue = waited
            self.misc.Pause(PET_POLL_MS)
            waited += PET_POLL_MS

        beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)
        return beetle is not None and self.player.DistanceTo(beetle) <= BEETLE_INTERACT_RANGE

    def ensure_fire_beetle_nearby(self, max_wait_ms=PET_RECALL_WAIT_MS):
        if self.player.Mount is not None:
            return True

        beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)
        if beetle is None:
            return False

        if self.player.DistanceTo(beetle) <= BEETLE_INTERACT_RANGE:
            return True

        self.player.HeadMessage(68, "Calling Fire Beetle...")
        self.player.ChatSay(68, "all stop")
        self.misc.Pause(PET_COMMAND_GAP_MS)
        self.player.ChatSay(68, "all follow me")

        waited = 0
        while waited < max_wait_ms and not self.player.IsGhost:
            beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)
            if beetle is None:
                return False
            if self.player.DistanceTo(beetle) <= BEETLE_INTERACT_RANGE:
                return True
            self.misc.Pause(PET_POLL_MS)
            waited += PET_POLL_MS

        beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)
        return beetle is not None and self.player.DistanceTo(beetle) <= BEETLE_INTERACT_RANGE

    def ensure_auto_attack_running(self):
        if not self.misc.ScriptStatus(self.auto_attack_script):
            self.misc.ScriptRun(self.auto_attack_script)
            self.misc.Pause(SCRIPT_START_PAUSE_MS)

    def ensure_dismounted(self):
        if self.player.Mount is not None:
            self.mobiles.UseMobile(self.player.Serial)
            self.misc.Pause(DISMOUNT_PAUSE_MS)

    def mount_fire_beetle(self):
        if self.player.Mount is not None:
            self.player.SetWarMode(True)
            self.misc.Pause(WARMODE_SETTLE_PAUSE_MS)
            self.ensure_auto_attack_running()
            return True

        self.recall_fire_beetle(wait_ms=PET_RECALL_WAIT_MS)
        beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)

        if beetle is None:
            self.player.HeadMessage(38, "Could not find Fire Beetle within " + str(BEETLE_SEARCH_RANGE) + " tiles!")
            self.player.SetWarMode(True)
            self.ensure_auto_attack_running()
            return False

        if beetle is not None and self.player.DistanceTo(beetle) <= BEETLE_INTERACT_RANGE:
            if self.player.WarMode:
                self.player.SetWarMode(False)
                self.misc.Pause(MOUNT_WARMODE_PAUSE_MS)

            self.mobiles.UseMobile(beetle)
            self.misc.Pause(MOUNT_ACTION_PAUSE_MS)

            self.player.SetWarMode(True)
            self.misc.Pause(WARMODE_SETTLE_PAUSE_MS)
            self.ensure_auto_attack_running()

            if self.player.Mount is not None:
                self.player.HeadMessage(68, "Mounted Fire Beetle! War Mode & " + str(self.auto_attack_script) + " active.")
                return True

        self.player.SetWarMode(True)
        self.ensure_auto_attack_running()
        return self.player.Mount is not None

    def fast_smelt_emergency(self):
        beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)
        if beetle is None:
            return False

        if self.player.DistanceTo(beetle) > BEETLE_INTERACT_RANGE:
            self.recall_fire_beetle(wait_ms=PET_RECALL_WAIT_MS)
            beetle = self.find_fire_beetle(max_range=BEETLE_SEARCH_RANGE)

        if beetle is None or self.player.DistanceTo(beetle) > BEETLE_INTERACT_RANGE:
            return False

        smelted_any = False

        iron_piles = [
            i for i in self.player.Backpack.Contains
            if i.ItemID in ORE_IDS and i.Hue == IRON_HUE
            and i.Amount >= (SMALL_ORE_MIN_SMELT_AMOUNT if i.ItemID == SMALL_ORE_ID else 1)
        ]
        for pile in iron_piles:
            if self.player.IsGhost:
                break
            obj = self.items.FindBySerial(pile.Serial)
            if obj is None:
                continue
            if self.target.HasTarget():
                self.target.Cancel()
                self.misc.Pause(100)
            self.items.UseItem(obj)
            if self.target.WaitForTarget(SMELT_TARGET_TIMEOUT_MS, False):
                self.target.TargetExecute(beetle.Serial)
                smelted_any = True
                self.misc.Pause(SMELT_ACTION_PAUSE_MS)

        if self.is_overloaded():
            colored_piles = [
                i for i in self.player.Backpack.Contains
                if i.ItemID in ORE_IDS and i.Hue != IRON_HUE
                and i.Amount >= (SMALL_ORE_MIN_SMELT_AMOUNT if i.ItemID == SMALL_ORE_ID else 1)
            ]
            for pile in colored_piles:
                if not self.is_overloaded() or self.player.IsGhost:
                    break
                obj = self.items.FindBySerial(pile.Serial)
                if obj is None:
                    continue
                if self.target.HasTarget():
                    self.target.Cancel()
                    self.misc.Pause(100)
                self.items.UseItem(obj)
                if self.target.WaitForTarget(SMELT_TARGET_TIMEOUT_MS, False):
                    self.target.TargetExecute(beetle.Serial)
                    smelted_any = True
                    self.misc.Pause(SMELT_ACTION_PAUSE_MS)

        return smelted_any

    def has_ambush_gump(self):
        try:
            gump_ids = self.gumps.AllGumpIDs()
            if not gump_ids:
                return False
            for gid in gump_ids:
                lines = self.gumps.GetLineList(gid, False)
                if not lines:
                    continue
                joined = " ".join(str(line).upper() for line in lines)
                if "TINKERING MENU" in joined:
                    continue
                for kw in AMBUSH_GUMP_KEYWORDS:
                    if kw in joined:
                        return True
        except Exception:
            pass
        return False

    def get_nearby_hostiles(self, scan_range=None):
        rng = self.scan_range if scan_range is None else scan_range
        f = self.mobiles.Filter()
        f.Enabled = True
        f.RangeMax = rng
        f.Notorieties = List[Byte]([Byte(3), Byte(4), Byte(5), Byte(6)])
        found = self.mobiles.ApplyFilter(f)

        hostiles = []
        if not found:
            return hostiles

        pz = self.player.Position.Z
        for m in found:
            if m.Serial == self.player.Serial or m.Serial == self.fire_beetle_serial:
                continue
            if m.CanRename or m.Body == FIRE_BEETLE_BODY:
                continue
            if abs(m.Position.Z - pz) > self.max_z_diff:
                continue
            if m.Notoriety == 3:
                if m.Body in PASSIVE_ANIMAL_BODIES and not m.WarMode:
                    continue
                if not m.WarMode and self.player.DistanceTo(m) > GRAY_HOSTILE_PROXIMITY_RANGE:
                    continue
            hostiles.append(m)

        return hostiles

    def has_active_combat_activity(self, last_hits):
        if self.player.Hits < last_hits:
            return True
        if self.has_ambush_gump():
            return True
        if self.get_nearby_hostiles(scan_range=self.scan_range):
            return True

        last_target_serial = self.target.GetLastAttack()
        if last_target_serial and last_target_serial > 0:
            tgt = self.mobiles.FindBySerial(last_target_serial)
            if tgt is not None and tgt.Hits > 0 and self.player.DistanceTo(tgt) <= self.scan_range:
                return True

        for phrase in COMBAT_ACTIVITY_PHRASES:
            if self.journal.Search(phrase):
                return True

        return False

    def detect_ambush(self, last_hits):
        if self.has_ambush_gump():
            return "Ambush status gump detected!"

        if self.player.Hits < last_hits:
            return "Taking damage!"

        for phrase in AMBUSH_TRIGGER_PHRASES:
            if self.journal.Search(phrase):
                return "Journal alert: " + phrase

        hostiles = self.get_nearby_hostiles(scan_range=self.scan_range)
        if hostiles:
            name = hostiles[0].Name if hostiles[0].Name else "Monster"
            return "Threat detected: " + name

        return None

    def handle_ambush(self, reason):
        self.player.HeadMessage(38, "AMBUSH! " + str(reason))

        if self.target.HasTarget():
            self.target.Cancel()
            self.misc.Pause(150)

        # Always issue "all stop" + "all follow me" immediately so the Fire Beetle
        # halts and returns before it can chase an attacker off-screen
        self.recall_fire_beetle(wait_ms=PET_RECALL_WAIT_MS)

        if self.is_overloaded():
            self.player.HeadMessage(68, "Overloaded! Fast-smelting before mounting...")
            self.fast_smelt_emergency()

        self.mount_fire_beetle()

        clear_sec = int(self.clear_delay_ms / 1000)
        self.player.HeadMessage(53, "Fighting ambush while mounted... waiting " + str(clear_sec) + "s after clear.")
        clear_elapsed = 0
        prev_hits = self.player.Hits

        while not self.player.IsGhost:
            if not self.player.WarMode:
                self.player.SetWarMode(True)
                self.misc.Pause(150)
            self.ensure_auto_attack_running()

            if self.player.Mount is None and not self.is_overloaded():
                self.mount_fire_beetle()

            self.journal.Clear()
            self.misc.Pause(AMBUSH_POLL_PAUSE_MS)

            if self.has_active_combat_activity(prev_hits):
                clear_elapsed = 0
                prev_hits = self.player.Hits
            else:
                clear_elapsed += AMBUSH_POLL_PAUSE_MS
                if clear_elapsed >= self.clear_delay_ms:
                    break

        if not self.player.IsGhost:
            self.journal.Clear()
            self.ensure_dismounted()

            if not self.player.WarMode:
                self.player.SetWarMode(True)
                self.misc.Pause(WARMODE_SETTLE_PAUSE_MS)
            self.ensure_auto_attack_running()

            self.player.HeadMessage(68, "Ambush cleared! Dismounted (" + str(self.auto_attack_script) + " active) - resuming mining.")
