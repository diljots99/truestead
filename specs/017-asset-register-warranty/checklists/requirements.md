# Specification Quality Checklist: Asset Register & Warranty Manager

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

- Validation pass 1 (2026-11-28): all items pass. Worked examples checked (₹38,400 depreciation
  estimate; ₹80,55,000 property cost; ₹40,000 disposal gain).
- Cross-spec fix: F19 (`specs/006-credit-cards`) US3 scenario 1 and FR-012 said an EMI-converted
  purchase "remains a single expense". That contradicts the constitution rule that asset purchases are
  not expenses once registered here. Both lines now say the purchase is counted once, as an expense or as
  an asset if registered in F15.
- No clarification markers were needed. Defaults worth confirming in `/speckit-clarify`:
  - ₹10,000 capitalisation/suggestion threshold; the owner decides what is capitalised.
  - Default depreciation rates (electronics 20%, appliances 15%, furniture 10%, vehicles 15%, reducing
    balance); property never depreciated automatically.
  - Extended warranties and AMCs count as spending.
  - Reminder lead times: warranty 30 days, AMC 15 days, vehicle documents 15 days.
