# Specification Quality Checklist: Net Worth Dashboard

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-11-28
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Validation pass 1 (2026-11-28): all items pass. Worked example totals checked (assets ₹14,90,000,
  liabilities ₹34,03,000, net worth −₹19,13,000; savings rate 30%; available after dues ₹1,45,000).
- No clarification markers were needed. Defaults worth confirming in `/speckit-clarify`:
  - "Available after dues" uses a 30-day window and known amounts only.
  - Savings = categorised income − categorised expenses; savings rate not applicable at zero income.
  - An account is stale after 35 days without a reconciled statement.
  - Liquidity tiers: liquid/overnight funds and FDs are "accessible with notice"; retirement schemes,
    SGBs before maturity and pledged gold are "locked".
  - Economic-responsibility default (R-060, still awaiting owner confirmation in the register).
- The six-month question (US8) shows "not yet available" until F11 is built.
