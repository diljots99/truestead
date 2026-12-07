# Truestead documentation

Start here to find your way around the project.

## Understand the product

| Document | Read it when you want to… |
|---|---|
| [Project README](../README.md) | get the overview in five minutes |
| [Handoff](handoff.md) | pick the work up: current status, work in flight, open questions, how to continue |
| [Roadmap](roadmap.md) | know what is built, what is next and why in that order |
| [Pending work](pending-work.md) | see the tasks deferred for lack of a running stack, live services, tooling or people |
| [Feature catalogue](requirements/feature-catalogue.md) | see every feature and the owner's requirements behind it |
| [Requirements register](requirements/requirements-register.md) | trace a feature back to the owner's original words |

## Understand the design

| Document | Read it when you want to… |
|---|---|
| [Brand guidelines](brand/brand-guidelines.md) · [visual preview](brand/brand-guidelines.html) | see the voice, logo, colours, type and components |
| [Constitution](../.specify/memory/constitution.md) | know the rules no feature may break (money, evidence, privacy, testing) |
| [Architecture](architecture.md) | understand modules, data flow, ledger invariants and security |
| [Feature specs](../specs/) | read what a feature must do, one folder per feature |
| F01 [plan](../specs/001-ledger-core/plan.md) · [research](../specs/001-ledger-core/research.md) · [data model](../specs/001-ledger-core/data-model.md) · [API](../specs/001-ledger-core/contracts/openapi.yaml) | see how the first feature will be built |

## Work on the project

| Document | Read it when you want to… |
|---|---|
| [Contributing](../CONTRIBUTING.md) | propose a change, add a bank parser or fix a spec |
| [Building with AI](building-with-ai.md) | use the same AI-assisted workflow the project is built with |
| [Local development](local-development.md) | set up `.env` files and run the backend and frontend on your machine |
| [F01 quickstart](../specs/001-ledger-core/quickstart.md) | set up a development environment and run the validation scenarios |
| [Security policy](../SECURITY.md) | report a vulnerability privately |

## What every spec folder contains

```text
specs/NNN-feature-name/
├── spec.md                 What and why: user stories, requirements, success criteria, clarifications
├── checklists/
│   └── requirements.md     Spec quality checklist
├── plan.md                 How: technical context, constitution check, threat assessment, structure   (once planned)
├── research.md             Decisions with rationale and rejected alternatives                         (once planned)
├── data-model.md           Tables, fields, rules and state transitions                                (once planned)
├── contracts/openapi.yaml  The API contract, written before any code                                  (once planned)
├── quickstart.md           Setup and end-to-end validation scenarios                                  (once planned)
└── tasks.md                Ordered, test-first tasks traced to requirements                           (once tasked)
```

## Conventions

- **Money** is always shown with its currency and exact decimals, for example ₹1,234.50. INR is held
  to the paisa.
- **Feature numbers** (F01–F22) are stable product identifiers from the feature catalogue. Spec
  folder numbers (001–021) only record the order specs were written.
- **Requirement IDs**: `R-NNN` (owner requirement), `FR-NNN` (functional requirement in a spec),
  `SC-NNN` (measurable success criterion), `T-NNN` (task).
- **Fact status** on every entry: *Verified* (proven by evidence), *Derived* (computed from verified
  facts), *Inferred* (entered or guessed, counted in full until confirmed), *Unknown*.
