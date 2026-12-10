import streamlit as st
import pandas as pd

st.set_page_config(page_title="श्री कृष्ण क्लब बनेरा", layout="wide")

st.title("🏟️ श्री कृष्ण क्लब बनेरा - कबड्डी टूर्नामेंट")

if 'teams' not in st.session_state:
    st.session_state['teams'] = ['टीम A', 'टीम B', 'टीम C', 'टीम D']
    st.session_state['scores'] = {t: [0, 0] for t in st.session_state['teams']}

menu = st.sidebar.radio("मेनू", ["मैच स्कोरबोर्ड", "पॉइंट्स टेबल", "प्लेयर स्टेट्स"])

if menu == "मैच स्कोरबोर्ड":
    st.header("⚡ लाइव स्कोरबोर्ड")
    col1, col2 = st.columns(2)
    with col1:
        team_a = st.selectbox("टीम A", st.session_state['teams'], key='team_a')
    with col2:
        team_b = st.selectbox("टीम B", [t for t in st.session_state['teams'] if t != team_a], key='team_b')

    st.subheader(f"{team_a} VS {team_b}")
  
