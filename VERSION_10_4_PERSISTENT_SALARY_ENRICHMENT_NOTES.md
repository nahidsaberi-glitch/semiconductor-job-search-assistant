# v10.4 Persistent Salary Enrichment

Salary-only correction based on the latest salary/smart-window working build.

- Keeps structured salary data when supplied by the source.
- When a selected job has no salary, fetches its full job-detail page once.
- Reads JSON-LD `baseSalary` when available.
- Also parses visible full-page text, including decimal annual ranges, hourly ranges, USD ranges, and level-specific ranges.
- Saves successful salary enrichment in a 30-day persistent cache keyed by job URL.
- Updates the selected Smart Match card and the saved results table without rerunning the search.
- Cache schema is versioned so stale prior `Not listed` results are recalculated.

No location, UI, ranking, navigation, tracker, Smart Apply, or provider-search logic was changed.
