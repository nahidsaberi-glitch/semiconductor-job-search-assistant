# v4.3 Real ATS Posting Update

Replace these files in your project:

- `career_connectors/workday.py`
- `career_connectors/direct_site.py`
- `resume/scorer.py`

What this update changes:

- Workday connector now fetches real Workday job postings with paging.
- Workday connector attempts to fetch job-detail JSON for better descriptions and apply links.
- Direct company career search links are still kept as fallbacks, but they are clearly labeled as links, not jobs.
- Direct search-link fallback rows are score-capped so they do not outrank real job postings.

After copying files:

1. Commit: `Add real Workday ATS fetching`
2. Push origin
3. Reboot Streamlit
4. Test with Intel, KLA, Applied Materials, Micron, Cadence, NVIDIA.
