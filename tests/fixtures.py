"""Synthetic Riot match payloads in the tft-match-v1 shape."""
import random

GAME_VERSION = "Linux Version 16.24.737.1234 (Dec 10 2026/12:00:00) [PUBLIC] <Releases/16.24>"
BIS = ["TFT_Item_InfinityEdge", "TFT_Item_GuinsoosRageblade", "TFT_Item_LastWhisper"]
OFF = ["TFT_Item_WarmogsArmor", "TFT_Item_BrambleVest", "TFT_Item_DragonsClaw"]


def participant(puuid, placement, level=8, gold=2, carry="TFT16_Jinx", carry_tier=2,
                items=None, trait="TFT16_Gunner", trait_units=4, augments=None, last_round=30):
    items = list(BIS if items is None else items)
    return {
        "puuid": puuid, "placement": placement, "level": level, "gold_left": gold,
        "last_round": last_round, "total_damage_to_players": 50,
        "augments": augments if augments is not None else ["TFT16_Augment_Good"],
        "traits": [
            {"name": trait, "num_units": trait_units, "style": 2, "tier_current": 2, "tier_total": 3},
            {"name": "TFT16_Unique", "num_units": 1, "style": 3, "tier_current": 1, "tier_total": 1},
        ],
        "units": [
            {"character_id": carry, "itemNames": items, "tier": carry_tier, "rarity": 4},
            {"character_id": "TFT16_Tank", "itemNames": ["TFT_Item_WarmogsArmor"], "tier": 2, "rarity": 1},
            {"character_id": "TFT16_Filler", "itemNames": [], "tier": 1, "rarity": 0},
        ],
    }


def match(match_id, participants, queue_id=1100, when=1_766_000_000_000, version=GAME_VERSION):
    return {
        "metadata": {"match_id": match_id, "participants": [p["puuid"] for p in participants]},
        "info": {"game_datetime": when, "game_version": version, "queue_id": queue_id,
                 "tft_set_number": 16, "participants": participants},
    }


def elite_lobbies(n_matches=60, seed=7):
    """Lobbies of 8 elite players where 2★ carries, BIS items and level 9 win more.

    Returns (matches, elite_puuids). Elite players are e0..e39.
    """
    rnd = random.Random(seed)
    matches = []
    for m in range(n_matches):
        ps = []
        for place in range(1, 9):
            strong = place <= 4
            ps.append(participant(
                puuid=f"e{(m * 8 + place) % 40}",  # 8 consecutive ids: unique per lobby
                placement=place,
                level=9 if strong and rnd.random() < 0.8 else 8,
                gold=rnd.randrange(0, 6),
                carry_tier=2 if strong or rnd.random() < 0.2 else 1,
                items=BIS if strong or rnd.random() < 0.2 else OFF,
                augments=["TFT16_Augment_Good"] if strong else ["TFT16_Augment_Bad"],
                last_round=36 if strong else 28 + place,
            ))
        matches.append(match(f"EUW1_{1000 + m}", ps))
    return matches, [f"e{i}" for i in range(40)]
