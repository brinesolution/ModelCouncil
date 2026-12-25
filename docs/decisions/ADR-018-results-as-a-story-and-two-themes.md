# ADR-018: Results as a Story, a Map of Everybody, and Two Themes

**Date:** 2026-12-25
**Status:** Accepted, implemented locally
**Replaces:** ADR-005, except for its choice to draw charts without a library

## Context

The six-chart dashboard of ADR-005 showed averages such as mean opinion and topic pressure. It did not answer what a person with a product wants to know: how many would buy, who, why, and what would change it. Its network view drew 80 people out of up to 5,000. The launch market in ADR-016 and the what-if and price tests in ADR-017 had no place in it.

## Decision

1. **The results page answers questions in order.** It opens with who would buy, who bought and who has heard of it, each with a range. Then come the launch map, what would change the result, price, who, why, how it spread, conversations, and numbers for a market size the reader enters. Technical details are at the bottom.
2. **The map shows everybody.** Every person is one dot on a canvas, also at 5,000 people. The launch plays by day, and people can be regrouped. Selecting one shows that person's story.
3. **Colour follows what happened to a person.** Not heard, heard and bought keep the same colours on the map and in the charts. The map keeps a dark screen in both themes.
4. **There is a light and a dark theme.** The page follows the system until the reader chooses, and the choice is kept in the browser. A script in the page head sets the theme before anything is drawn.
5. **Charts stay without a dependency.** They are SVG and Canvas 2D in `frontend/features/`.
6. **Runs are kept in the browser.** The newest 30 are stored there, and up to three can be compared. Nothing is stored on the server.
7. **The Simulate page uses plain words.** The model choice comes first. The engine's own settings are under **Fine tuning**.

## Consequences

- The browser receives everybody in the run as compact lists (`people` in the response), not a sample.
- Days inside a round are spread out for display. The engine records rounds, not days.
- Saved runs do not follow a person to another browser. That needs the persistence described in ADR-006.
- The old dashboard components were removed. The API still sends the figures they used.
