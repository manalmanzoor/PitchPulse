# src/chat/schemas.py
# Tells the LLM which tools exist and what to send them. The descriptions are short on
# purpose: they are sent with every question, and the free plan counts every word.
# llm.py turns these into the format each provider wants.
from src.chat import tools

TEAM = {"type": "string", "description": "team or city, e.g. Lahore"}
PLAYER = {"type": "string", "description": "player name as typed"}
VENUE = {"type": "string", "description": "ground or city"}
PHASE = {"type": "string", "enum": list(tools.PHASES)}
SEASONS = {"season_from": {"type": "string", "description": "first season, e.g. 2024"},
           "season_to": {"type": "string", "description": "last season"}}
SITUATION = {"runs_needed": {"type": "integer"},
             "balls_left": {"type": "integer", "description": "1 over = 6"},
             "wickets_left": {"type": "integer", "description": "in hand, not lost"},
             "target": {"type": "integer", "description": "full score to reach; leave out if not given"}}
NEEDED = ["runs_needed", "balls_left", "wickets_left"]


def _schema(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": list(required)}}


TOOL_SCHEMAS = [
    _schema("data_coverage", "Seasons, teams, grounds and number of matches in the data."),
    _schema("chase_stats", "How often chases are won, also split by ground or team. Use for best chasing grounds.",
            {"venue": VENUE, "team": {"type": "string", "description": "chasing team"}, **SEASONS,
             "min_target": {"type": "integer"}, "max_target": {"type": "integer"}}),
    _schema("team_record", "A team's wins and losses, chasing and defending, per season.",
            {"team": TEAM, **SEASONS}, ["team"]),
    _schema("head_to_head", "Results between two teams.",
            {"team_a": TEAM, "team_b": TEAM, **SEASONS}, ["team_a", "team_b"]),
    _schema("phase_stats", "Batting run rate, wickets per over and boundary % by phase.",
            {"team": TEAM, "phase": PHASE,
             "innings": {"type": "string", "enum": ["chasing", "defending", "both"]}, **SEASONS}),
    _schema("batter_stats", "One batter: runs, balls, strike rate, dismissals, WPA.",
            {"player": PLAYER, "phase": PHASE, "chasing_only": {"type": "boolean"}, **SEASONS}, ["player"]),
    _schema("bowler_stats", "One bowler: economy, wickets, runs conceded, WPA.",
            {"player": PLAYER, "phase": PHASE, **SEASONS}, ["player"]),
    _schema("top_players", "Ranked players. Batter metrics: wpa, strike_rate, runs. Bowler metrics: wpa, economy, "
                           "wickets. wpa = effect on winning chases.",
            {"role": {"type": "string", "enum": ["batter", "bowler"]},
             "metric": {"type": "string", "enum": ["wpa", "strike_rate", "economy", "runs", "wickets"]},
             "phase": PHASE, "min_balls": {"type": "integer", "description": "default 60"}, **SEASONS,
             "top": {"type": "integer", "description": "at most 15"}, "chasing_only": {"type": "boolean"}},
            ["role", "metric"]),
    _schema("find_matches", "List matches with match_id and result.",
            {"team": TEAM, "opponent": TEAM, "season": {"type": "string"}, "venue": VENUE,
             "close_finish_only": {"type": "boolean"}}),
    _schema("match_summary", "One match: result and top turning points. Get match_id from find_matches.",
            {"match_id": {"type": "string"}}, ["match_id"]),
    _schema("win_probability", "The model's win % for the chasing team in a situation.", SITUATION, NEEDED),
    _schema("explain_situation", "Win % and the reasons behind it. Use for why questions.", SITUATION, NEEDED),
    _schema("next_ball_outcomes", "Win % now and after a dot, single, four, six or wicket next ball. Use for "
                                  "'what if the next ball is a six / wicket'.", SITUATION, NEEDED),
    _schema("plan_chase", "Runs per over needed in the next overs to keep win % above a threshold.",
            {**SITUATION, "overs_ahead": {"type": "integer", "description": "default 3"},
             "threshold": {"type": "integer", "description": "win %, default 50"}}, NEEDED),
    _schema("project_info", "About PitchPulse itself. Topics: data (source, match counts), features, model (how it "
                            "works, what matters most), accuracy (test matches, test seasons, scores), limitations, "
                            "how_to_use.",
            {"topic": {"type": "string", "enum": list(tools.TOPICS)}}, ["topic"]),
]

# Name -> function. Only these can be called by the LLM.
TOOL_REGISTRY = {schema["name"]: getattr(tools, schema["name"]) for schema in TOOL_SCHEMAS}
