import os

import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="CyberGuard Moderator", layout="centered")
st.title("CyberGuard: moderation console")
st.caption("Personal data is hidden before analysis. A human makes the final decision.")


@st.cache_data(ttl=3000)
def get_token() -> str:
    r = requests.post(f"{API_URL}/token", json={"username": os.environ["API_USER"],
                                                "password": os.environ["API_PASSWORD"]}, timeout=10)
    r.raise_for_status()
    return r.json()["access_token"]


source = st.selectbox("Source", ["generic", "twitter", "instagram"])
text = st.text_area("Comment (Tamil, Tanglish or English)", height=120, max_chars=2000)

if st.button("Check") and text.strip():
    r = requests.post(f"{API_URL}/moderate", json={"text": text, "source": source},
                      headers={"Authorization": f"Bearer {get_token()}"}, timeout=30)
    if r.status_code == 429:
        st.warning("Rate limit reached. Try again in a minute.")
    elif r.ok:
        d = r.json()
        st.subheader(d["action"])
        if d["action"] == "ESCALATE_TO_HUMAN":
            st.info("Possible self-harm language. Respond supportively and involve a trained person.")
        c1, c2, c3 = st.columns(3)
        c1.metric("Label", d["label"])
        c2.metric("Confidence", f'{d["confidence"]:.2f}')
        c3.metric("Time (ms)", d["ms"])
        st.write("Redacted text:"); st.code(d["clean_text"])
        if d["pii_types"]:
            st.warning("Personal data hidden: " + ", ".join(sorted(set(d["pii_types"]))))
        st.radio("Moderator decision", ["Approve", "Escalate", "Remove"], horizontal=True)
    else:
        st.error(f"Error {r.status_code}")
