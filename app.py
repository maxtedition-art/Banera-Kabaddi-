import streamlit as st
import time

# Page Configuration
st.set_page_config(page_title="श्री कृष्ण क्लब बनेरा - कबड्डी टूर्नामेंट", layout="wide")

# Session State Initialization
if 'timer_running' not in st.session_state:
    st.session_state.timer_running = False
if 'time_left' not in st.session_state:
    st.session_state.time_left = 20 * 60  # Default 20 minutes in seconds
if 'score_a' not in st.session_state:
    st.session_state.score_a = 0
if 'score_b' not in st.session_state:
    st.session_state.score_b = 0
if 'raider' not in st.session_state:
    st.session_state.raider = ""
if 'history' not in st.session_state:
    st.session_state.history = []

# Function to format time
def format_time(seconds):
    mins = seconds // 60
    secs = seconds % 60
    return f"{mins:02d}:{secs:02d}"

# Title
st.title("🏆 श्री कृष्ण क्लब बनेरा - कबड्डी टूर्नामेंट")

# Sidebar for Match Setup & Settings
st.sidebar.header("मैच सेटिंग्स और विवरण")

with st.sidebar:
    match_duration = st.number_input("मैच का समय (मिनट में)", value=20)
    if st.button("समय सेट करें"):
        st.session_state.time_left = match_duration * 60
    
    coach_a = st.text_input("टीम A कोच:")
    umpire = st.text_input("अंपायर:")
    coach_b = st.text_input("टीम B कोच:")

# Team Details
col1, col2 = st.columns(2)

with col1:
    team_a_name = st.text_input("टीम A का नाम", "टीम A")
    team_a_players = st.text_area("टीम A के खिलाड़ी (एक प्रति लाइन)")
    players_a = [p.strip() for p in team_a_players.split('\n') if p.strip()]

with col2:
    team_b_name = st.text_input("टीम B का नाम", "टीम B")
    team_b_players = st.text_area("टीम B के खिलाड़ी (एक प्रति लाइन)")
    players_b = [p.strip() for p in team_b_players.split('\n') if p.strip()]

st.divider()

# Live Match Controls
st.header(f"{team_a_name} VS {team_b_name}")

if st.button("शुरुआत / रोकें (Start/Pause Timer)"):
    st.session_state.timer_running = not st.session_state.timer_running

st.subheader("मैच टाइमर")
timer_placeholder = st.empty()
timer_placeholder.metric("Remaining Time", format_time(st.session_state.time_left))

if st.session_state.timer_running and st.session_state.time_left > 0:
    time.sleep(1)
    st.session_state.time_left -= 1
    timer_placeholder.metric("Remaining Time", format_time(st.session_state.time_left))
    st.rerun()

current_raider = st.text_input("वर्तमान रेडर का नाम")

# Scoring System
c1, c2 = st.columns(2)

with c1:
    st.subheader(f"{team_a_name}: {st.session_state.score_a}")
    if st.button(f"+1 {team_a_name}"):
        st.session_state.score_a += 1
        st.session_state.history.append((team_a_name, current_raider, 1))
        st.rerun()
    if st.button(f"-1 {team_a_name}") and st.session_state.score_a > 0:
        st.session_state.score_a -= 1
        st.rerun()

with c2:
    st.subheader(f"{team_b_name}: {st.session_state.score_b}")
    if st.button(f"+1 {team_b_name}"):
        st.session_state.score_b += 1
        st.session_state.history.append((team_b_name, current_raider, 1))
        st.rerun()
    if st.button(f"-1 {team_b_name}") and st.session_state.score_b > 0:
        st.session_state.score_b -= 1
        st.rerun()

st.divider()

# Match Reset
if st.button("मैच रीसेट करें"):
    st.session_state.time_left = match_duration * 60
    st.session_state.score_a = 0
    st.session_state.score_b = 0
    st.session_state.timer_running = False
    st.session_state.history = []
    st.rerun()
    
