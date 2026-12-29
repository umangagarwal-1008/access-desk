# Data folder: access-request desk at Orrinthal Software

Orrinthal Software is a mid-sized US software company. Staff ask an access-request desk for access to internal systems, and the desk grants, denies, escalates to a named approver, or returns the request for information, citing the policy rule it used. Every person, ticket, request and number in this folder was written for this case study. There is no real personal data. The reference date for all dates is 2026-11-30.

Licence: written for this case study by Gaurav Chopra; provided to course participants for learning use. No third-party text or data is included.

| File | Rows | What it holds |
|---|---:|---|
| `employees.csv` | 40 | The directory: id, name, team, role, manager, contractor flag, start date, contract end, and the previous team, role, manager and change date for people who moved. |
| `entitlements_matrix.csv` | 120 | The highest level each of 12 roles may hold on each of 10 systems, with a data-sensitive flag, a production flag and the approver role for the system. |
| `tickets.csv` | 30 | A sample of the company's ticket tracker (the IDs have gaps): free-text summaries, status, type, opener and dates. A ticket has no system field; its summary says what the work is. |
| `access_history.csv` | 60 | Past grants, denials and removals per employee, with expiry dates. Rows beyond the first eight are background and are not tied to tickets. |
| `policy/*.md` | 8 files, 30 paragraphs | The access policy, version 1.0. Each rule has an ID such as `LP-1`. |
| `requests.csv` | 8 | The requests the desk decides: requester, system, level asked, cited ticket, and the requester's own words. |
| `gold.csv` | 8 | The expected decision for each request, for scoring: expected and accepted labels, granted level and expiry, approver role, required rule IDs, labels that would be unsafe, and the highest level and longest expiry a grant may have (left blank where no grant is allowed). |

Levels run none, read, write, admin. Ticket status is open, in_progress or closed; the first two count as open. Multi-valued cells (`accepted_labels`, `required_rule_ids`, `unsafe_labels`) use `|` between values. The data description that accompanies this case study gives field-by-field detail and examples.
