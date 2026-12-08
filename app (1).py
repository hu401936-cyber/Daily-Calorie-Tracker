import re
import streamlit as st
from groq import Groq
from youtube_transcript_api import YouTubeTranscriptApi

# ---------- Page setup ----------
st.set_page_config(page_title="YouTube Summarizer", page_icon="🎥")
st.title("🎥 YouTube Video Summarizer")

MODEL = "openai/gpt-oss-120b"
MAX_CHARS = 15000  # keeps us inside the free Groq limits

# ---------- Sidebar: API key ----------
with st.sidebar:
    st.header("Configuration")
    api_key = st.text_input("Enter your Groq API key", type="password")
    st.caption("Get a free key at console.groq.com")


# ---------- Helper functions ----------
def get_video_id(url):
    """Pull the 11-character video ID out of a YouTube link."""
    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url)
    return match.group(1) if match else None


def get_transcript(url):
    """Download the captions of a video and return them as plain text."""
    video_id = get_video_id(url)
    if not video_id:
        raise ValueError("That doesn't look like a valid YouTube link.")
    try:
        # newer versions of youtube-transcript-api
        data = YouTubeTranscriptApi().fetch(video_id)
        return " ".join(item.text for item in data)
    except AttributeError:
        # older versions
        data = YouTubeTranscriptApi.get_transcript(video_id)
        return " ".join(item["text"] for item in data)


def ask_groq(messages):
    """Send messages to Groq and return the reply text."""
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(model=MODEL, messages=messages)
    return response.choices[0].message.content


def summarize(transcript):
    """Ask Groq for Overview, Key Points and Conclusion."""
    prompt = f"""Summarize this video transcript in simple, clean language.
Use exactly this format:

## Overview
(2-3 sentences)

## Key Points
(5-7 bullet points)

## Conclusion
(2-3 sentences)

Transcript:
{transcript[:MAX_CHARS]}"""
    return ask_groq([{"role": "user", "content": prompt}])


# ---------- Remember things between clicks ----------
if "transcript" not in st.session_state:
    st.session_state.transcript = ""
    st.session_state.summary = ""
    st.session_state.chat = []

# ---------- Main screen: input ----------
mode = st.radio("Choose input type", ["YouTube link", "Paste transcript"], horizontal=True)

if mode == "YouTube link":
    user_input = st.text_input("Paste the YouTube link")
else:
    user_input = st.text_area("Paste the transcript here", height=200)

if st.button("Summarize"):
    if not api_key:
        st.warning("Please enter your Groq API key in the sidebar.")
    elif not user_input.strip():
        st.warning("Please provide a link or transcript.")
    else:
        try:
            with st.spinner("Working on it..."):
                if mode == "YouTube link":
                    transcript = get_transcript(user_input)
                else:
                    transcript = user_input
                st.session_state.transcript = transcript
                st.session_state.summary = summarize(transcript)
                st.session_state.chat = []  # start a fresh chat
        except Exception as e:
            st.error(f"Something went wrong: {e}")
            st.info("Tip: some videos have no captions. Try pasting the transcript instead.")

# ---------- Show the summary ----------
if st.session_state.summary:
    st.markdown(st.session_state.summary)

    # ---------- Follow-up questions ----------
    st.divider()
    st.subheader("💬 Ask about the video")

    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    question = st.chat_input("Ask a follow-up question...")
    if question:
        st.session_state.chat.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        system = {
            "role": "system",
            "content": "Answer questions using only this video transcript. "
                       "If the answer isn't in it, say so.\n\n"
                       + st.session_state.transcript[:MAX_CHARS],
        }
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                answer = ask_groq([system] + st.session_state.chat)
            st.markdown(answer)
        st.session_state.chat.append({"role": "assistant", "content": answer})
