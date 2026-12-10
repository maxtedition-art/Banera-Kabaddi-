ठीक है, मैं आपको पूरा कोड लिखकर दे रहा हूँ. आप इसे सीधे कॉपी कर लीजियेगा.
import streamlit as st
import time

st.set_page_config(page_title="श्री कृष्ण क्लब बनेरा", layout="wide")

st.title("🏆 श्री कृष्ण क्लब बनेरा - कबड्डी टूर्नामेंट")

# Sidebar for Match Setup
with st.sidebar:
    st.header("मैच सेटिंग्स")
    coach_a = st.text_input("टीम A के कोच का नाम")
    coach_b = st.text_input("टीम B के कोच का नाम")
    umpire = st.text_input("अंपायर का नाम")
    
    match_duration = st.number_input("हाफ का समय (मिनट में)", value=20)
    timer_seconds = match_duration * 60

# Match Header Info
col1, col2, col3 = st.columns(3)
with col1:
    st.write(f"**टीम A कोच:** {coach_a}")
with col2:
    st.write(f"**अंपायर:** {umpire}")
with col3:
    st.write(f"**टीम B कोच:** {coach_b}")

# Team Selection
col_t1, col_t2 = st.columns(2)
with col_t1:
    team_a_name = st.text_input("टीम A का नाम", "टीम A")
    team_a_players = st.text_area("टीम A के खिलाड़ी (एक प्रति लाइन)").split('\n')
with col_t2:
    team_b_name = st.text_input("टीम B का नाम", "टीम B")
    team_b_players = st.text_area("टीम B के खिलाड़ी (एक प्रति लाइन)").split('\n')

st.subheader(f"{team_a_name} VS {team_b_name}")

# Timer Section
if 'timer_running' not in st.session_state:
    st.session_state.timer_running = False
    st.session_state.time_left = timer_seconds

if st.button("शुरुआत / रोकें (Start/Pause Timer)"):
    st.session_state.timer_running = not st.session_state.timer_running

if st.session_state.timer_running and st.session_state.time_left > 0:
    time.sleep(1)
    st.session_state.time_left -= 1
    st.rerun()

mins, secs = divmod(st.session_state.time_left, 60)
st.metric(label="मैच टाइमर", value=f"{mins:02d}:{secs:02d}")

# Raider & Scoring Section
current_raider = st.text_input("वर्तमान रेडर का नाम")

if 'scores' not in st.session_state:
    st.session_state.scores = {team_a_name: 0, team_b_name: 0}

col_s1, col_s2 = st.columns(2)
with col_s1:
    st.metric(team_a_name, st.session_state.scores.get(team_a_name, 0))
    if st.button(f"+1 {team_a_name}"):
        st.session_state.scores[team_a_name] += 1
        st.rerun()
with col_s2:
    st.metric(team_b_name, st.session_state.scores.get(team_b_name, 0))
    if st.button(f"+1 {team_b_name}"):
        st.session_state.scores[team_b_name] += 1
        st.rerun()

if st.button("मैच रीसेट करें"):
    st.session_state.time_left = timer_seconds
    st.session_state.timer_running = False
    st.session_state.scores = {team_a_name: 0, team_b_name: 0}
    st.rerun()

