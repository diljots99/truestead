# Security policy

Truestead stores a household's complete financial life, so security reports are taken seriously and
handled privately.

## Supported versions

Truestead is pre-alpha and has no releases yet. Security fixes are made on `main`. Once releases begin,
this table will list the supported versions.

| Version | Supported |
|---|---|
| `main` | ✅ |

## Reporting a vulnerability

**Please do not open a public issue, discussion or pull request for a security problem.**

Report it privately through GitHub:
**Security → Advisories → Report a vulnerability** on this repository
([private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)).

Please include:

- what the problem is and where (file, endpoint or spec);
- steps to reproduce, or a proof of concept using **made-up data only**;
- the impact you expect (for example, one household reading another's data);
- any suggested fix.

## What to expect

| Step | Target |
|---|---|
| Acknowledgement | within 3 working days |
| Initial assessment | within 7 working days |
| Fix or mitigation plan | depends on severity; critical issues are prioritised over all other work |
| Public advisory | after a fix is available, crediting you unless you prefer otherwise |

## Scope

In scope: anything in this repository, including specs and design documents. A design flaw found in a
spec is a valuable report.

Especially interesting:

- cross-household or cross-member data access;
- ways to alter posted ledger entries or the audit log;
- authentication, session or CSRF weaknesses;
- leaks of personal or financial data through logs, errors, files or AI features.

Out of scope: social engineering, denial of service against someone else's deployment, and issues in
third-party dependencies that are already publicly known (please report those upstream).

## Your data

Never send real financial documents or personal data with a report. If you accidentally included
some, tell us and it will be deleted.
