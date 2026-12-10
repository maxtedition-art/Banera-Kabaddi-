import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import streamlit as st

# ------------------------------------------------------------
# SHREE KRISHNA CLUB BANERA KABADDI TOURNAMENT
# Streamlit-only edition: no Discord, FastAPI, or Uvicorn.
# ------------------------------------------------------------

st.set_page_config(
    page_title="Shree Krishna Club | Kabaddi Tournament",
    page_icon="🏆",
    layout="wide",
)

DB_PATH = "tournament.db"


def now():
    return datetime.now(timezone.utc).isoformat()


def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with closing(db()) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                captain TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS players (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                team_id INTEGER NOT NULL,
                jersey TEXT DEFAULT '',
                role TEXT DEFAULT 'All-rounder',
                FOREIGN KEY(team_id) REFERENCES teams(id)
            );

            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_a INTEGER NOT NULL,
                team_b INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Scheduled',
                score_a INTEGER NOT NULL DEFAULT 0,
                score_b INTEGER NOT NULL DEFAULT 0,
                start_time TEXT DEFAULT '',
                winner INTEGER,
                created_at TEXT NOT NULL,
                FOREIGN KEY(team_a) REFERENCES teams(id),
                FOREIGN KEY(team_b) REFERENCES teams(id)
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id INTEGER NOT NULL,
                team_id INTEGER NOT NULL,
                player_id INTEGER,
                event_type TEXT NOT NULL,
                points INTEGER NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(match_id) REFERENCES matches(id),
                FOREIGN KEY(team_id) REFERENCES teams(id),
                FOREIGN KEY(player_id) REFERENCES players(id)
            );

            CREATE TABLE IF NOT EXISTS manual_adjustments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id INTEGER NOT NULL,
                team_id INTEGER NOT NULL,
                points INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.commit()


def get_teams():
    with closing(db()) as conn:
        return conn.execute("SELECT * FROM teams ORDER BY name").fetchall()


def get_players():
    with closing(db()) as conn:
        return conn.execute(
            """
            SELECT p.*, t.name AS team_name
            FROM players p JOIN teams t ON t.id = p.team_id
            ORDER BY t.name, p.name
            """
        ).fetchall()


def get_matches():
    with closing(db()) as conn:
        return conn.execute(
            """
            SELECT m.*, a.name AS team_a_name, b.name AS team_b_name
            FROM matches m
            JOIN teams a ON a.id = m.team_a
            JOIN teams b ON b.id = m.team_b
            ORDER BY m.id DESC
            """
        ).fetchall()


def get_match(match_id):
    with closing(db()) as conn:
        return conn.execute(
            """
            SELECT m.*, a.name AS team_a_name, b.name AS team_b_name
            FROM matches m
            JOIN teams a ON a.id = m.team_a
            JOIN teams b ON b.id = m.team_b
            WHERE m.id = ?
            """,
            (match_id,),
        ).fetchone()


def match_score(match_id):
    match = get_match(match_id)
    if not match:
        return None
    return match


def add_team(name, captain):
    with closing(db()) as conn:
        conn.execute(
            "INSERT INTO teams(name, captain, created_at) VALUES (?, ?, ?)",
            (name.strip(), captain.strip(), now()),
        )
        conn.commit()


def add_player(name, team_id, jersey, role):
    with closing(db()) as conn:
        conn.execute(
            "INSERT INTO players(name, team_id, jersey, role) VALUES (?, ?, ?, ?)",
            (name.strip(), team_id, jersey.strip(), role),
        )
        conn.commit()


