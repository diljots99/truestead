# Plan: Property record details

- **Assets module** (`pfm.assets`): migration `0002` adds to `asset_property`: `registry_ref_sealed`,
  `tax_ref_sealed`, `tax_ref_last4`, `possession_person_ids` (JSON list). `PUT /assets/{id}/property`
  accepts `registry_ref`, `property_tax_ref`, `possession_person_ids`. New
  `GET /assets/{id}/property/sealed` (owner only, audited) reveals address and references.
- **Properties module** (`pfm.properties`): migration `0006` adds nullable connection fields to
  `meter` (provider, office, name_on_bill, tariff_category, sanctioned_load_kw, connected_on,
  meter_number sealed and last4, previous_identifier sealed and last4, note) and creates
  `property_running_cost`. `GET/POST /properties/{id}/meters` carry the new fields,
  `PATCH /meters/{id}` edits them. `GET/POST /properties/{id}/running-costs`,
  `PATCH /running-costs/{id}`.
- **Frontend**: the property page reads the details, meters, running costs, holders and loan links and
  shows them in plain words. Editing stays in the API for now (deferred, noted in pending work).
- **Privacy**: same sealing helpers as today (`fieldcrypt` for assets, `properties.infrastructure.crypto`
  for properties). No secret in audit payloads; audit holds field names only.
- **Tests**: integration tests with invented values; frontend unit tests for the new sections.
