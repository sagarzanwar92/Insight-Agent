import os
import uuid

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="InsightAgent",
    page_icon="📊",
    layout="centered",
)

st.title("InsightAgent")
st.caption("Your conversational AI business analyst")

if not os.getenv("OPENAI_API_KEY"):
    st.error("OpenAI API key is missing. Add OPENAI_API_KEY to your .env file and restart the app.")
    st.stop()

from src.agent.agent import run_agent
from src.tools.database_tools import DATABASE_PATH

if not DATABASE_PATH.exists():
    st.error("The InsightAgent database was not found.")
    st.markdown(
        "Place the prepared database at "
        "`data/database/insight_agent.duckdb`. "
        "See the README for database setup instructions."
    )
    st.stop()

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = str(uuid.uuid4())

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

with st.sidebar:
    st.subheader("Demo")
    st.caption("Prototype data: Brazilian e commerce orders from Olist.")
    if st.button("Start a new conversation", use_container_width=True):
        from src.agent.agent import conversation_manager
        conversation_manager.clear(st.session_state.conversation_id)
        st.session_state.conversation_id = str(uuid.uuid4())
        st.session_state.chat_messages = []
        st.rerun()

    st.divider()
    st.markdown("**Try asking**")
    st.markdown(
        "• What was the monthly revenue trend?\n\n"
        "• Which product categories generated the most revenue?\n\n"
        "• Which states had the highest order volume?\n\n"
        "• How did delivery performance vary by state?"
    )

for message in st.session_state.chat_messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("Ask a business question about the data")

if prompt:
    st.session_state.chat_messages.append(
        {"role": "user", "content": prompt}
    )
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Analysing your business question..."):
            try:
                answer = run_agent(
                    st.session_state.conversation_id,
                    prompt,
                )
                st.markdown(answer)
                st.session_state.chat_messages.append(
                    {"role": "assistant", "content": answer}
                )
            except Exception as exc:
                st.error(f"Unable to complete the analysis: {exc}")
