import os
import asyncio
import sqlite3
from datetime import datetime, timezone
from contextlib import closing

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
import uvicorn

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN", "")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "change-this-to-a-long-random-secret")
WEB_HOST = os.getenv("WEB_HOST", "127.0.0.1")
WEB_PORT = int(os.getenv("WEB_PORT", "8000"))
DB_PATH = os.path.join("data", "tournament.db")

if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN missing. .env file mein Discord bot token set karein.")
if ADMIN_TOKEN == "change-this-to-a-long-random-secret":
    print("WARNING: .env mein ADMIN_TOKEN ko strong private value se change karein.")

os.makedirs("data", exist_ok=True)

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with closing(db()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS teams(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            captain TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS players(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            team_id INTEGER NOT NULL,
            jersey TEXT DEFAULT '',
            role TEXT DEFAULT 'All-rounder',
            FOREIGN KEY(team_id) REFERENCES teams(id)
        );
        CREATE TABLE IF NOT EXISTS matches(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_a INTEGER NOT NULL,
            team_b INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'scheduled',
            score_a INTEGER NOT NULL DEFAULT 0,
            score_b INTEGER NOT NULL DEFAULT 0,
            start_time TEXT DEFAULT '',
            winner INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY(team_a) REFERENCES teams(id),
            FOREIGN KEY(team_b) REFERENCES teams(id)
        );
        CREATE TABLE IF NOT EXISTS events(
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
        CREATE TABLE IF NOT EXISTS manual_adjustments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id INTEGER NOT NULL,
            team_id INTEGER NOT NULL,
            points INTEGER NOT NULL,
            reason TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
        c.commit()

def now():
    return datetime.now(timezone.utc).isoformat()

def team_row(team_id):
    with closing(db()) as c:
        return c.execute("SELECT * FROM teams WHERE id=?", (team_id,)).fetchone()

def match_row(match_id):
    with closing(db()) as c:
        return c.execute("""
          SELECT m.*, a.name AS team_a_name, b.name AS team_b_name
          FROM matches m JOIN teams a ON a.id=m.team_a
          JOIN teams b ON b.id=m.team_b WHERE m.id=?
        """, (match_id,)).fetchone()

def match_score(match_id):
    m = match_row(match_id)
    if not m:
        return None
    return {
        "match_id": m["id"], "team_a": m["team_a_name"], "team_b": m["team_b_name"],
        "score_a": m["score_a"], "score_b": m["score_b"], "status": m["status"],
        "winner": team_row(m["winner"])["name"] if m["winner"] and team_row(m["winner"]) else None
    }

def add_event(match_id, team_id, event_type, points, player_id=None, note=""):
    with closing(db()) as c:
        m = c.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()
        if not m:
            raise ValueError("Match ID nahi mila.")
        if m["status"] != "live":
            raise ValueError("Match live nahi hai. Pehle match start karein.")
        if team_id not in (m["team_a"], m["team_b"]):
            raise ValueError("Ye team is match ka hissa nahi hai.")
        if player_id:
            p = c.execute("SELECT * FROM players WHERE id=?", (player_id,)).fetchone()
            if not p or p["team_id"] != team_id:
                raise ValueError("Player selected team ka nahi hai.")
        c.execute("INSERT INTO events(match_id,team_id,player_id,event_type,points,note,created_at) VALUES(?,?,?,?,?,?,?)",
                  (match_id, team_id, player_id, event_type, points, note, now()))
        col = "score_a" if team_id == m["team_a"] else "score_b"
        c.execute(f"UPDATE matches SET {col}={col}+? WHERE id=?", (points, match_id))
        c.commit()

def adjust_score(match_id, team_id, points, reason):
    with closing(db()) as c:
        m = c.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()
        if not m or team_id not in (m["team_a"], m["team_b"]):
            raise ValueError("Match/team ID galat hai.")
        col = "score_a" if team_id == m["team_a"] else "score_b"
        current = m[col]
        if current + points < 0:
            raise ValueError("Score zero se kam nahi ho sakta.")
        c.execute(f"UPDATE matches SET {col}={col}+? WHERE id=?", (points, match_id))
        c.execute("INSERT INTO manual_adjustments(match_id,team_id,points,reason,created_at) VALUES(?,?,?,?,?)",
                  (match_id, team_id, points, reason, now()))
        c.commit()

def standings():
    with closing(db()) as c:
        teams = c.execute("SELECT * FROM teams ORDER BY name").fetchall()
        rows = []
        for t in teams:
            played = won = lost = tied = points = scored = conceded = 0
            ms = c.execute("SELECT * FROM matches WHERE status='completed' AND (team_a=? OR team_b=?)",
                           (t["id"], t["id"])).fetchall()
            for m in ms:
                played += 1
                if m["team_a"] == t["id"]:
                    mine, opp = m["score_a"], m["score_b"]
                else:
                    mine, opp = m["score_b"], m["score_a"]
                scored += mine; conceded += opp
                if mine > opp: won += 1; points += 2
                elif mine == opp: tied += 1; points += 1
                else: lost += 1
            rows.append({"team": t["name"], "played": played, "won": won, "lost": lost,
                         "tied": tied, "points": points, "score_diff": scored-conceded})
        return sorted(rows, key=lambda x: (x["points"], x["score_diff"]), reverse=True)

def player_stats():
    with closing(db()) as c:
        ps = c.execute("""
          SELECT p.id,p.name,p.jersey,t.name AS team,
          COALESCE(SUM(CASE WHEN e.event_type IN ('raid','bonus','super_raid') THEN e.points ELSE 0 END),0) AS raid_points,
          COALESCE(SUM(CASE WHEN e.event_type IN ('tackle','super_tackle') THEN e.points ELSE 0 END),0) AS tackle_points,
          COALESCE(SUM(e.points),0) AS total_points
          FROM players p JOIN teams t ON t.id=p.team_id
          LEFT JOIN events e ON e.player_id=p.id
          GROUP BY p.id ORDER BY total_points DESC
        """).fetchall()
        return [dict(x) for x in ps]

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree

def is_admin(interaction: discord.Interaction):
    return interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.administrator

@tree.command(name="setup", description="Tournament ke Discord channels create karne mein madad")
@app_commands.check(is_admin)
async def setup(interaction: discord.Interaction):
    guild = interaction.guild
    if not guild:
        return await interaction.response.send_message("Is command ko server mein use karein.", ephemeral=True)
    names = ["tournament-announcements", "live-scores", "match-commentary", "player-stats"]
    made = []
    for name in names:
        if not discord.utils.get(guild.text_channels, name=name):
            await guild.create_text_channel(name)
            made.append(name)
    msg = "Tournament channels ready!"
    if made:
        msg += "\nCreated: " + ", ".join(made)
    else:
        msg += "\nRequired channels pehle se maujood hain."
    await interaction.response.send_message(msg, ephemeral=True)

@tree.command(name="team_add", description="Tournament mein team add karein")
@app_commands.describe(name="Team ka naam", captain="Captain ka naam")
@app_commands.check(is_admin)
async def team_add(interaction: discord.Interaction, name: str, captain: str = ""):
    try:
        with closing(db()) as c:
            cur = c.execute("INSERT INTO teams(name,captain,created_at) VALUES(?,?,?)", (name.strip(), captain, now()))
            c.commit()
            tid = cur.lastrowid
        await interaction.response.send_message(f"✅ Team **{name}** add ho gayi. Team ID: `{tid}`")
    except sqlite3.IntegrityError:
        await interaction.response.send_message("Ye team pehle se registered hai.", ephemeral=True)

@tree.command(name="teams", description="Registered teams ki list")
async def teams_cmd(interaction: discord.Interaction):
    with closing(db()) as c:
        rows = c.execute("SELECT * FROM teams ORDER BY name").fetchall()
    msg = "\n".join([f"`{r['id']}` • **{r['name']}** — Captain: {r['captain'] or 'N/A'}" for r in rows]) or "Abhi koi team nahi."
    await interaction.response.send_message("**Registered Teams**\n" + msg)

@tree.command(name="player_add", description="Player register karein")
@app_commands.describe(name="Player name", team_id="Team ID", jersey="Jersey number", role="Raider/Defender/All-rounder")
@app_commands.choices(role=[
    app_commands.Choice(name="Raider", value="Raider"),
    app_commands.Choice(name="Defender", value="Defender"),
    app_commands.Choice(name="All-rounder", value="All-rounder")
])
@app_commands.check(is_admin)
async def player_add(interaction: discord.Interaction, name: str, team_id: int, jersey: str = "", role: app_commands.Choice[str] = None):
    t = team_row(team_id)
    if not t:
        return await interaction.response.send_message("Team ID nahi mila.", ephemeral=True)
    with closing(db()) as c:
        cur = c.execute("INSERT INTO players(name,team_id,jersey,role) VALUES(?,?,?,?)",
                        (name, team_id, jersey, role.value if role else "All-rounder"))
        c.commit()
    await interaction.response.send_message(f"✅ **{name}** registered for **{t['name']}**. Player ID: `{cur.lastrowid}`")

@tree.command(name="players", description="Player list aur IDs dekhein")
async def players_cmd(interaction: discord.Interaction):
    with closing(db()) as c:
        rows = c.execute("SELECT p.*,t.name AS team FROM players p JOIN teams t ON t.id=p.team_id ORDER BY t.name,p.name").fetchall()
    msg = "\n".join([f"`{r['id']}` • **{r['name']}** ({r['role']}) — {r['team']} | #{r['jersey']}" for r in rows]) or "Players registered nahi hain."
    await interaction.response.send_message("**Players**\n" + msg[:1900])

@tree.command(name="match_create", description="Do teams ke beech match schedule karein")
@app_commands.describe(team_a_id="First team ID", team_b_id="Second team ID", start_time="Optional: date/time text")
@app_commands.check(is_admin)
async def match_create(interaction: discord.Interaction, team_a_id: int, team_b_id: int, start_time: str = "To be announced"):
    if team_a_id == team_b_id or not team_row(team_a_id) or not team_row(team_b_id):
        return await interaction.response.send_message("Dono alag aur valid Team IDs dein.", ephemeral=True)
    with closing(db()) as c:
        cur = c.execute("INSERT INTO matches(team_a,team_b,start_time,created_at) VALUES(?,?,?,?)",
                        (team_a_id, team_b_id, start_time, now()))
        c.commit()
    m = match_row(cur.lastrowid)
    await interaction.response.send_message(f"🏟️ Match `{m['id']}` scheduled: **{m['team_a_name']} vs {m['team_b_name']}** | {start_time}")

@tree.command(name="match_start", description="Scheduled match ko live karein")
@app_commands.describe(match_id="Match ID")
@app_commands.check(is_admin)
async def match_start(interaction: discord.Interaction, match_id: int):
    with closing(db()) as c:
        cur = c.execute("UPDATE matches SET status='live' WHERE id=? AND status='scheduled'", (match_id,))
        c.commit()
    if cur.rowcount:
        await interaction.response.send_message(f"🔴 Match `{match_id}` LIVE ho gaya!")
    else:
        await interaction.response.send_message("Match nahi mila ya already live/completed hai.", ephemeral=True)

async def score_event_command(interaction, match_id, team_id, event_type, points, player_id=None, note=""):
    try:
        add_event(match_id, team_id, event_type, points, player_id, note)
        s = match_score(match_id)
        await interaction.response.send_message(
            f"✅ {event_type.replace('_',' ').title()} recorded (+{points}).\n"
            f"**{s['team_a']} {s['score_a']} – {s['score_b']} {s['team_b']}**")
    except ValueError as e:
        await interaction.response.send_message(str(e), ephemeral=True)

@tree.command(name="raid", description="Successful raid points record karein")
@app_commands.describe(match_id="Match ID", team_id="Scoring team ID", points="Raid points", player_id="Raider player ID")
@app_commands.check(is_admin)
async def raid(interaction: discord.Interaction, match_id: int, team_id: int, points: app_commands.Range[int,1,7], player_id: int = None):
    await score_event_command(interaction, match_id, team_id, "raid", points, player_id)

@tree.command(name="bonus", description="Bonus point record karein")
@app_commands.check(is_admin)
async def bonus(interaction: discord.Interaction, match_id: int, team_id: int, player_id: int = None):
    await score_event_command(interaction, match_id, team_id, "bonus", 1, player_id)

@tree.command(name="tackle", description="Successful tackle points record karein")
@app_commands.describe(points="Normal tackle 1, super tackle 2 ya rules ke mutabik")
@app_commands.check(is_admin)
async def tackle(interaction: discord.Interaction, match_id: int, team_id: int, points: app_commands.Range[int,1,3] = 1, player_id: int = None):
    et = "super_tackle" if points >= 2 else "tackle"
    await score_event_command(interaction, match_id, team_id, et, points, player_id)

@tree.command(name="super_raid", description="Super raid record karein")
@app_commands.check(is_admin)
async def super_raid(interaction: discord.Interaction, match_id: int, team_id: int, points: app_commands.Range[int,3,7], player_id: int = None):
    await score_event_command(interaction, match_id, team_id, "super_raid", points, player_id)

@tree.command(name="all_out", description="All-out bonus record karein (default 2 points)")
@app_commands.check(is_admin)
async def all_out(interaction: discord.Interaction, match_id: int, team_id: int, points: app_commands.Range[int,1,5] = 2):
    await score_event_command(interaction, match_id, team_id, "all_out", points)

@tree.command(name="manual_score", description="Admin manual score correction karein (+/- points)")
@app_commands.describe(match_id="Match ID", team_id="Team ID", points="Points adjustment, negative bhi ho sakta hai", reason="Correction reason")
@app_commands.check(is_admin)
async def manual_score(interaction: discord.Interaction, match_id: int, team_id: int, points: app_commands.Range[int,-20,20], reason: str):
    try:
        adjust_score(match_id, team_id, points, reason)
        s = match_score(match_id)
        await interaction.response.send_message(f"🛠️ Score adjusted. **{s['team_a']} {s['score_a']} – {s['score_b']} {s['team_b']}**")
    except ValueError as e:
        await interaction.response.send_message(str(e), ephemeral=True)

@tree.command(name="score", description="Match ka current score dekhein")
async def score_cmd(interaction: discord.Interaction, match_id: int):
    s = match_score(match_id)
    if not s:
        return await interaction.response.send_message("Match ID nahi mila.")
    await interaction.response.send_message(f"**{s['team_a']} {s['score_a']} – {s['score_b']} {s['team_b']}**\nStatus: `{s['status']}`")

@tree.command(name="matches", description="Tournament ke matches dekhein")
async def matches_cmd(interaction: discord.Interaction):
    with closing(db()) as c:
        rows = c.execute("""
          SELECT m.*,a.name AS a,b.name AS b FROM matches m
          JOIN teams a ON a.id=m.team_a JOIN teams b ON b.id=m.team_b
          ORDER BY m.id DESC LIMIT 20
        """).fetchall()
    msg = "\n".join([f"`{r['id']}` **{r['a']} {r['score_a']}–{r['score_b']} {r['b']}** · {r['status']} · {r['start_time']}" for r in rows]) or "Matches abhi create nahi hue."
    await interaction.response.send_message("**Recent Matches**\n" + msg[:1900])

@tree.command(name="standings", description="Tournament points table")
async def standings_cmd(interaction: discord.Interaction):
    rows = standings()
    msg = "\n".join([f"**{i}. {r['team']}** — P:{r['played']} W:{r['won']} L:{r['lost']} T:{r['tied']} Pts:{r['points']} Diff:{r['score_diff']}" for i,r in enumerate(rows,1)]) or "Points table ke liye teams add karein."
    await interaction.response.send_message("🏆 **Points Table**\n" + msg[:1900])

@tree.command(name="leaderboard", description="Top player points leaderboard")
async def leaderboard(interaction: discord.Interaction):
    rows = player_stats()[:10]
    msg = "\n".join([f"**{i}. {p['name']}** ({p['team']}) — Total {p['total_points']} | Raid {p['raid_points']} | Tackle {p['tackle_points']}" for i,p in enumerate(rows,1)]) or "Player stats abhi available nahi."
    await interaction.response.send_message("⭐ **Player Leaderboard**\n" + msg[:1900])

@tree.command(name="match_finish", description="Match complete karein aur winner declare karein")
@app_commands.check(is_admin)
async def match_finish(interaction: discord.Interaction, match_id: int):
    m = match_row(match_id)
    if not m or m["status"] != "live":
        return await interaction.response.send_message("Live match ID nahi mila.", ephemeral=True)
    winner = m["team_a"] if m["score_a"] > m["score_b"] else m["team_b"] if m["score_b"] > m["score_a"] else None
    with closing(db()) as c:
        c.execute("UPDATE matches SET status='completed',winner=? WHERE id=?", (winner, match_id))
        c.commit()
    s = match_score(match_id)
    result = f"Winner: **{s['winner']}**" if s["winner"] else "Match Draw!"
    await interaction.response.send_message(f"🏁 Match completed!\n**{s['team_a']} {s['score_a']} – {s['score_b']} {s['team_b']}**\n{result}")

@tree.error
async def on_app_command_error(interaction: discord.Interaction, error):
    msg = "Is command ke liye aapke paas Manage Server permission honi chahiye." if isinstance(error, app_commands.CheckFailure) else f"Error: {error}"
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)

@bot.event
async def on_ready():
    try:
        synced = await tree.sync()
        print(f"Discord logged in as {bot.user}; {len(synced)} slash commands synced.")
    except Exception as e:
        print("Command sync error:", e)

# ---------- Web dashboard ----------
app = FastAPI(title="Shree Krishna Club Kabaddi Tournament")

def require_admin(token):
    if not token or token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid admin token")

class TeamIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    captain: str = ""

class PlayerIn(BaseModel):
    name: s
