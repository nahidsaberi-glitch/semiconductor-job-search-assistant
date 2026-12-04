# Version 9.2 — Search Advisor and Transparent Keyword Ranking

## Résumé advisor
- Suggestions appear immediately after résumé upload.
- Role categories remain selectable and persistent.
- Career levels are now suggested from explicit résumé evidence and remain user-controlled.
- Search keywords are now selectable with square checkboxes.
- Possible job titles are reference-only; they are not another selection layer.
- One button applies the approved role categories, career levels, and keywords.

## Search and ranking
- The résumé itself never ranks jobs.
- Only keywords explicitly approved by the user affect ranking.
- Approved keywords are also submitted as explicit provider search queries.
- Ranking is deterministic and transparent:
  - title keyword match = 3 points
  - description/other job-text match = 1 point
  - ties are resolved by posted date, then title
- The Job Details panel states which approved keywords matched.
- There is no AI similarity score, hidden résumé score, behavioural ranking, or learned ranking.

## Cleanup
- Removed the bundled stale last-search cache so the first page starts without old results.
