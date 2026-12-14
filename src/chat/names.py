# src/chat/names.py
# People type "Lahore", "Pindi" or "Rizwan". The data says "Lahore Qalandars",
# "Rawalpindi Cricket Stadium" and "Mohammad Rizwan". This file finds the right name,
# or returns suggestions so the assistant can ask "Did you mean ...?".
import re
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache

import pandas as pd

from src.paths import PROCESSED_DIR
from src.predict import VENUE_ALIASES

# Short forms that can't be worked out from the full name.
TEAM_ALIASES = {
    "lahore": "Lahore Qalandars", "lq": "Lahore Qalandars",
    "karachi": "Karachi Kings", "kk": "Karachi Kings",
    "peshawar": "Peshawar Zalmi", "pz": "Peshawar Zalmi",
    "quetta": "Quetta Gladiators", "qg": "Quetta Gladiators",
    "multan": "Multan Sultans", "ms": "Multan Sultans",
    "islamabad": "Islamabad United", "iu": "Islamabad United",
    "hyderabad": "Hyderabad Kingsmen", "hk": "Hyderabad Kingsmen",
    "rawalpindi": "Rawalpindiz", "pindi": "Rawalpindiz", "rwp": "Rawalpindiz",
}
_KARACHI = "National Bank Cricket Arena, Karachi"     # called National Stadium until it was renamed
VENUE_SHORT = {
    "gaddafi": "Gaddafi Stadium, Lahore", "lahore": "Gaddafi Stadium, Lahore",
    "pindi": "Rawalpindi Cricket Stadium", "rawalpindi": "Rawalpindi Cricket Stadium",
    "national stadium": _KARACHI, "national stadium karachi": _KARACHI, "karachi": _KARACHI,
    "national bank": _KARACHI, "nbca": _KARACHI,
    "multan": "Multan Cricket Stadium", "dubai": "Dubai International Cricket Stadium",
    "sharjah": "Sharjah Cricket Stadium",
    "abu dhabi": "Sheikh Zayed Stadium, Abu Dhabi", "sheikh zayed": "Sheikh Zayed Stadium, Abu Dhabi",
}
# Well-known players whose short name fits several people in the data.
PLAYER_ALIASES = {
    "rizwan": "Mohammad Rizwan", "babar": "Babar Azam", "fakhar": "Fakhar Zaman",
    "shaheen": "Shaheen Shah Afridi", "shaheen afridi": "Shaheen Shah Afridi", "hafeez": "Mohammad Hafeez",
    "malik": "Shoaib Malik", "sarfraz": "Sarfraz Ahmed", "sarfaraz": "Sarfraz Ahmed",
    "sarfaraz ahmed": "Sarfraz Ahmed", "naseem": "Naseem Shah", "shadab": "Shadab Khan", "amir": "Mohammad Amir",
}

ACCEPT = 0.8      # this similar: use the name
SUGGEST = 0.65    # this similar: only offer it as a suggestion


def _clean(text) -> str:
    """Lower case, letters and digits only: "Misbah-ul-Haq" -> "misbah ul haq"."""
    return " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))


@lru_cache(maxsize=1)
def _lists() -> dict:
    """Every team, ground and player in the data, and the seasons in playing order."""
    balls = pd.read_parquet(PROCESSED_DIR / "balls.parquet",
                            columns=["season", "date", "venue", "team1", "team2", "batter", "bowler"])
    seasons = balls.groupby("season")["date"].agg(["min", "max"]).sort_values("min")
    return {
        "team": sorted(set(balls["team1"]) | set(balls["team2"])),
        "venue": sorted(set(balls["venue"].replace(VENUE_ALIASES))),
        "player": sorted(set(balls["batter"]) | set(balls["bowler"])),
        "season": seasons.index.tolist(),
        # {"2020/21": {"2020", "2021"}}: the calendar years in which a season was played
        "season_years": {name: {first[:4], last[:4]}
                         for name, first, last in seasons.itertuples()},
    }


def all_names(kind) -> list:
    return list(_lists()[kind])


def _found(name, confidence, **extra) -> dict:
    return {"match": name, "confidence": confidence, **extra}


def _unknown(suggestions=()) -> dict:
    return {"match": None, "suggestions": list(suggestions)[:6]}


def _match(text, names, aliases) -> dict:
    """Exact name, then short form, then similar spelling."""
    wanted = _clean(text)
    if not wanted:
        return _unknown()
    by_clean = {_clean(name): name for name in names}
    if wanted in by_clean:
        return _found(by_clean[wanted], "exact")
    if wanted in aliases:
        return _found(aliases[wanted], "alias")
    # "Qalandars", or "Gaddafi Stadium": every word typed is part of exactly one name.
    words = set(wanted.split())
    holders = [name for clean, name in by_clean.items() if words <= set(clean.split())]
    if len(holders) == 1:
        return _found(holders[0], "alias")
    if holders:
        return _unknown(holders)
    # Typing mistakes. Short forms are compared too, so "lahor" works.
    choices = {**aliases, **by_clean}
    close = get_close_matches(wanted, choices, n=6, cutoff=SUGGEST)
    # The first letter must agree, otherwise "India" would be read as "Pindi".
    if close and close[0][0] == wanted[0] and SequenceMatcher(None, wanted, close[0]).ratio() >= ACCEPT:
        return _found(choices[close[0]], "fuzzy")
    return _unknown(dict.fromkeys(choices[c] for c in close))


def match_team(text) -> dict:
    return _match(text, all_names("team"), TEAM_ALIASES)


def match_venue(text) -> dict:
    return _match(text, all_names("venue"), VENUE_SHORT)


def match_player(text) -> dict:
    """Like the others, but also understands first names: the data says "KA Pollard", not "Kieron"."""
    players = all_names("player")
    result = _match(text, players, PLAYER_ALIASES)
    if result["match"] and result["confidence"] != "fuzzy":
        # Cricsheet numbers players who share a name, e.g. "Mohammad Nawaz (3)".
        namesakes = [p for p in players if p != result["match"] and p.startswith(result["match"] + " (")]
        return {**result, "also_listed": namesakes} if namesakes else result

    words = _clean(text).split()
    if len(words) >= 2:
        # Same surname, and the initials start with the same letter.
        initials = [p for p in players if re.match(r"[A-Z]+ ", p) and _clean(p).split()[0][0] == words[0][0]
                    and _clean(p).split()[1:] == words[1:]]
        if len(initials) == 1:
            return _found(initials[0], "alias")
        if initials:
            return _unknown(initials)
    return result


def match_season(text) -> dict:
    """"2023/24", "2024", "PSL 2024" or "latest"."""
    seasons = all_names("season")
    wanted = str(text).strip().lower()
    if wanted in seasons:
        return _found(wanted, "exact")
    if wanted in ("latest", "last", "last season", "this season", "current"):
        return _found(seasons[-1], "alias")
    if short := re.search(r"(20\d\d)\s*[/-]\s*(?:20)?(\d\d)\b", wanted):     # 2023-24, 2023/2024
        label = f"{short[1]}/{short[2]}"
        return _found(label, "alias") if label in seasons else _unknown(seasons[-6:])
    if year := re.search(r"20\d\d", wanted):
        if year[0] in seasons:
            return _found(year[0], "exact")
        played = [s for s, years in _lists()["season_years"].items() if year[0] in years]
        if len(played) == 1:
            return _found(played[0], "alias")
        if played:
            return _unknown(played)          # 2020 saw parts of two seasons
    return _unknown(seasons[-6:])
