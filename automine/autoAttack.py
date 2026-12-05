import time
from System.Collections.Generic import List
from System import Byte

MELEE_RANGE = 1           # Adjacent tiles for melee & Whirlwind
SCAN_RANGE = 4            # Scan slightly wider so you don't drop target between steps
SKILL_CHECK_INTERVAL = 600  # Re-check Chivalry skill every 10 minutes (600 seconds)

BLEED_MANA = 25           # Buffer for Bleed Attack (Primary)
WHIRLWIND_MANA = 20       # Buffer for Whirlwind Attack (Secondary)
CONSECRATE_MANA = 15      # Buffer for Consecrate Weapon (10 base cost)
EOO_MANA = 22             # Buffer for Enemy of One (20 base cost)
DIVINE_FURY_MANA = 15     # Buffer for Divine Fury (10 base cost)
CLEANSE_MANA = 15         # Buffer for Cleanse by Fire (10 base cost)
REMOVE_CURSE_MANA = 25    # Buffer for Remove Curse (20 base cost)
SA_COOLDOWN = 1.2         # Seconds between special ability toggles

EOO_MOBS = [
    "rotting corpse", "lich", "skeletal dragon", "shadow wyrm", "bone demon", "mummy",
    "ogre lord", "ettin lord", "cyclops", "titan", "executioner", "evil mage lord",
    "drake", "dragon", "wyvern", "ancient wyrm", "white wyrm", "greater dragon",
    "harpy hen", "elder gazer", "poison elemental", "blood elemental", "agapite elemental",
    "verite elemental", "valorite elemental",
    "daemon", "balron", "hell hound", "gargoyle", "dread spider", "terathan matriarch",
    "ophidian matriarch", "ophidian knight",
    "frost troll", "ratman mage", "ratman archer",
    "barracoon", "neira", "rikktor", "semidar", "mephitis",
    "lord oaks", "twualo", "ilhenir", "meraktus", "serado",
    "primeval lich", "abyssal infernal"
]

NO_BLEED_MOBS = [
    "skeleton", "zombie", "spectre", "wraith", "shade", "ghost", "ghoul",
    "mummy", "lich", "bone knight", "bone magi", "skeletal", "rotting corpse",
    "elemental", "gazer", "wisp", "slime", "daemon", "imp", "gargoyle"
]

last_sa_time = 0.0
last_spell_time = 0.0
last_eoo_attempt = 0.0
last_skill_check = 0.0
chiv_skill = 0.0
current_target_serial = None
target_start_time = 0.0

def is_eoo_mob(mob):
    name = (mob.Name or "").lower()
    return any(b in name for b in EOO_MOBS)

def get_enemies(max_range):
    mob_filter = Mobiles.Filter()
    mob_filter.Enabled = True
    mob_filter.RangeMax = max_range
    mob_filter.CheckLineOfSight = True
    # 3=Gray, 4=Criminal, 5=Enemy, 6=Murderer
    mob_filter.Notorieties = List[Byte]([Byte(3), Byte(4), Byte(5), Byte(6)])
    return [m for m in Mobiles.ApplyFilter(mob_filter) if m.Serial != Player.Serial]

while Player.Connected:
    now = time.time()

    if (now - last_skill_check) >= SKILL_CHECK_INTERVAL or last_skill_check == 0.0:
        chiv_skill = Player.GetSkillValue("Chivalry")
        last_skill_check = now

    if Player.WarMode:
        nearby_enemies = get_enemies(SCAN_RANGE)

        if nearby_enemies:
            melee_enemies = [m for m in nearby_enemies if Player.DistanceTo(m) <= MELEE_RANGE]

            if melee_enemies:
                target = min(melee_enemies, key=lambda m: (0 if is_eoo_mob(m) else 1, m.Hits))
            else:
                target = min(nearby_enemies, key=lambda m: Player.DistanceTo(m))

            if target.Serial != current_target_serial:
                current_target_serial = target.Serial
                target_start_time = now

            Player.Attack(target)
            target_name = (target.Name or "").lower()
            fight_duration = now - target_start_time

            # Check if we currently want to cast Enemy of One on this target
            is_named_boss = is_eoo_mob(target)
            is_surprise_tank = (fight_duration >= 5.0 and target.Hits > (target.HitsMax * 0.6))
            same_species_around = all((m.Name or "").lower() == target_name for m in nearby_enemies)

            need_eoo = (
                bool(melee_enemies)
                and Player.DistanceTo(target) <= MELEE_RANGE
                and chiv_skill >= 55.0
                and not Player.BuffsExist("Enemy of One")
                and (is_named_boss or is_surprise_tank)
                and same_species_around
            )

            # Reserve mana for Enemy of One if it's needed and we aren't on retry cooldown
            saving_mana_for_eoo = need_eoo and (now - last_eoo_attempt) >= 4.0 and Player.Mana < 32

            # --- SPELL PRIORITY ---
            if (now - last_spell_time) >= 1.8:
                # 1. Cure Poison always takes top survival priority
                if Player.Poisoned and chiv_skill >= 15.0 and Player.Mana >= CLEANSE_MANA:
                    Spells.CastChivalry("Cleanse by Fire")
                    last_spell_time = now

                # 2. Priority Enemy of One (casts BEFORE Consecrate/Divine Fury when needed)
                elif need_eoo and Player.Mana >= EOO_MANA and (now - last_eoo_attempt) >= 4.0:
                    Spells.CastChivalry("Enemy of One")
                    last_spell_time = now
                    last_eoo_attempt = now

                # 3. Remove Curse (only when not saving mana for Enemy of One)
                elif (not saving_mana_for_eoo
                        and chiv_skill >= 85.0
                        and (Player.BuffsExist("Curse") or Player.BuffsExist("Weaken") or Player.BuffsExist("Clumsy"))
                        and Player.Mana >= REMOVE_CURSE_MANA):
                    Spells.CastChivalry("Remove Curse")
                    last_spell_time = now

                # 4. Consecrate Weapon (holds off if saving mana for Enemy of One)
                elif (not saving_mana_for_eoo
                        and not Player.BuffsExist("Consecrate Weapon")
                        and chiv_skill >= 25.0
                        and Player.Mana >= CONSECRATE_MANA):
                    Spells.CastChivalry("Consecrate Weapon")
                    last_spell_time = now

                # 5. Divine Fury (holds off if saving mana for Enemy of One)
                elif (not saving_mana_for_eoo
                        and (Player.Stam < Player.StamMax - 15 or not Player.BuffsExist("Divine Fury"))
                        and chiv_skill >= 40.0
                        and Player.Mana >= DIVINE_FURY_MANA):
                    Spells.CastChivalry("Divine Fury")
                    last_spell_time = now

            # --- SPECIAL MOVES (Also holds Bleed if saving mana for Enemy of One) ---
            if melee_enemies and (now - last_sa_time) >= SA_COOLDOWN:
                if len(melee_enemies) >= 2:
                    if not Player.HasSecondarySpecial and Player.Mana >= WHIRLWIND_MANA:
                        Player.WeaponSecondarySA()
                        last_sa_time = now
                elif not saving_mana_for_eoo:
                    can_bleed = not any(nb in target_name for nb in NO_BLEED_MOBS)
                    if can_bleed and not Player.HasPrimarySpecial and Player.Mana >= BLEED_MANA:
                        Player.WeaponPrimarySA()
                        last_sa_time = now

    Misc.Pause(250)
