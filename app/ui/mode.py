# app/ui/mode.py
# Dark or light look. The choice lives in st.session_state["light_theme"] (a toggle in the sidebar).
import streamlit as st


def is_light() -> bool:
    return bool(st.session_state.get("pp_light", False))


def palette() -> dict:
    """Chart colours for the current look."""
    if is_light():
        return {"grid": "#D3DED8", "muted": "#5C6E65", "text": "#14211B", "lime": "#6FA82A"}
    return {"grid": "#23322B", "muted": "#97A69E", "text": "#E9EFEB", "lime": "#A8DB5C"}
