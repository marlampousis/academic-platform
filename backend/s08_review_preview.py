"""Offline visual check of the candidate editor. No API, database or provider."""
import streamlit as st

from demo.ai_review import review_inputs, describe
from s08_review_demo import suggestions

st.title("Candidate review practice")
st.info("Synthetic C08 copy. Nothing here is saved. The approved extraction stays locked.")
payload = suggestions().model_dump(mode="json")
items, invalid = review_inputs(payload, "practice", 1)
if len(items) == 3 and not invalid:
    st.table([{"Record": item["collection"], "Decision": item["decision"],
               "Changes": describe(item.get("corrected_data", {}))} for item in items])
    if ([item["decision"] for item in items] == ["REJECT", "EDIT", "ACCEPT"]
            and items[1]["corrected_data"] == {"publication_year": 2024}):
        st.success("Practice complete. PhD excluded, publication corrected to 2024, Greek course accepted.")
    else:
        st.warning("Check the decisions against the excerpts.")
