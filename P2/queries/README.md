# Query contracts

Identifiers are local strings in typed columns. Distances use strict thresholds before rounding. All listing candidates are in Lisboa. Budget means an available offer for 15–16 January 2027, as seen at the end of 13 November 2026 UTC, up to EUR 150 including cleaning. Recent means published from 1 January 2025. Nearby means under 400 m unless specified.

| ID | Owner | One result represents |
|---|---|---|
| Q01 | Gonçalo | A restaurant near the selected listing, ordered by distance and ID |
| Q02 | Gonçalo | A nearby cultural record including both telephone representations |
| Q03 | Tiago | A budget listing for four and a nearby restaurant |
| Q04 | Tiago | A budget listing for two and a nearby Santa Maria Maior monument |
| Q05 | Gonçalo | A budget listing with nearby Portuguese dining, counts, mean and minimum distance |
| Q06 | Gonçalo | A neighbourhood with budget listing count, mean total and distinct nearby restaurants, including zero |
| Q07 | Tiago | A restaurant with nearby listings and September 2026 visits and attendances, including zero |
| Q08 | Tiago | A representative, Lisbon month, cultural destination and nearby flat, given a dining visit that month |
| Q09 | Gonçalo | Pearson correlation between the share of recent texts mentioning food, breakfast or restaurant and nearby mean rating, among listings within 500 m of culture |
| Q10 | Tiago | An available Wi-Fi stay for three up to EUR 180, two quiet or peaceful mentions, nearest contactable cultural record and two or more Portuguese venues rated at least 4.2, both kinds within 350 m |
| Q11 | Gonçalo | An available stay, latest quiet excerpt, nearest cultural record and nearby restaurants rated at least 4 |
| Q12 | Tiago | A September or October 2026 event for a representative with both fulfilled dining attendance and a cultural visit. Cultural rows retain the nearest budget listing with recent feedback if one exists |

Q01–04 select pairs. Q05–08 group and deduplicate. Q09–12 combine all sources. Each SQL file gives the exact output fields and order. The corresponding tests in tests/test_queries.py state expected examples. A Q12 suggestion is for a future stay. Phone matches cannot establish attendance.
