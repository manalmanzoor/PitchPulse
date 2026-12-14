# app/ui/teams.py
# One colour and one short code per franchise, so a team looks the same on every page.
# Colours are never used alone: the team name or code is always shown next to them.

GREY = "#7C8C82"   # for any team that is not in the list yet

TEAMS = {
    "Islamabad United": ("IU", "#EB6263"),
    "Karachi Kings": ("KK", "#338CED"),
    "Lahore Qalandars": ("LQ", "#3FA65F"),
    "Multan Sultans": ("MS", "#00A888"),
    "Peshawar Zalmi": ("PZ", "#D28E05"),
    "Quetta Gladiators": ("QG", "#9887EF"),
    "Hyderabad Kingsmen": ("HK", "#E24D8B"),
    "Rawalpindiz": ("RWP", "#E76624"),
}


def team_colour(team: str) -> str:
    return TEAMS[team][1] if team in TEAMS else GREY


def team_code(team: str) -> str:
    """Short code, or the initials for a team we don't know yet."""
    if team in TEAMS:
        return TEAMS[team][0]
    return "".join(word[0] for word in team.split()).upper()
