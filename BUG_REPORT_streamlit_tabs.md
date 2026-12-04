# Bug: `st.tabs()` silently reverts the active tab after being programmatically re-selected a second time

## Environment

- Streamlit 1.58.0
- Python 3.12
- Windows 11
- Reproduced in both the full application and in a ~40-line isolated script (below)

## Summary

`st.tabs(labels, key=<K>, on_change=<"rerun" | callable>)` supports programmatic tab control by
writing the target label to `st.session_state[<K>]` from a button's `on_click` callback — this is
Streamlit's own documented pattern. It works correctly the **first** time a given tab is selected
this way. If that same tab is later selected programmatically a **second, non-consecutive** time
(i.e. it was active, the user navigated away to a different tab, then it was set active again via
`st.session_state[<K>] = ...`), the widget silently reverts to a different tab on the very next
unrelated widget interaction — no exception, no console error, no warning. This is 100%
reproducible in isolation.

## Minimal reproduction

```python
import streamlit as st

TAB_LABELS = {"Job Search": "Job Search", "Smart Apply": "Smart Apply"}

if st.session_state.get("active_main_tab") not in TAB_LABELS.values():
    st.session_state["active_main_tab"] = TAB_LABELS["Job Search"]

job_tab, smart_tab = st.tabs(
    [TAB_LABELS["Job Search"], TAB_LABELS["Smart Apply"]],
    key="active_main_tab",
    on_change="rerun",   # reproduces identically with a callable on_change too
)

with job_tab:
    st.write("### Job Search body")

    def _open_smart_apply():
        st.session_state["smart_apply_job"] = {"title": "Test Job", "job_id": "abc"}
        st.session_state["active_main_tab"] = TAB_LABELS["Smart Apply"]

    st.button("Smart Apply", key="v8_smart_abc", on_click=_open_smart_apply)

with smart_tab:
    st.write("### Smart Apply body")
    selected_job = st.session_state.get("smart_apply_job")
    if selected_job:
        st.write(f"#### {selected_job.get('title','')}")
        if st.button("Build package", type="primary"):
            st.session_state["package"] = "BUILT: " + selected_job.get("title", "")
        pkg = st.session_state.get("package")
        if pkg:
            st.write(pkg)
```

## Steps to reproduce

1. Click **Smart Apply** (in `job_tab`). → Correctly navigates to `smart_tab`.
2. Click **Build package** (in `smart_tab`). → Works, shows `BUILT: Test Job`.
3. Click the **Job Search** tab directly (native tab click). → Correctly shows `job_tab`.
4. Click **Smart Apply** again (same job). → Correctly navigates to `smart_tab` again.
5. Click **Build package** again. → **Bug**: the page reverts to `job_tab` instead of running
   the button's own code. `package` is never set. No exception is raised anywhere (confirmed via
   wrapping the button handler in `try/except` + `st.exception()`, and via the terminal running
   `streamlit run app.py`).

Reproduced 3/3 consecutive attempts with this exact sequence.

## What has been ruled out

Each of the following was tested as an independent variable and did **not** change the outcome:

- **Widget keys on the inner button** (`Build package`): reproduces with an explicit key, no key
  at all, and a fresh/never-reused key generated on every render.
- **Widget key on the navigation button** (`Smart Apply`): reproduces with a stable key and with a
  fresh key generated on every render (so it's never reused across the two navigations).
- **`on_change` value on `st.tabs`**: reproduces identically with the string `"rerun"` and with a
  plain callable (Streamlit's own documented pattern for programmatic tab control).
- **Session staleness**: ruled out by fully restarting the Python process (`streamlit run app.py`)
  between tests — each run starts with empty `st.session_state`, so there is no carried-over value
  from a previous run/version of the code.
- **Uncaught exceptions**: ruled out by wrapping the failing button's logic in `try/except` with
  `st.exception(e)` — nothing is ever raised. The terminal running the Streamlit server shows no
  traceback either.
- **Slow computation / double-click race**: the real function being called in the full app
  completes in ~3ms; a `st.spinner` was added regardless and did not change the outcome.
- **Application complexity**: reproduces in the ~40-line minimal script above, with no relation to
  the rest of the real app's code.

## Observation

- Selecting a tab via a **direct user click on the tab element itself** has been reliable in every
  test performed (dozens of manual and scripted clicks).
- Only **programmatic** selection (writing to `st.session_state[<K>]` from a different widget's
  callback) exhibits the bug, and only starting from the *second* time a given tab is
  programmatically re-selected after having been away from it.

This points at a state-reconciliation issue inside `st.tabs`'s own implementation (it wraps a
baseweb `Tabs` component) between the frontend's displayed selection and the value Streamlit's
Python runtime believes is current — specifically triggered by repeated out-of-band
(session-state-driven) changes rather than direct interaction with the widget.

## Workaround adopted

Programmatic tab-switching was dropped for this UX flow. Clicking "Smart Apply" now sets the
target job in session state and shows an inline confirmation asking the user to open the Smart
Apply tab themselves, since direct clicks on the tab bar have shown no failures in any test.