def create_match(team_a, team_b, start_time):
    if team_a == team_b:
        raise ValueError("Dono teams alag honi chahiye.")
    with closing(db()) as conn:
        conn.execute(
            """
            INSERT INTO matches(team_a, team_b, start_time, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (team_a, team_b, start_time.strip() or "To be announced", now()),
        )
        conn.commit()


def change_match_status(match_id, new_status):
    with closing(db()) as conn:
        cur = conn.execute(
            "UPDATE matches SET status = ? WHERE id = ?",
            (new_status, match_id),
        )
        conn.commit()
        return cur.rowcount > 0


def add_event(match_id, team_id, event_type, points, player_id=None, note=""):
    with closing(db()) as conn:
        match = conn.execute(
            "SELECT * FROM matches WHERE id = ?", (match_id,)
        ).fetchone()

        if not match:
            raise ValueError("Match ID nahi mila.")
        if match["status"] != "Live":
            raise ValueError("Scoring ke liye match Live hona chahiye.")
        if team_id not in (match["team_a"], match["team_b"]):
            raise ValueError("Selected team is match ka hissa nahi hai.")

        if player_id is not None:
            player = conn.execute(
                "SELECT * FROM players WHERE id = ?", (player_id,)
            ).fetchone()
            if not player or player["team_id"] != team_id:
                raise ValueError("Selected player, selected team ka nahi hai.")

        conn.execute(
            """
            INSERT INTO events(
                match_id, team_id, player_id, event_type, points, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (match_id, team_id, player_id, event_type, points, note.strip(), now()),
        )

        score_column = "score_a" if team_id == match["team_a"] else "score_b"
        conn.execute(
            f"UPDATE matches SET {score_column} = {score_column} + ? WHERE id = ?",
            (points, match_id),
        )
        conn.commit()


def adjust_score(match_id, team_id, points, reason):
    with closing(db()) as conn:
        match = conn.execute(
            "SELECT * FROM matches WHERE id = ?", (match_id,)
        ).fetchone()

        if not match:
            raise ValueError("Match ID nahi mila.")
        if team_id not in (match["team_a"], match["team_b"]):
            raise ValueError("Selected team is match ka hissa nahi hai.")

        score_column = "score_a" if team_id == match["team_a"] else "score_b"
        current_score = match[score_column]
        if current_score + points < 0:
            raise ValueError("Score zero se kam nahi ho sakta.")

        conn.execute(
            f"UPDATE matches SET {score_column} = {score_column} + ? WHERE id = ?",
            (points, match_id),
        )
        conn.execute(
            """
            INSERT INTO manual_adjustments(
                match_id, team_id, points, reason, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (match_id, team_id, points, reason.strip(), now()),
        )
        conn.commit()


def finish_match(match_id):
    match = get_match(match_id)
    if not match or match["status"] != "Live":
        raise ValueError("Live match nahi mila.")

    if match["score_a"] > match["score_b"]:
        winner = match["team_a"]
    elif match["score_b"] > match["score_a"]:
        winner = match["team_b"]
    else:
        winner = None

    with closing(db()) as conn:
        conn.execute(
            "UPDATE matches SET status = 'Completed', winner = ? WHERE id = ?",
            (winner, match_id),
        )
        conn.commit()


def standings():
    rows = []
    for team in get_teams():
        played = won = lost = tied = points = scored = conceded = 0
        with closing(db()) as conn:
            completed = conn.execute(
                """
                SELECT * FROM matches
                WHERE status = 'Completed' AND (team_a = ? OR team_b = ?)
                """,
                (team["id"], team["id"]),
            ).fetchall()

        for match in completed:
            played += 1
            if match["team_a"] == team["id"]:
                mine, opponent = match["score_a"], match["score_b"]
            else:
                mine, opponent = match["score_b"], match["score_a"]

            scored += mine
            conceded += opponent

            if mine > opponent:
                won += 1
                points += 2
            elif mine == opponent:
                tied += 1
                points += 1
            else:
                lost += 1

        rows.append(
            {
                "Team": team["name"],
                "Played": played,
                "Won": won,
                "Lost": lost,
                "Tied": tied,
                "Points": points,
                "Score Difference": scored - conceded,
            }
        )

    return sorted(
        rows,
        key=lambda row: (row["Points"], row["Score Difference"]),
        reverse=True,
    )


def player_stats():
    with closing(db()) as conn:
        rows = conn.execute(
            """
            SELECT
                p.id AS ID,
                p.name AS Player,
                t.name AS Team,
                p.jersey AS Jersey,
                p.role AS Role,
                COALESCE(SUM(
                    CASE WHEN e.event_type IN ('Raid', 'Bonus', 'Super Raid')
                    THEN e.points ELSE 0 END
                ), 0) AS Raid_Points,
                COALESCE(SUM(
                    CASE WHEN e.event_type IN ('Tackle', 'Super Tackle')
                    THEN e.points ELSE 0 END
                ), 0) AS Tackle_Points,
                COALESCE(SUM(e.points), 0) AS Total_Points
            FROM players p
            JOIN teams t ON t.id = p.team_id
            LEFT JOIN events e ON e.player_id = p.id
            GROUP BY p.id
            ORDER BY Total_Points DESC, p.name
            """
        ).fetchall()
        return [dict(row) for row in rows]


def show_error(error):
    st.error(str(error))


init_db()

st.markdown(
    """
    <style>
    .stApp {background: linear-gradient(135deg, #0b1020 0%, #121c34 100%);}
    [data-testid="stHeader"] {background: rgba(0,0,0,0);}
    h1, h2, h3 {color: #e8b84e;}
    div[data-testid="stMetric"] {
        background: #151d33; border: 1px solid #293653;
        padding: 16px; border-radius: 14px;
    }
    div[data-testid="stMetric"] label {color: #aab4cc;}
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {color: #e8b84e;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🏆 SHREE KRISHNA CLUB")
st.subheader("BANERA KABADDI TOURNAMENT")
st.caption("Official Tournament Management • Streamlit Edition")

teams = get_teams()
players = get_players()
matches = get_matches()
live_matches = [m for m in matches if m["status"] == "Live"]

m1, m2, m3, m4 = st.columns(4)
m1.metric("Teams", len(teams))
m2.metric("Players", len(players))
m3.metric("Live Matches", len(live_matches))
m4.metric("Total Matches", len(matches))

tab_overview, tab_teams, tab_players, tab_matches, tab_scoring, tab_tables = st.tabs(
    ["🏠 Overview", "👥 Teams", "🧑 Players", "📅 Matches", "⚡ Live Scoring", "🏆 Tables"]
)

with tab_overview:
    st.header("Live Score & Match Center")
    if not matches:
        st.info("Abhi koi match create nahi hua hai.")
    else:
        for match in matches:
            with st.container(border=True):
                left, center, right = st.columns([4, 3, 2])
                left.markdown(
                    f"**Match #{match['id']}**  \n"
                    f"{match['team_a_name']} vs {match['team_b_name']}  \n"
                    f"<small>{match['start_time']}</small>",
                    unsafe_allow_html=True,
                )
                center.markdown(
                    f"## {match['score_a']}  –  {match['score_b']}"
                )
                right.write(match["status"])
                if match["status"] == "Completed":
                    if match["winner"]:
                        with closing(db()) as conn:
                            winner_row = conn.execute(
                                "SELECT name FROM teams WHERE id = ?",
                                (match["winner"],),
                            ).fetchone()
                        right.success(f"Winner: {winner_row['name']}")
                    else:
                        right.info("Draw")

with tab_teams:
    st.header("Team Registration")
    with st.form("add_team_form", clear_on_submit=True):
        team_name = st.text_input("Team Name", placeholder="Banera Warriors")
        captain = st.text_input("Captain Name")
        submitted = st.form_submit_button("➕ Add Team", use_container_width=True)
        if submitted:
            if len(team_name.strip()) < 2:
                st.warning("Team name kam se kam 2 characters ka hona chahiye.")
            else:
                try:
                    add_team(team_name, captain)
                    st.success(f"Team '{team_name}' successfully add ho gayi.")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("Ye team pehle se registered hai.")

    st.divider()
    st.subheader("Registered Teams")
    current_teams = get_teams()
    if current_teams:
        st.dataframe(
            [
                {
                    "Team ID": team["id"],
                    "Team": team["name"],
                    "Captain": team["captain"] or "N/A",
                }
                for team in current_teams
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Abhi koi team registered nahi hai.")

with tab_players:
    st.header("Player Registration")
    current_teams = get_teams()
    if not current_teams:
        st.info("Player add karne se pehle kam se kam ek team register karein.")
    else:
        team_options = {
            f"{team['name']} (ID {team['id']})": team["id"]
            for team in current_teams
        }
        with st.form("add_player_form", clear_on_submit=True):
            player_name = st.text_input("Player Name")
            selected_team_label = st.selectbox("Team", list(team_options.keys()))
            jersey = st.text_input("Jersey Number")
            role = st.selectbox(
                "Role", ["Raider", "Defender", "All-rounder"]
            )
            submitted = st.form_submit_button(
                "➕ Register Player", use_container_width=True
            )
            if submitted:
                if len(player_name.strip()) < 2:
                    st.warning("Player name kam se kam 2 characters ka hona chahiye.")
                else:
                    add_player(
                        player_name,
                        team_options[selected_team_label],
                        jersey,
                        role,
                    )
                    st.success(f"{player_name} registered successfully.")
                    st.rerun()

    st.divider()
    st.subheader("Registered Players")
    current_players = get_players()
    if current_players:
        st.dataframe(
            [
                {
                    "Player ID": player["id"],
                    "Player": player["name"],
                    "Team": player["team_name"],
                    "Role": player["role"],
                    "Jersey": player["jersey"],
                }
                for player in current_players
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Abhi koi player registered nahi hai.")

with tab_matches:
    st.header("Match Management")
    current_teams = get_teams()
    if len(current_teams) < 2:
        st.info("Match create karne ke liye kam se kam 2 teams register karein.")
    else:
        team_options = {
            f"{team['name']} (ID {team['id']})": team["id"]
            for team in current_teams
        }
        labels = list(team_options.keys())
        with st.form("create_match_form", clear_on_submit=True):
            team_a_label = st.selectbox("Team A", labels, key="match_team_a")
            team_b_label = st.selectbox("Team B", labels, key="match_team_b")
            start_time = st.text_input(
                "Match Date / Time", placeholder="10 Dec, 5:00 PM"
            )
            submitted = st.form_submit_button(
                "📅 Create Match", use_container_width=True
            )
            if submitted:
                try:
                    create_match(
                        team_options[team_a_label],
                        team_options[team_b_label],
                        start_time or "To be announced",
                    )
                    st.success("Match successfully schedule ho gaya.")
                    st.rerun()
                except ValueError as error:
                    show_error(error)

    st.divider()
    st.subheader("Match List")
    current_matches = get_matches()
    if current_matches:
        st.dataframe(
            [
                {
                    "Match ID": match["id"],
                    "Team A": match["team_a_name"],
                    "Score": f"{match['score_a']} - {match['score_b']}",
                    "Team B": match["team_b_name"],
                    "Time": match["start_time"],
                    "Status": match["status"],
                }
                for match in current_matches
            ],
            use_container_width=True,
            hide_index=True,
        )

        scheduled = [m for m in current_matches if m["status"] == "Scheduled"]
        if scheduled:
            scheduled_options = {
                f"#{m['id']} — {m['team_a_name']} vs {m['team_b_name']}": m["id"]
                for m in scheduled
            }
            selected = st.selectbox(
                "Scheduled match select karein",
                list(scheduled_options.keys()),
            )
            if st.button("🔴 Start Selected Match", use_container_width=True):
                change_match_status(scheduled_options[selected], "Live")
                st.success("Match LIVE ho gaya!")
                st.rerun()
    else:
        st.info("Abhi koi match schedule nahi hua hai.")

with tab_scoring:
    st.header("⚡ Live Match Scoring")
    current_matches = get_matches()
    live = [m for m in current_matches if m["status"] == "Live"]

    if not live:
        st.info("Scoring shuru karne ke liye Matches tab se ek match start karein.")
    else:
        live_options = {
            f"Match #{m['id']} — {m['team_a_name']} vs {m['team_b_name']} "
            f"({m['score_a']} - {m['score_b']})": m["id"]
            for m in live
        }
        selected_match_label = st.selectbox(
            "Live Match", list(live_options.keys())
        )
        selected_match_id = live_options[selected_match_label]
        selected_match = get_match(selected_match_id)

        score_a_col, score_b_col = st.columns(2)
        score_a_col.metric(selected_match["team_a_name"], selected_match["score_a"])
        score_b_col.metric(selected_match["team_b_name"], selected_match["score_b"])

        scoring_team_options = {
            selected_match["team_a_name"]: selected_match["team_a"],
            selected_match["team_b_name"]: selected_match["team_b"],
        }

        st.subheader("Record Raid / Tackle / Bonus")
        with st.form("score_event_form", clear_on_submit=True):
            scoring_team_label = st.selectbox(
                "Scoring Team", list(scoring_team_options.keys())
            )
            event_type = st.selectbox(
                "Event",
                [
                    "Raid",
                    "Bonus",
                    "Tackle",
                    "Super Tackle",
                    "Super Raid",
                    "All Out",
                    "Other",
                ],
            )
            event_points = st.number_input(
                "Points", min_value=1, max_value=10, value=1, step=1
            )

            team_player_rows = [
                player
                for player in get_players()
                if player["team_id"] == scoring_team_options[scoring_team_label]
            ]
            player_options = {"No player selected": None}
            player_options.update(
                {
                    f"{player['name']} (ID {player['id']})": player["id"]
                    for player in team_player_rows
                }
            )
            player_label = st.selectbox("Player (optional)", list(player_options.keys()))
            note = st.text_input("Note (optional)")
            submitted = st.form_submit_button(
                "✅ Record Event & Update Score", use_container_width=True
            )
            if submitted:
                try:
                    add_event(
                        selected_match_id,
                        scoring_team_options[scoring_team_label],
                        event_type,
                        int(event_points),
                        player_options[player_label],
                        note,
                    )
                    st.success("Event record ho gaya aur score update ho gaya.")
                    st.rerun()
                except ValueError as error:
                    show_error(error)

        st.divider()
        st.subheader("Manual Score Correction")
        with st.form("manual_score_form", clear_on_submit=True):
            manual_team_label = st.selectbox(
                "Correction Team", list(scoring_team_options.keys())
            )
            manual_points = st.number_input(
                "Points Adjustment (+/-)", min_value=-20, max_value=20, value=0
            )
            reason = st.text_input("Correction Reason")
            submitted = st.form_submit_button(
                "🛠️ Apply Score Correction", use_container_width=True
            )
            if submitted:
                if manual_points == 0:
                    st.warning("Correction points zero nahi ho sakte.")
                elif not reason.strip():
                    st.warning("Correction ka reason likhna zaroori hai.")
                else:
                    try:
                        adjust_score(
                            selected_match_id,
                            scoring_team_options[manual_team_label],
                            int(manual_points),
                            reason,
                        )
                        st.success("Manual score correction apply ho gaya.")
                        st.rerun()
                    except ValueError as error:
                        show_error(error)

        st.divider()
        if st.button("🏁 Finish This Match", type="primary", use_container_width=True):
            try:
                finish_match(selected_match_id)
                st.success("Match complete ho gaya.")
                st.rerun()
            except ValueError as error:
                show_error(error)

with tab_tables:
    st.header("🏆 Tournament Points Table")
    table_rows = standings()
    if table_rows:
        st.dataframe(table_rows, use_container_width=True, hide_index=True)
    else:
        st.info("Points table completed matches ke baad update hogi.")

    st.divider()
    st.header("⭐ Player Leaderboard")
    stats = player_stats()
    if stats:
        st.dataframe(
            [
                {
                    "Rank": index,
                    "Player": row["Player"],
                    "Team": row["Team"],
                    "Raid Points": row["Raid_Points"],
                    "Tackle Points": row["Tackle_Points"],
                    "Total Points": row["Total_Points"],
                }
                for index, row in enumerate(stats, start=1)
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Player leaderboard ke liye players register karein aur scoring karein.")

st.divider()
st.caption(
    "Shree Krishna Club Banera Kabaddi Tournament • Streamlit-only version • "
    "Discord/FastAPI/Uvicorn removed"
)
