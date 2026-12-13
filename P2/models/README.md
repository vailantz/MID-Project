# Logical and physical contracts

See figures 1 and 2 and Appendix A in the report. global.sql is the executable logical schema. Source tables are transient projections. All primary keys are scoped to the named relation. The only cross-domain references are explicit listing keys, cultural site keys and calculated proximity. The booking check uses local records directly.

| Source | P1 definition relative to the repository root | Projection |
|---|---|---|
| A1 | z_Code/database/reviews.json and people.json | feedback.json and src/verification.py |
| A2 | z_Code/database/*validator.json and z_Code/scripts/stays.py for the event ledger | src/sources.py listings, labels.json and src/verification.py |
| B1 | Dev/postgresql/01_schema.sql | dining.sql and visits.sql, JSON arrays in global column order |
| B2 | Dev/xml_basex/catalogue.xsd | sites.xq and the institutional phone rule |

The generated A demo contains just the fields read by P2 and uses the P1 review mappings and calendar code. The reduced MongoDB fixture intentionally omits the P1 validators and unrelated fields. It is isolated from operational P1 stores. Feedback is grouped at listing grain. Person, stay and review detail are available on demand through verify. It resolves a listing and reservation inside one calendar and compares document histories without returning document numbers. A credential match identifies the same synthetic account under P1 uniqueness assumptions. An expired identifier can supply historical evidence. This operation does not certify current legal identity.
