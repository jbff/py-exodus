"""Character entity and character creation validation for Ultima III."""
from __future__ import annotations

import builtins
from collections.abc import Callable, Sequence
from functools import wraps
from typing import Any, TypeVar

from py_exodus.constants import (
    EXP_A_LEVEL,
    MARK_LEVEL,
    MOST_GOLD,
    MOST_ITEMS,
    TOP_LEVEL,
    ArmorType,
    Profession,
    Race,
    Sex,
    Status,
    WeaponType,
)

_builtin_str = builtins.str
_builtin_int = builtins.int



#: LairWare AddExp (UltimaMisc.c:475-477): experience stops at 9899.
EXP_CAP = 9899
#: The Marks, in the order a Character holds them: marks[0..3].
MARK_SLOTS = ("kings", "fire", "snake", "force")
#: The cards, in the order a Character holds them: cards[0..3].
CARD_SLOTS = ("death", "sol", "moons", "love")



def max_hp_at(level: int) -> int:
    """A member's max HP at a level: the level is the max HP's hundreds
    (LairWare Transact, UltimaMain.c:2345-2386)."""
    return level * 100 + 50


Told = TypeVar("Told")


def while_unchanged(tells: Callable[[Sequence[Character]], Told]) -> Callable[[Sequence[Character]], Told]:
    """What ``tells`` says of some characters is worked out again only once
    any value of any of them is another than it was: they are looked at many
    times a turn. It may hang on nothing but them, and what it says is for
    reading only."""
    last: list[Any] = [None, None]

    @wraps(tells)
    def told(people: Sequence[Character]) -> Told:
        values = [vars(c) for c in people]
        if values != last[0]:
            said = tells(people)
            last[:] = [{k: v.copy() if isinstance(v, (list, dict)) else v for k, v in now.items()} for now in values], said
        return last[1]

    return told


class CharacterMeta(type):
    """Metaclass allowing PartyMember wrappers to pass isinstance(obj, Character)."""

    def __instancecheck__(cls, instance: Any) -> bool:
        if type(instance).__name__ == "PartyMember":
            return True
        return super().__instancecheck__(instance)


