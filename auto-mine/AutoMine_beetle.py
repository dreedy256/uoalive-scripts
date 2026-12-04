# ==============================================================================
# AutoMine_beetle.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: Fire Beetle handling, mounting/dismounting, War Mode and the autoAttack.py handshake.
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #7, 8 there.
# ==============================================================================

from AutoMine_api import Int32, List, Misc, Mobiles, Player
from AutoMine_config import (
    AUTO_ATTACK_SCRIPT,
    FIRE_BEETLE_BODY,
    FIRE_BEETLE_SERIAL,
)


def ensure_auto_attack_running():
    if not Misc.ScriptStatus(AUTO_ATTACK_SCRIPT):
        Misc.ScriptRun(AUTO_ATTACK_SCRIPT)
        Misc.Pause(250)


def ensure_combat_ready():
    if not Player.WarMode:
        Player.SetWarMode(True)
        Misc.Pause(200)
    ensure_auto_attack_running()


def find_fire_beetle(max_range=12):
    beetle = Mobiles.FindBySerial(FIRE_BEETLE_SERIAL)
    if beetle is not None and Player.DistanceTo(beetle) <= max_range:
        return beetle

    f = Mobiles.Filter()
    f.Enabled = True
    f.RangeMax = max_range
    f.Bodies = List[Int32]([FIRE_BEETLE_BODY])
    found = Mobiles.ApplyFilter(f)
    if found and len(found) > 0:
        return found[0]
    return None


def recall_fire_beetle(wait_ms=3500):
    if Player.Mount is not None:
        return True

    beetle = find_fire_beetle(max_range=18)
    if beetle is None:
        return False

    Player.ChatSay(68, "all stop")
    Misc.Pause(250)
    Player.ChatSay(68, "all follow me")

    if Player.DistanceTo(beetle) <= 2:
        return True

    waited = 0
    while waited < wait_ms and not Player.IsGhost:
        beetle = find_fire_beetle(max_range=18)
        if beetle is None or Player.DistanceTo(beetle) <= 2:
            return True
        if waited == 1600:
            Player.ChatSay(68, "all stop")
            Misc.Pause(200)
            Player.ChatSay(68, "all follow me")
        Misc.Pause(250)
        waited += 250

    beetle = find_fire_beetle(max_range=18)
    return beetle is not None and Player.DistanceTo(beetle) <= 2


def ensure_fire_beetle_nearby(max_wait_ms=4000):
    if Player.Mount is not None:
        return True

    beetle = find_fire_beetle(max_range=16)
    if beetle is None:
        return False

    if Player.DistanceTo(beetle) <= 2:
        return True

    Player.HeadMessage(68, "Calling Fire Beetle...")
    Player.ChatSay(68, "All Follow Me")

    waited = 0
    while waited < max_wait_ms and not Player.IsGhost:
        beetle = find_fire_beetle(max_range=16)
        if beetle is None:
            return False
        if Player.DistanceTo(beetle) <= 2:
            return True
        Misc.Pause(250)
        waited += 250

    beetle = find_fire_beetle(max_range=16)
    return beetle is not None and Player.DistanceTo(beetle) <= 2


def ensure_dismounted():
    if Player.Mount is not None:
        Mobiles.UseMobile(Player.Serial)
        Misc.Pause(750)
    ensure_combat_ready()


def mount_fire_beetle():
    if Player.Mount is not None:
        ensure_combat_ready()
        return True

    beetle = find_fire_beetle(max_range=18)
    if beetle is None:
        Player.HeadMessage(38, "Could not find Fire Beetle to mount!")
        ensure_combat_ready()
        return False

    if Player.DistanceTo(beetle) > 2:
        recall_fire_beetle(wait_ms=3000)
        beetle = find_fire_beetle(max_range=18)

    if beetle is not None and Player.DistanceTo(beetle) <= 2:
        if Player.WarMode:
            Player.SetWarMode(False)
            Misc.Pause(400)

        Mobiles.UseMobile(beetle)
        Misc.Pause(750)
        ensure_combat_ready()

        if Player.Mount is not None:
            Player.HeadMessage(68, "Mounted Fire Beetle! War Mode & autoAttack.py active.")
            return True

    ensure_combat_ready()
    return Player.Mount is not None
