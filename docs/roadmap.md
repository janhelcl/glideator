# Glideator roadmap

Help pilots compare destinations and dates for a trip. A useful benchmark question is “Starting in Munich, which sites within 250 km have the strongest XC50 signal for the next three days?” Distances are straight-line distances. XC thresholds refer to points.

| Priority | Deliverable | Estimated effort |
| --- | --- | --- |
| P0 | Correct distance filtering and missing data in the trip planner | 1–2 days |
| P1 | Compare five sites on the web and in ChatGPT | 1 week |
| P1 | Backfill flight and weather data and evaluate XC predictions in parallel | 1–2 weeks |
| P2 | Find the best weekend or consecutive days within a flexible window | 1 week |
| P2 | Save trips and notify users when the preferred site or forecast changes | 1 week |
| P3 | Investigate model weaknesses revealed by evaluation | Open |

## P0 acceptance criteria

- Require a valid origin for a radius. Respect the selected home or current location on the web. Test missing coordinates, invalid ranges, and a valid radius in the API and ChatGPT tool.
- Prefer forecasts, then monthly history. Mark days with neither source as unavailable. Keep measured zeroes in the average, show coverage for partial trips and omit sites with no estimates before counting and paginating.
- Keep the arithmetic mean over available days for now. Compare alternatives against real trips before changing the ranking objective.

## Product milestones

Review weekly returning users, popular regions, repeat trip searches, tool errors and follow-up calls. Check how often browsing leads to favourites or notifications. Use these results to prioritise the next release and establish a baseline for repeat planning and site opens.

Share the comparison view between the website and ChatGPT. Show daily estimates, source, coverage, distance and a map. Then compare staying at one site with moving between sites and allow flexible dates. Saved trips should retain the selected filters and avoid duplicate notifications.

## XC evaluation

Finish the 2025–2026 flight and weather backfill. Verify coverage and reserve an untouched time period before using the data for development. Compare the frozen conventional MLP with the served ONNX model on identical inputs using the promotion gate on the ML experiment branch. Check calibration by site, season, XC threshold and forecast lead time. Measure how often the top nearby suggestions include the best observed site for the day.

Review the results before changing production or starting another architecture experiment. The Jev and shared pressure-level experiments did not improve the primary losses.
