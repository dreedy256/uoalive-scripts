# ==============================================================================
# AutoMine_combat.py  --  PART OF THE AutoMine SCRIPT (entry point: AutoMine.py)
#
# Purpose: Ambush / hostile detection and the 9-step ambush response.
#
# Not meant to be run on its own. AutoMine.py imports it.
# The full behavior rules live in the header of AutoMine.py; the shard
# quirks that apply to this file are TECHNICAL NOTES #8, 9, 10 there.
# ==============================================================================

from AutoMine_api import (
    Byte,
    Gumps,
    Journal,
    List,
    Misc,
    Mobiles,
    Player,
    Target,
)
from AutoMine_config import (
    AMBUSH_CLEAR_DELAY_MS,
    AMBUSH_GUMP_KEYWORDS,
    AMBUSH_MAX_Z_DIFF,
    AMBUSH_SCAN_RANGE,
    AMBUSH_TRIGGER_PHRASES,
    COMBAT_ACTIVITY_PHRASES,
    ENCOUNTER_GUMP_ID,
    FIRE_BEETLE_BODY,
    FIRE_BEETLE_SERIAL,
    PASSIVE_ANIMAL_BODIES,
)
from AutoMine_beetle import (
    ensure_combat_ready,
    ensure_dismounted,
    mount_fire_beetle,
    recall_fire_beetle,
)
from AutoMine_weight import fast_smelt_emergency, is_overloaded


def has_ambush_gump():
    try:
        gump_ids = Gumps.AllGumpIDs()
        if not gump_ids:
            return False
        if ENCOUNTER_GUMP_ID in gump_ids:
            return True
        for gid in gump_ids:
            lines = Gumps.GetLineList(gid, False)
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


def get_nearby_hostiles(scan_range=AMBUSH_SCAN_RANGE):
    f = Mobiles.Filter()
    f.Enabled = True
    f.RangeMax = scan_range
    f.Notorieties = List[Byte]([Byte(3), Byte(4), Byte(5), Byte(6)])
    found = Mobiles.ApplyFilter(f)

    hostiles = []
    if not found:
        return hostiles

    pz = Player.Position.Z
    for m in found:
        if m.Serial == Player.Serial or m.Serial == FIRE_BEETLE_SERIAL:
            continue
        if m.CanRename or m.Body == FIRE_BEETLE_BODY:
            continue
        if abs(m.Position.Z - pz) > AMBUSH_MAX_Z_DIFF:
            continue
        if m.Notoriety == 3:
            if m.Body in PASSIVE_ANIMAL_BODIES and not m.WarMode:
                continue
            if not m.WarMode and Player.DistanceTo(m) > 3:
                continue
        hostiles.append(m)

    return hostiles


def has_active_combat_activity(last_hits):
    if Player.Hits < last_hits:
        return True
    if has_ambush_gump():
        return True
    if get_nearby_hostiles(scan_range=AMBUSH_SCAN_RANGE):
        return True

    last_target_serial = Target.GetLastAttack()
    if last_target_serial and last_target_serial > 0:
        tgt = Mobiles.FindBySerial(last_target_serial)
        if tgt is not None and tgt.Hits > 0 and Player.DistanceTo(tgt) <= AMBUSH_SCAN_RANGE:
            return True

    for phrase in COMBAT_ACTIVITY_PHRASES:
        if Journal.Search(phrase):
            return True

    return False


def detect_ambush(last_hits):
    if has_ambush_gump():
        return "Ambush Encounter gump detected!"

    if Player.Hits < last_hits:
        return "Taking damage!"

    for phrase in AMBUSH_TRIGGER_PHRASES:
        if Journal.Search(phrase):
            return "Journal alert: " + phrase

    hostiles = get_nearby_hostiles(scan_range=AMBUSH_SCAN_RANGE)
    if hostiles:
        name = hostiles[0].Name if hostiles[0].Name else "Monster"
        return "Threat detected: " + name

    return None


def handle_ambush(reason):
    Player.HeadMessage(38, "AMBUSH! " + reason)

    if Target.HasTarget():
        Target.Cancel()
        Misc.Pause(150)

    recall_fire_beetle(wait_ms=2500)

    if is_overloaded():
        Player.HeadMessage(68, "Overloaded! Fast-smelting before mounting...")
        fast_smelt_emergency()

    mount_fire_beetle()

    Player.HeadMessage(53, "Fighting ambush while mounted... waiting for area to clear.")
    clear_elapsed = 0
    prev_hits = Player.Hits

    while not Player.IsGhost:
        ensure_combat_ready()

        if Player.Mount is None and not is_overloaded():
            mount_fire_beetle()

        Journal.Clear()
        Misc.Pause(500)

        if has_active_combat_activity(prev_hits):
            clear_elapsed = 0
            prev_hits = Player.Hits
        else:
            clear_elapsed += 500
            if clear_elapsed >= AMBUSH_CLEAR_DELAY_MS:
                break

    if not Player.IsGhost:
        Journal.Clear()
        ensure_dismounted()
        ensure_combat_ready()
        Player.HeadMessage(68, "Ambush cleared! Dismounted (War Mode & autoAttack active) - resuming mining.")
