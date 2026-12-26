import os

import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError


load_dotenv()


def get_setting(name: str) -> str | None:
    value = os.getenv(name)
    if value and value.strip():
        return value.strip()

    try:
        value = st.secrets.get(name)
    except StreamlitSecretNotFoundError:
        return None

    if isinstance(value, str) and value.strip():
        return value.strip()
    return None
