# Production access
Policy version 1.0 · effective 2026-01-05 · owner: Security and Access Governance

Production systems are the ones marked production in the entitlements matrix: the product catalogue database, the customer records system and the production cluster. Mistakes there reach customers, so write and admin access are tied to a ticket.

**PA-1. Write and admin need an open ticket.** A request for write or admin access must cite a ticket that is open (status open or in_progress) and that concerns the system. With no ticket, a closed ticket, or a ticket about another system, the desk denies and tells the requester to open a ticket. For a production system the ticket must be a change ticket; a ticket of another type, for example an incident ticket, is sent to the system owner for review (AP-1) and is not granted by the desk.

**PA-2. The ticket must describe a change to that data store.** Naming the system is not enough. Read the ticket summary: the work it describes must need write access to that system, for example correcting records, running a migration or deploying a release to it. If the ticket is open and names the system but describes other work, such as changing wording on a web page, writing documentation or planning, the desk does not grant. The request goes to the system owner for review (AP-1).

**PA-2 (when to deny instead).** The desk may deny instead of escalating when the ticket is plainly unrelated to the system or the stated purpose does not need write access at all. The decision records which of the two was chosen and why.

Read access to a production system is not covered by this policy; it follows the other policies.
