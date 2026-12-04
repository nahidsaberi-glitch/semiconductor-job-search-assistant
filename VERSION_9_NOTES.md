# Version 9.0 — Green UI and résumé role suggestions

## Fixed
- Removed automatic restoration/display of old search results. Jobs stay hidden until **Search Jobs** is clicked.
- Clicking a job title stores the complete selected job and immediately reruns the page so the details panel populates reliably.
- Added résumé upload to Job Search with a clear next step.
- Added **Suggest Job Titles & Keywords** after a successful résumé upload.
- Added user-controlled résumé suggestions and **Add Selected to Role Categories**.
- Kept the search box unchanged; résumé suggestions affect only approved Role Categories.
- More Filters continues to use square checkboxes rather than chip/multiselect controls.

## Colour system
- Primary: `#184E3B`
- Hover: `#0D4632`
- Soft green: `#EDF7F2`
- Streamlit theme primary colour is now green, including tabs, checkboxes, focus states, and primary buttons.
- Red is reserved only for genuine error messages.

## Search principle
- Search remains deterministic.
- Résumé analysis is advisory only and does not rank, reorder, or silently modify results.
