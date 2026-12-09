# Feature Specification: Property record details

**Feature Branch**: `feat/025-property-record-details`
**Status**: Draft
**Builds on**: 017 Asset register (property details), 019 Property management (meters, units)

## Why

The owner keeps one note per property in a personal vault. Loading those notes showed what the
property record cannot hold yet. This feature adds only what the vault actually records, nothing
more. Real values are never part of this repository; tests use invented data.

## What the vault keeps that the app cannot hold today

| Vault detail | Today | This feature |
|---|---|---|
| Registry, khasra or survey reference | no place | sealed field on the property details |
| Property tax reference (last four digits) | no place | sealed field plus last four digits |
| Who is in possession (lives or works there) | no place | list of people on the property details |
| Full address, read back by the owner | write only | owner-only reveal, audited |
| Electricity connection: provider and office, name on the bill, tariff category, sanctioned load, connected on, meter number, old account id, note | account number only | extra fields on the meter |
| Running costs: society maintenance, internet (provider, reference, monthly amount, who pays) | no place | a small running-costs list per property |

Out of scope, listed for the owner: bill PDFs and other documents (upload only after the owner agrees),
tenants (the vault says "to add"), latest-bill snapshots (the bills feature owns those), and
identity numbers of people (the household member record has no field for them).

## User stories

1. **As the owner, I record where a property stands in law and who has it.** I add the registry
   reference, the property tax reference and the people in possession. I can read my own address and
   references back; nobody else can.
2. **As the owner, I keep the electricity connection details with the property.** Each connection
   keeps the account number (masked after saving), the provider and office, the name on the bill,
   the tariff category, the sanctioned load, the connection date, the meter number and the old
   account id.
3. **As the owner, I list what the property costs to keep.** Society maintenance and internet, with
   provider, reference, monthly amount (or unknown) and who pays (me, the tenant, or not known yet).
4. **I see all of this on the property page.**

## Requirements

- FR-1: Every new column is nullable or has a default, so existing rows and clients keep working.
- FR-2: Registry reference, property tax reference, meter number, old account id and a running cost's
  reference are encrypted at rest with the existing field encryption. Responses show the last four
  digits only. The reveal endpoint returns the address, registry reference and tax reference to the
  owner only and writes an audit record for each reveal.
- FR-3: Possession lists people of the household record; an unknown person id is refused.
- FR-4: Only the owner may change any of these. Members may read the masked forms.
- FR-5: Running costs allow a monthly amount of "unknown"; it is never shown as zero.
- FR-6: Money is a decimal string; no floats.
- FR-7: The property page shows the new details in plain words, with "Not recorded" for anything empty.

## Success criteria

- SC-1: Every field in the table above can be written and read back through the API.
- SC-2: A secret value never appears in a list response, a log line or an audit record.
- SC-3: 100 percent line and branch coverage on the changed code.
