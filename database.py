import os

import psycopg
from psycopg.rows import dict_row


def get_database_url():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        try:
            import streamlit as st
        except ModuleNotFoundError:
            st = None
        if st is not None:
            from streamlit.errors import StreamlitSecretNotFoundError

            try:
                database_url = st.secrets["DATABASE_URL"]
            except (KeyError, StreamlitSecretNotFoundError):
                database_url = None

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set it in the runtime environment "
            "or Streamlit Cloud Secrets."
        )
    return database_url


def get_db_connection():
    return psycopg.connect(
        get_database_url(),
        connect_timeout=10,
        prepare_threshold=None,
        row_factory=dict_row,
        sslmode="require",
    )
