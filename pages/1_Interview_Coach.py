from __future__ import annotations
import streamlit as st
from tracker.job_tracker import tracker_dataframe_records

st.set_page_config(page_title="Interview Coach", page_icon="🎤", layout="wide")
st.title("🎤 Interview Coach")
st.caption("Prepare for the first recruiter call, technical interview, and behavioral interview.")

jobs=[r for r in tracker_dataframe_records() if r.get("status")=="Interview"]
if not jobs:
    st.info("No jobs have Interview status yet. Change a job to Interview on the main dashboard, then return here.")
    st.page_link("app.py", label="← Return to Job Dashboard")
    st.stop()

options={f"{j.get('company','')} — {j.get('title','')} — {j.get('location','')}":j for j in jobs}
selected=st.selectbox("Choose an interview", list(options))
job=options[selected]
company=str(job.get("company","") or "")
title=str(job.get("title","") or "")
text=f"{title} {job.get('description','')} {job.get('matched_keywords','')}".lower()

st.subheader(f"{title} — {company}")
if job.get("apply_link"):
    st.link_button("Open job posting", job["apply_link"])

t1,t2,t3,t4=st.tabs(["First Call","Technical Interview","Behavioral Interview","Questions & Follow-up"])
with t1:
    st.markdown("### Recruiter / first-call preparation")
    for q in ["Tell me about yourself.","Why are you interested in this role?","Why this company?","Why did you leave your most recent position?","What have you been doing during your employment gap?","What compensation range are you considering?","When can you start?"]:
        st.markdown(f"- {q}")
    st.text_area("Draft your 60-second introduction", height=180)
with t2:
    st.markdown("### Technical preparation")
    questions=["Walk me through a difficult silicon or test issue you debugged.","How do you separate design, pattern, tester, process, and handling causes?","Describe an automation or data-analysis project that improved engineering decisions.","How do you balance yield, quality, test time, and cost?","How do you communicate root cause to cross-functional teams?"]
    if any(k in text for k in ["dft","scan","atpg"]):
        questions += ["Explain scan compression and its tradeoffs.","How would you debug an ATPG pattern failure at wafer sort?"]
    if "yield" in text:
        questions.append("Yield drops by 5%. What is your investigation plan?")
    if "reliability" in text:
        questions.append("How would you respond to failures during qualification?")
    for i,q in enumerate(questions,1): st.markdown(f"{i}. {q}")
with t3:
    st.markdown("### Behavioral interview")
    for i,q in enumerate(["Tell me about a time you solved an ambiguous technical problem.","Describe a disagreement with a cross-functional partner.","Tell me about a failed approach and what you learned.","Describe a time you improved quality, yield, test time, or cost.","Tell me about a time you had competing deadlines."],1): st.markdown(f"{i}. {q}")
    st.text_area("Situation",height=90); st.text_area("Task",height=90); st.text_area("Action",height=120); st.text_area("Result",height=90)
with t4:
    st.markdown("### Questions to ask")
    for q in ["What would success look like in the first six months?","What are the hardest technical problems this team is solving?","How does this role work with design, DFT, manufacturing, reliability, and test teams?","What are the next interview stages?"]:
        st.markdown(f"- {q}")
    draft=f"Subject: Thank you — {title}\n\nDear [Interviewer Name],\n\nThank you for speaking with me about the {title} opportunity at {company}. I appreciated learning more about the team and the role. Our discussion reinforced my interest in the position.\n\nBest regards,\nNahid Saberi"
    st.text_area("Follow-up email draft", value=draft, height=250)
st.page_link("app.py", label="← Return to Job Dashboard")