class Character(metaclass=CharacterMeta):
    """Player character model with stats, equipment, condition, and inventory."""

    def __init__(
        self,
        name: _builtin_str = "",
        sex: Sex | _builtin_str = Sex.MALE,
        race: Race | _builtin_str = Race.HUMAN,
        profession: Profession | _builtin_str = Profession.FIGHTER,
        strength: _builtin_int = 15,
        dexterity: _builtin_int = 15,
        intelligence: _builtin_int = 10,
        wisdom: _builtin_int = 10,
        hp: _builtin_int | None = None,
        max_hp: _builtin_int | None = None,
        mp: _builtin_int | None = None,
        max_mp: _builtin_int | None = None,
        level: _builtin_int = 1,
        exp: _builtin_int = 0,
        status: Status | _builtin_str = Status.GOOD,
        weapon: WeaponType | _builtin_str = WeaponType.NONE,
        armor: ArmorType | _builtin_str = ArmorType.NONE,
        cards: list[_builtin_int] | None = None,
        marks: list[_builtin_int] | None = None,
        keys: _builtin_int = 0,
        gems: _builtin_int = 0,
        torches: _builtin_int = 0,
        powder: _builtin_int = 0,
        food: _builtin_int = 150,
        gold: _builtin_int = 150,
        food_tenths: _builtin_int = 0,
        portrait_index: _builtin_int = 43,
        roster_slot: _builtin_int = 0,
        **kwargs: Any,
    ) -> None:
        self.name = name

        # "O" is Sex.OTHER (see constants.Sex); an unknown string is FEMALE.
        if isinstance(sex, Sex):
            self.sex = sex
        else:
            s = _builtin_str(sex).strip().upper()
            if s.startswith("M"):
                self.sex = Sex.MALE
            elif s.startswith("O"):
                self.sex = Sex.OTHER
            else:
                self.sex = Sex.FEMALE

        # Race resolution
        if isinstance(race, Race):
            self.race = race
        else:
            r = _builtin_str(race).strip()
            if r.upper() == "BOBIT":  # pre-2026-11-22 saves (old typo)
                self.race = Race.BOBBIT
            elif r.upper() in Race.__members__:
                self.race = Race[r.upper()]
            elif len(r) == 1:
                self.race = Race.from_code(r)
            else:
                self.race = Race(r.lower())

        # Profession resolution
        if isinstance(profession, Profession):
            self.profession = profession
        else:
            p = _builtin_str(profession).strip().upper()
            if p in Profession.__members__:
                self.profession = Profession[p]
            else:
                self.profession = Profession(p.lower())

        # Stats resolution (allowing str/dex/int/wis in kwargs)
        str_arg = kwargs.get("str")
        dex_arg = kwargs.get("dex")
        int_arg = kwargs.get("int", kwargs.get("int_"))
        wis_arg = kwargs.get("wis")

        self._str = str_arg if str_arg is not None else strength
        self._dex = dex_arg if dex_arg is not None else dexterity
        self._int = int_arg if int_arg is not None else intelligence
        self._wis = wis_arg if wis_arg is not None else wisdom

        # Level & EXP
        self.level = level
        self.exp = exp

        # Status condition
        if isinstance(status, Status):
            self.status = status
        else:
            st = _builtin_str(status).strip().upper()
            lookup = {
                "G": Status.GOOD,
                "GOOD": Status.GOOD,
                "P": Status.POISONED,
                "POISON": Status.POISONED,
                "POISONED": Status.POISONED,
                "D": Status.DEAD,
                "DEAD": Status.DEAD,
                "A": Status.ASH,
                "ASH": Status.ASH,
                "ASHES": Status.ASH,
            }
            self.status = lookup.get(st, Status.GOOD)

        # HP & Max HP
        if max_hp is not None:
            self._max_hp = max_hp
        elif hp is not None:
            self._max_hp = hp
        else:
            self._max_hp = max_hp_at(self.level)

        self.hp = hp if hp is not None else self._max_hp

        # MP & Max MP
        self._max_mp = max_mp
        self.mp = mp if mp is not None else (self._max_mp if self._max_mp is not None else 0)

        # Equipment
        if isinstance(weapon, WeaponType):
            self.weapon = weapon
        else:
            w = _builtin_str(weapon).strip().upper()
            self.weapon = WeaponType[w] if w in WeaponType.__members__ else WeaponType(w)

        if isinstance(armor, ArmorType):
            self.armor = armor
        else:
            a = _builtin_str(armor).strip().upper()
            self.armor = ArmorType[a] if a in ArmorType.__members__ else ArmorType(a)

        self.weapons: dict[WeaponType, _builtin_int] = {wt: 0 for wt in WeaponType}
        self.armors: dict[ArmorType, _builtin_int] = {at: 0 for at in ArmorType}

        # Cards (CARD_SLOTS) & Marks (MARK_SLOTS)
        self.cards = list(cards) if cards is not None else [0, 0, 0, 0]
        self.marks = list(marks) if marks is not None else [0, 0, 0, 0]

        # Consumables and items
        self.keys = keys
        self.gems = gems
        self.torches = torches
        self.powder = powder
        self.food = food
        self.gold = gold
        # Tenths of a ration still to eat before the next ration goes (0-9):
        # the tens digit of the C64's food hundredths byte (+$22), which
        # Party.age_chars eats one of a tick (user ruling 2026-12-05).
        self.food_tenths = food_tenths
        self.portrait_index = portrait_index
        # LairWare names a record by its roster slot, Player[1..20]
        # (UltimaNew.c:60-79, 157-185); 0 = not numbered yet (loose
        # characters). The roster screen numbers records on load.
        self.roster_slot = roster_slot

    # --- Stat properties & aliases ---
    @property
    def str(self) -> _builtin_int:
        return self._str

    @str.setter
    def str(self, val: _builtin_int) -> None:
        self._str = val

    @property
    def strength(self) -> _builtin_int:
        return self._str

    @strength.setter
    def strength(self, val: _builtin_int) -> None:
        self._str = val

    @property
    def dex(self) -> _builtin_int:
        return self._dex

    @dex.setter
    def dex(self, val: _builtin_int) -> None:
        self._dex = val

    @property
    def dexterity(self) -> _builtin_int:
        return self._dex

    @dexterity.setter
    def dexterity(self, val: _builtin_int) -> None:
        self._dex = val

    @property
    def int(self) -> _builtin_int:
        return self._int

    @int.setter
    def int(self, val: _builtin_int) -> None:
        self._int = val

    @property
    def intelligence(self) -> _builtin_int:
        return self._int

    @intelligence.setter
    def intelligence(self, val: _builtin_int) -> None:
        self._int = val

    @property
    def wis(self) -> _builtin_int:
        return self._wis

    @wis.setter
    def wis(self, val: _builtin_int) -> None:
        self._wis = val

    @property
    def wisdom(self) -> _builtin_int:
        return self._wis

    @wisdom.setter
    def wisdom(self, val: _builtin_int) -> None:
        self._wis = val

    # --- Health & Mana properties ---
    @property
    def max_hp(self) -> _builtin_int:
        return self._max_hp

    @max_hp.setter
    def max_hp(self, val: _builtin_int) -> None:
        self._max_hp = val

    @property
    def max_mp(self) -> _builtin_int:
        if self._max_mp is not None:
            return self._max_mp
        return self.compute_max_mp()

    @max_mp.setter
    def max_mp(self, val: _builtin_int | None) -> None:
        self._max_mp = val

    def mp_max_parts(self) -> tuple[_builtin_int | None, _builtin_int | None]:
        """The MP max that INT and WIS each give this profession, None where
        the stat gives none. A Druid takes the higher of the two, a Ranger
        the lower (:meth:`compute_max_mp`)."""
        prof = self.profession
        if prof == Profession.WIZARD:
            return self.intelligence, None
        if prof == Profession.CLERIC:
            return None, self.wisdom
        if prof in (Profession.ALCHEMIST, Profession.LARK):
            return self.intelligence // 2, None
        if prof in (Profession.PALADIN, Profession.ILLUSIONIST):
            return None, self.wisdom // 2
        if prof in (Profession.DRUID, Profession.RANGER):
            return self.intelligence // 2, self.wisdom // 2
        return None, None

    def start_out(self) -> None:
        """What every new character starts with beyond its record, however
        it is made (the roster's creator, the parties autoplay forms, the
        reset script): the starting kit and full MP.

        Full MP is py-exodus's rule (user ruling, confirmed 2026-12-20): a
        new adventurer is an adult with full HP, so a caster starts with
        full MP too. The C64 and LairWare start at 0 (the C64 zeroes the
        record at BOOT $19BB-$19C5 and never writes MP, +$19)."""
        self.mp = self.compute_max_mp()
        self.give_starting_kit()

    def give_starting_kit(self) -> None:
        """A new character's kit, the C64's (user ruling 2026-12-04): one
        Dagger and one Cloth armour, owned but not readied or worn (the C64
        leaves +$30 and +$28 at 0; LairWare readies both)."""
        self.weapons[WeaponType.DAGGER] = self.weapons.get(WeaponType.DAGGER, 0) + 1
        self.armors[ArmorType.CLOTH] = self.armors.get(ArmorType.CLOTH, 0) + 1

    def compute_max_mp(self) -> _builtin_int:
        """Calculate maximum MP based on profession and casting attributes."""
        from_int, from_wis = self.mp_max_parts()
        if from_int is None and from_wis is None:
            return 0
        if from_int is None or from_wis is None:
            return from_int if from_wis is None else from_wis
        if self.profession == Profession.RANGER:
            return min(from_int, from_wis)
        return max(from_int, from_wis)

    # --- Status condition queries ---
    def is_dead(self) -> bool:
        """Return True if character is dead."""
        return self.status == Status.DEAD

    def is_disabled(self) -> bool:
        """Return True if character cannot act (dead or ashes)."""
        return self.status in (Status.DEAD, Status.ASHES)

    # --- Progression & Lord British ---
    def adjust_gold(self, pts: _builtin_int) -> _builtin_int:
        """Adjust this character's gold, clamped to 0..9999.

        Gold lives on the individual character record, not on the party;
        vendor purchases, chest loot, and shrine donations all debit or credit
        a member's own purse.
        """
        self.gold = max(0, min(MOST_GOLD, self.gold + pts))
        return self.gold

    def lord_british_refusal(self) -> str | None:
        """Why Lord British refuses this member, or None (UltimaMain.c:2357-2380):
        "experience" (message 91), "no_more" (92, at 25), "mark" (93, past
        level 4 without the Mark of Kings). LW's after-the-fall branch
        (263 "Sosaria thanks you!", no cap at 25) is gone: the game ends
        when Exodus falls (user ruling 2026-11-25)."""
        # The port keeps LW's max-HP level as ``level`` (max HP = level * 100 + 50).
        hp_level = int(self.level)
        if self.exp // EXP_A_LEVEL < hp_level:
            return "experience"
        if hp_level >= TOP_LEVEL:
            return "no_more"
        if hp_level >= MARK_LEVEL and (not self.marks or self.marks[0] == 0):
            return "mark"
        return None

    def levels_due(self) -> _builtin_int:
        """How many levels Lord British would raise this member now, one
        after another: those the experience is there for, up to the level he
        stops at."""
        if self.lord_british_refusal():
            return 0
        stops = TOP_LEVEL if self.marks and self.marks[0] else MARK_LEVEL
        return min(self.exp // EXP_A_LEVEL + 1, stops) - _builtin_int(self.level)

    def meet_lord_british(self) -> bool:
        """LairWare Transact, Lord British (UltimaMain.c:2345-2386).

        The max-HP hundreds (an old x50 max counts as the hundred below) are
        the level: experience hundreds below it -> "Experience more"; at 25
        -> "No more"; past 4 without the Mark of Kings
        -> "Seek ye the Mark of Kings". Otherwise max HP rises by 100 (cap
        9950) -- one level per visit, with no healing and no cure.
        """
        if self.lord_british_refusal() is not None:
            return False
        hp_level = int(self.level)
        self.level = min(99, hp_level + 1)
        self.max_hp = max_hp_at(self.level)

        # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): no random stat gains on level-up — stats increase only at shrines (ruling; GBC/NES/LW all agree no gains; LW UltimaMisc.c:442-456)

        return True

    def award_xp(self, amount: int) -> None:
        """Award experience points up to LairWare's 9899 cap (AddExp,
        UltimaMisc.c:475-477: ``if (experience > 9899) experience = 9899``)."""
        self.exp = min(EXP_CAP, self.exp + amount)

    # --- Character Creation Validation ---
    @classmethod
    def validate_creation(
        cls,
        race: Race | _builtin_str,
        profession: Profession | _builtin_str,
        strength: _builtin_int,
        dexterity: _builtin_int,
        intelligence: _builtin_int,
        wisdom: _builtin_int,
        max_points: _builtin_int = 50,
        min_stat: _builtin_int = 5,
        max_stat: _builtin_int = 25,
    ) -> tuple[bool, _builtin_str]:
        """Validate attribute allocations according to Ultima III character creation rules."""
        if isinstance(race, _builtin_str):
            race = Race[race.upper()] if race.upper() in Race.__members__ else Race(race.lower())
        if isinstance(profession, _builtin_str):
            prof_str = profession.strip().upper()
            profession = (
                Profession[prof_str]
                if prof_str in Profession.__members__
                else Profession(prof_str.lower())
            )

        total_points = strength + dexterity + intelligence + wisdom
        if total_points > max_points:
            return (
                False,
                f"Total allocated points ({total_points}) exceed maximum allowable ({max_points}).",
            )

        stats = [
            ("Strength", strength, race.max_str),
            ("Dexterity", dexterity, race.max_dex),
            ("Intelligence", intelligence, race.max_int),
            ("Wisdom", wisdom, race.max_wis),
        ]

        for name, val, cap in stats:
            if val < min_stat:
                return False, f"{name} ({val}) is below minimum allowable ({min_stat})."
            if val > max_stat:
                return False, f"{name} ({val}) exceeds character creation maximum ({max_stat})."
            if val > cap:
                return (
                    False,
                    f"{name} ({val}) exceeds racial maximum cap for {race.name} ({cap}).",
                )

        return True, ""

    @classmethod
    def create(
        cls,
        name: _builtin_str,
        sex: Sex | _builtin_str = Sex.MALE,
        race: Race | _builtin_str = Race.HUMAN,
        profession: Profession | _builtin_str = Profession.FIGHTER,
        strength: _builtin_int = 15,
        dexterity: _builtin_int = 15,
        intelligence: _builtin_int = 10,
        wisdom: _builtin_int = 10,
        validate: bool = True,
    ) -> Character:
        """Factory helper creating and optionally validating a character."""
        if validate:
            valid, err = cls.validate_creation(
                race=race,
                profession=profession,
                strength=strength,
                dexterity=dexterity,
                intelligence=intelligence,
                wisdom=wisdom,
            )
            if not valid:
                raise ValueError(f"Invalid character attributes: {err}")

        return cls(
            name=name,
            sex=sex,
            race=race,
            profession=profession,
            strength=strength,
            dexterity=dexterity,
            intelligence=intelligence,
            wisdom=wisdom,
        )

    # --- Serialization ---
    def ready_weapon(self, index_or_type: _builtin_int | WeaponType, asset_mgr: Any = None) -> bool:
        """Ready weapon by index (0-15 / A-P) or WeaponType.

        Handles inventory adjustments and profession constraints.
        Index 0 (NONE / Hands) un-equips weapon back into inventory.
        """
        weapon_types = list(WeaponType)
        if isinstance(index_or_type, int):
            if index_or_type < 0 or index_or_type >= len(weapon_types):
                return False
            target_wt = weapon_types[index_or_type]
        else:
            target_wt = index_or_type

        # Bare hands
        if target_wt == WeaponType.NONE:
            if self.weapon != WeaponType.NONE:
                self.weapons[self.weapon] = min(MOST_ITEMS, self.weapons.get(self.weapon, 0) + 1)
            self.weapon = WeaponType.NONE
            return True

        # Already equipped
        if self.weapon == target_wt:
            return True

        # Check inventory
        if self.weapons.get(target_wt, 0) <= 0:
            return False

        # Check profession constraints
        if asset_mgr is not None:
            w_def = asset_mgr.get_weapon(target_wt.name.lower())
            if w_def is not None and not w_def.can_use(self.profession):
                return False

        # Unequip old weapon into inventory
        if self.weapon != WeaponType.NONE:
            self.weapons[self.weapon] = min(MOST_ITEMS, self.weapons.get(self.weapon, 0) + 1)

        self.weapon = target_wt
        self.weapons[target_wt] = max(0, self.weapons.get(target_wt, 0) - 1)
        return True

    def wear_armor(self, index_or_type: _builtin_int | ArmorType, asset_mgr: Any = None) -> bool:
        """Wear armor by index (0-7 / A-H) or ArmorType.

        Handles inventory adjustments and profession constraints.
        Index 0 (NONE / Skin) un-equips armor back into inventory.
        """
        armor_types = list(ArmorType)
        if isinstance(index_or_type, int):
            if index_or_type < 0 or index_or_type >= len(armor_types):
                return False
            target_at = armor_types[index_or_type]
        else:
            target_at = index_or_type

        # Bare skin
        if target_at == ArmorType.NONE:
            if self.armor != ArmorType.NONE:
                self.armors[self.armor] = min(MOST_ITEMS, self.armors.get(self.armor, 0) + 1)
            self.armor = ArmorType.NONE
            return True

        # Already worn
        if self.armor == target_at:
            return True

        # Check inventory
        if self.armors.get(target_at, 0) <= 0:
            return False

        # Check profession constraints
        if asset_mgr is not None:
            a_def = asset_mgr.get_armor(target_at.name.lower())
            if a_def is not None and not a_def.can_use(self.profession):
                return False

        # Unequip old armor into inventory
        if self.armor != ArmorType.NONE:
            self.armors[self.armor] = min(MOST_ITEMS, self.armors.get(self.armor, 0) + 1)

        self.armor = target_at
        self.armors[target_at] = max(0, self.armors.get(target_at, 0) - 1)
        return True

    def to_dict(self) -> dict[_builtin_str, Any]:
        """Serialize character state to dictionary."""
        return {
            "name": self.name,
            "sex": self.sex.value if isinstance(self.sex, Sex) else _builtin_str(self.sex),
            "race": self.race.value if isinstance(self.race, Race) else _builtin_str(self.race),
            "profession": (
                self.profession.value
                if isinstance(self.profession, Profession)
                else _builtin_str(self.profession)
            ),
            "status": (
                self.status.value if isinstance(self.status, Status) else _builtin_str(self.status)
            ),
            "hp": self.hp,
            "max_hp": self.max_hp,
            "mp": self.mp,
            # max_mp is deliberately NOT serialized: only current mana is stored
            # and the max is recomputed from profession/stats on every load.
            # from_dict never reads it back either.
            "level": self.level,
            "exp": self.exp,
            "str": self.str,
            "dex": self.dex,
            "int": self.int,
            "wis": self.wis,
            "weapon": (
                self.weapon.value
                if isinstance(self.weapon, WeaponType)
                else _builtin_str(self.weapon)
            ),
            "armor": (
                self.armor.value
                if isinstance(self.armor, ArmorType)
                else _builtin_str(self.armor)
            ),
            "weapons": {
                wt.value: count
                for wt, count in self.weapons.items()
                if count > 0
            },
            "armors": {
                at.value: count
                for at, count in self.armors.items()
                if count > 0
            },
            "cards": list(self.cards),
            "marks": list(self.marks),
            "keys": self.keys,
            "gems": self.gems,
            "torches": self.torches,
            "powder": self.powder,
            "food": self.food,
            "gold": self.gold,
            "food_tenths": self.food_tenths,
            "portrait_index": self.portrait_index,
            "roster_slot": self.roster_slot,
        }

    @classmethod
    def from_dict(cls, data: dict[_builtin_str, Any]) -> Character:
        """Instantiate character from serialized dictionary."""
        char = cls(
            # Names are always capitals (user ruling 2026-12-04).
            name=str(data.get("name", "") or "").upper(),
            sex=data.get("sex", Sex.MALE),
            race=data.get("race", Race.HUMAN),
            profession=data.get("profession", Profession.FIGHTER),
            strength=data.get("str", data.get("strength", 15)),
            dexterity=data.get("dex", data.get("dexterity", 15)),
            intelligence=data.get("int", data.get("intelligence", 10)),
            wisdom=data.get("wis", data.get("wisdom", 10)),
            hp=data.get("hp"),
            max_hp=data.get("max_hp"),
            mp=data.get("mp"),
            # max_mp is not saved: it follows from the stats and profession.
            level=data.get("level", 1),
            exp=data.get("exp", 0),
            status=data.get("status", Status.GOOD),
            weapon=data.get("weapon", WeaponType.NONE),
            armor=data.get("armor", ArmorType.NONE),
            cards=data.get("cards", [0, 0, 0, 0]),
            marks=data.get("marks", [0, 0, 0, 0]),
            keys=data.get("keys", 0),
            gems=data.get("gems", 0),
            torches=data.get("torches", 0),
            powder=data.get("powder", 0),
            food=data.get("food", 150),
            gold=data.get("gold", 150),
            food_tenths=data.get("food_tenths", 0),
            portrait_index=data.get("portrait_index", 43),
            roster_slot=data.get("roster_slot", 0),
        )
        if "weapons" in data and isinstance(data["weapons"], dict):
            for k, count in data["weapons"].items():
                k_str = _builtin_str(k).strip().upper()
                wt = WeaponType[k_str] if k_str in WeaponType.__members__ else WeaponType(k_str)
                char.weapons[wt] = _builtin_int(count)

        if "armors" in data and isinstance(data["armors"], dict):
            for k, count in data["armors"].items():
                k_str = _builtin_str(k).strip().upper()
                at = ArmorType[k_str] if k_str in ArmorType.__members__ else ArmorType(k_str)
                char.armors[at] = _builtin_int(count)

        return char

    def __repr__(self) -> _builtin_str:
        race_name = self.race.name if isinstance(self.race, Race) else _builtin_str(self.race)
        prof_name = (
            self.profession.name
            if isinstance(self.profession, Profession)
            else _builtin_str(self.profession)
        )
        status_val = self.status.value if isinstance(self.status, Status) else _builtin_str(self.status)
        return (
            f"Character({self.name!r}, {race_name}, {prof_name}, "
            f"Lvl:{self.level}, HP:{self.hp}/{self.max_hp}, MP:{self.mp}/{self.max_mp}, "
            f"Status:{status_val})"
        )
