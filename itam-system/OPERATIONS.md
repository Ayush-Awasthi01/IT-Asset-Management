# AssetOps operations release

This release runs from the itam-system directory. PostgreSQL stores operational records. The Windows preview serves Flask on Waitress behind a temporary Cloudflare Tunnel. No paid API or external AI account is needed. The previous URL cannot be reserved. Avoid real employee data until identity, isolation, logging and continuity requirements are validated.

## Getting started

1. Sign in as an administrator and change the bootstrap password. Under Security center, confirm your password, scan the authenticator QR and verify a current code. Back up the authenticator securely. Setup expires after ten minutes and sign-in challenges after three. Wait for a new code after enrollment. No email reset bypass is provided.
2. In Locations create the company, units, locations and departments. Add employees and assets. Upload JPEG or PNG equipment photos and record policy details on the asset page.
3. Create a user with the Employee role. In My equipment link the account to its employee record. A link update replaces previous employee and provider links, requires the administrator password and invalidates existing sign-in credentials. Employee accounts can acknowledge personal assignments and open personal tickets. The other built-in roles keep their existing wider access.
4. Create a second trusted IT operator. Submit vendor quotations, quantity, price and delivery date in Purchases & approvals. A different operator accepts or rejects each request. Receiving an order records the invoice reference and delivery date. Register actual serialized assets separately. No payments are issued.
5. Set require_approval to true in Settings to require the approval queue for direct assignments, transfers and disposal. This mode also blocks asset workbook imports, direct API asset deletion and bulk employee moves with equipment. Default is off for compatibility and single-admin setup. Only asset managers can decide proposals. Managers limited to one unit cannot approve. Procurement requests always require a second operator.
6. Register software licenses, then allocate, release or renew seats. Register unit networks as CIDR and optional DHCP start/end pairs. These values document inventory and do not configure live networks. Use IP assignments for duplicates.
7. Start a physical count by unit. The camera runs only after user activation on browsers supporting BarcodeDetector. Verify the decoded tag and submit. Manual entry works without camera access. Missing and unexpected records can be reconciled with notes. Closing a count freezes observations.
8. Helpdesk uses UTC elapsed resolution targets of 4, 12, 48 or 96 hours. The assigned technician or Super Admin resolves a ticket. Activity alerts appear in the notification center. The unread count refreshes once per minute.
9. Costs & replacements assumes a single currency, five-year straight-line depreciation and original price for replacement estimates. A 90-day repair projection is a historical rate extrapolation, not a validated failure probability. Missing dates and costs reduce coverage. Floor and seating displays grouped links based on recorded locations, not architectural plans.
10. Set company_brand to customize the header and PDF report titles. Drag dashboard summary cards to reorder them. Theme and order preferences persist in the browser. Ctrl+K focuses global search on supported layouts.

## Deployment

Install requirements.txt on Python 3.12+ and use flask --app run db upgrade under the schema owner. Revision d540_ops adds fourteen ops tables. For an existing installation create an Employee role with no grants if absent. Fresh production bootstrap provisions it. Runtime needs SELECT and INSERT on the new tables and sequence usage. Grant UPDATE except on ops_seal, ops_reminder and ops_receipt. DELETE is required on ops_installation and ops_segment. Keep runtime separate from the owner. On this PC use .venv-next, instance/migration.env for migrations only and instance/preview.env for preview.py.

Use a separate Fernet key for MFA_ENCRYPTION_KEY, an independent random AUDIT_SIGNING_KEY and a long random SECRET_KEY. Secure these outside version control. Changing the factor or audit key without a migration makes stored factors or signatures unusable. Session inactivity is controlled by SESSION_MINUTES and the password change minimum by PASSWORD_MIN. Session hard caps are four hours normally or eight for extended sessions. Use flask --app run verify-audit to check signed entries. Individual signatures detect edits but cannot prove completeness against a database owner deleting records.

Optional Google and Microsoft OIDC require an HTTPS PUBLIC_ORIGIN, provider client ID and secret, and the Entra tenant ID where relevant. Register /ops/callback/google or /ops/callback/entra on that origin. Explicitly link a verified provider subject to a local account. Never link by unverified email. Disabled until configured. Prefer a stable hostname before enabling.

LOCAL_ASSISTANT=1 uses the installed llama3:latest model at loopback port 11434. Only the question and classification instructions reach the model. Results come from authorized ORM queries. The model cannot issue SQL, fetch URLs or change records. Keyword fallback handles unavailable inference and busy periods. Keep personal data out of questions.

ENABLE_ALERTS=1 starts an hourly in-process monitor in preview.py. For other deployments run flask --app run alerts hourly from one scheduler. Alerts cover warranties, insurance, licenses, overdue returns, repairs, duplicate IPs and SLA breaches. They are in-app only. No external email was sent.

## Recovery

Use python scripts/backup.py with the preview schema-owner file and a separate Fernet BACKUP_KEY in instance/backup.env. Set PG_BIN if PostgreSQL 18 is installed elsewhere. Encrypted archives stay under instance/backups. The script uses memory proportional to database size and is intended for small local deployments. Run python scripts/backup.py --restore PATH_TO_ARCHIVE to create a new recovery database. Verify counts and application behavior before any cutover. Reapply runtime grants. The script never replaces the active database. Store encrypted off-host copies with separate key escrow and schedule recurring backup jobs before business use. No recurring system task was installed.

## Release validation

The local regression suite passed 67 tests with two warnings. PostgreSQL upgrade, schema comparison, CSRF sign-in, ticket and license writes, ten module pages and rollback passed on a disposable database. The pre-upgrade encrypted backup restored into a new database with matching counts across 24 tables. The local model returned the correct warranty topic for a sample question. Public HTTPS checks confirmed health, login, static assets and protected redirects. Device camera behavior, multi-provider SSO, browser appearance across devices, load, concurrency at scale, SMTP, remote CI and uptime were not certified. See SECURITY-REVIEW.md for residual risks.

## Cloud deployment

Use release/assetops, root itam-system, a free Python web service and a dedicated Neon PostgreSQL database. Disable auto-deploy and review changes before each release. Build with pip install -r requirements.txt and start with gunicorn --workers 1 --threads 3 --timeout 90 --bind 0.0.0.0:$PORT cloud:app. Check /live for process health. Use /health via Cloudflare to check database availability.

Set FLASK_ENV=production and PUBLIC_ORIGIN to the canonical HTTPS Worker URL. Use environment secrets for DATABASE_URL (restricted role only), MFA_ENCRYPTION_KEY, AUDIT_SIGNING_KEY, SECRET_KEY and EDGE_SECRET. Retain the original MFA and audit keys with the migrated data. Never put owner credentials on Render. Keep encrypted key escrow outside the repository.

Run node edge/test.mjs before publishing. In edge, use wrangler secret put EDGE_SECRET and wrangler deploy --var ORIGIN:https://YOUR-SERVICE.onrender.com. Validate HTTPS login, database health, cookie attributes, protected redirects and direct origin denial. The Worker schedules in-app reminders every six hours UTC. Check invocation logs after rollout. Provider quotas and cold starts can interrupt requests. Local preview changes after migration are separate from cloud data.

To isolate the service, deploy the Worker without ORIGIN. Restore a prior compatible Render build and Worker version together. For incompatible schema changes restore a verified backup to a separate database and compare counts before switching. Never downgrade the live database in place.
