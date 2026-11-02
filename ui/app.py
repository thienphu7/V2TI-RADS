"""Streamlit front end; talks to the backend over HTTP only."""

import os

import streamlit as st

API_URL = os.getenv("V2T_API_URL", "http://localhost:8000")

st.set_page_config(page_title="Voice2TI-RADS", layout="wide")
st.title("Voice2TI-RADS")
st.caption(f"API: {API_URL}")
