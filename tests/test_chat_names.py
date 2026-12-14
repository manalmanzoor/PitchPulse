# Checks that loosely typed names find the right team, ground, player or season.
import pytest

from src.chat import names


@pytest.mark.parametrize("typed, expected", [
    ("Lahore Qalandars", "Lahore Qalandars"), ("lahore", "Lahore Qalandars"), ("Qalandars", "Lahore Qalandars"),
    ("Pindi", "Rawalpindiz"), ("lahor", "Lahore Qalandars"), ("IU", "Islamabad United"),
])
def test_teams(typed, expected):
    assert names.match_team(typed)["match"] == expected


@pytest.mark.parametrize("typed, expected", [
    ("Pindi", "Rawalpindi Cricket Stadium"), ("Gaddafi", "Gaddafi Stadium, Lahore"),
    ("National Stadium", "National Bank Cricket Arena, Karachi"),     # the ground's old name
    ("National Stadium, Karachi", "National Bank Cricket Arena, Karachi"), ("sharja", "Sharjah Cricket Stadium"),
])
def test_venues(typed, expected):
    assert names.match_venue(typed)["match"] == expected


@pytest.mark.parametrize("typed, expected, confidence", [
    ("Babar Azam", "Babar Azam", "exact"), ("Rizwan", "Mohammad Rizwan", "alias"),
    ("Kieron Pollard", "KA Pollard", "alias"), ("Babar Azm", "Babar Azam", "fuzzy"),
])
def test_players(typed, expected, confidence):
    found = names.match_player(typed)
    assert (found["match"], found["confidence"]) == (expected, confidence)


def test_shared_surname_gives_suggestions():
    found = names.match_player("Afridi")
    assert found["match"] is None and "Shahid Afridi" in found["suggestions"]


def test_players_with_the_same_name_are_mentioned():
    assert names.match_player("Mohammad Nawaz")["also_listed"] == ["Mohammad Nawaz (3)"]


@pytest.mark.parametrize("kind, typed", [
    ("team", "India"), ("team", "Mumbai Indians"), ("venue", "Lord's"), ("player", "Virat Kohli"),
    ("player", "Zorbo Blim"), ("player", ""), ("season", "1999"),
])
def test_unknown_names_are_never_guessed(kind, typed):
    assert getattr(names, f"match_{kind}")(typed)["match"] is None


@pytest.mark.parametrize("typed, expected", [
    ("2023/24", "2023/24"), ("2024", "2023/24"), ("2023-24", "2023/24"), (2025, "2025"), ("latest", "2026"),
])
def test_seasons(typed, expected):
    assert names.match_season(typed)["match"] == expected


def test_2020_fits_two_seasons():
    assert names.match_season("2020")["suggestions"] == ["2019/20", "2020/21"]


def test_every_alias_points_to_a_real_name():
    for kind, aliases in [("team", names.TEAM_ALIASES), ("venue", names.VENUE_SHORT), ("player", names.PLAYER_ALIASES)]:
        assert set(aliases.values()) <= set(names.all_names(kind))
