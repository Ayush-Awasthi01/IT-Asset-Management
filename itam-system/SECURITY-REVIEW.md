# Operations security update · d540_ops

This update supersedes the older baseline below where controls changed. The new trust boundaries are local TOTP enrollment, optional OIDC providers, loopback model inference, browser camera access and the separate backup key. All code references below are relative to app/operations unless prefixed otherwise.

| # | Status | Evidence and remaining work |
|---|---|---|
|01|Fixed (retested)|High. app/security.py 45–99 gates authenticated sessions and the restricted employee portal. Anonymous redirects and employee denials tested.|
|02|Passed (verified)|desk.py 13–93 filters personal equipment and tickets. Tests cover cross-account tickets and disallowed device references. Review global operational access before introducing multiple companies.|
|03|Unverified|No external provider secrets were added. The local, ignored files require separate credential review.|
|04|Passed (verified)|desk.py 96–156 calculates purchase totals server-side from authorized internal quotations. Negative prices rejected. No checkout.|
|05|Passed (verified)|__init__.py 20–36 and models.py purchase constraints reject nonpositive quantities. No refunds.|
|06|Not Applicable|No payment processing or payment webhook.|
|07|Not Applicable|No coupons or rewards.|
|08|Pending|High. desk.py 96 onward blocks self-approval and repeat decisions. Direct workflows are still enabled unless require_approval is true. Configure after adding another operator.|
|09|Fixed (retested)|High. identity.py 59–163 encrypts factors, rejects repeated codes and bounds challenges. Enrollment is optional. Test organizational recovery before mandating MFA.|
|10|Passed (verified)|intelligence.py 72–126 constrains assistant output to predefined read-only queries with no tool execution. Local inference and fallback tested. Full adversarial testing remains unverified.|
|11|Pending|app/static/js/ops.js uses textContent and avoids dynamic HTML. Browser CSP verified. Physical browser and accessibility checks pending.|
|12|Passed (verified)|inventory.py 154–185 reuses image checks and authorizes downloads by asset. Photo upload and retrieval tested. No antivirus engine.|
|13|Pending|High. Keys stored outside Git under instance. Backup recovery verified. Off-host escrow and external CI/log review outstanding.|
|14|Passed (verified)|Bound ORM expressions used for workflow records. PostgreSQL schema comparison and transactional smoke tests passed.|
|15|Unverified|identity.py 174–191 delegates OIDC ID token handling to Authlib. No standalone bearer-token API. Live provider verification required.|
|16|Pending|intelligence.py 72 limits local inference concurrency and time. Report queries and inventory lists still require scale tests and optimization.|
|17|Pending|High. Runtime uses restricted SQL grants. PostgreSQL RLS is absent. Operational managers are organization-wide. Do not assume tenant isolation.|
|18|Passed (verified)|identity.py 83–103 generates random session identifiers. Revocation tested.|
|19|Passed (verified)|PostgreSQL sign-in, ticket and license creation verified with CSRF enabled.|
|20|Passed (verified)|Same-origin frontend and existing CORS regression checks passed.|
|21|Passed (verified)|intelligence.py 72–94 uses a fixed loopback destination, no redirects or proxy inheritance. QR data is parsed locally.|
|22|Fixed (retested)|High. identity.py 83–163 and app/security.py 45–64 check device state. Revocation and all-device logout tested. Expired session rows need retention management.|
|23|Unverified|identity.py 24–44 and 166–191 configure Google and Entra with explicit account links. No provider credentials or registered callbacks available.|
|24|Unverified|No new frontend packages. No formal review of third-party JavaScript.|
|25|Pending|__init__.py 13–40 bounds string and numeric inputs. No resource exhaustion tests against the public preview.|
|26|Not Applicable|Notifications poll over HTTPS. No application WebSocket.|
|27|Passed (verified)|New pages use static Jinja template names. Rendering smoke tests passed.|
|28|Pending|pip check passed. Updated dependency audit still reports one Pillow advisory without a listed fix.|
|29|Passed (verified)|Explicit form mapping, operator checks and existing API field allowlist tests passed.|
|30|Pending|High. Temporary tunnel and computer-hosted services offer no uptime commitment. Dedicated hosting, managed secrets, backups, monitoring and security review remain production gates.|

Validation used python -m pytest -q -o addopts='' --tb=short --disable-warnings (67 passed, two warnings), node --check app/static/js/ops.js, pip check and pip-audit on the installed environment. A local PostgreSQL disposable run exercised migration, CSRF writes, module views and rollback. A restore drill matched all 24 original table counts. The preview verified one new signed audit entry with five legacy unsealed entries. See OPERATIONS.md for limitations. Modified files are listed by git diff --name-only a7cee6f..HEAD.

---

# AssetOps security review

## Scope and architecture

The active application is the Flask release under itam-system. A browser connects over HTTPS to a temporary Cloudflare Quick Tunnel. The local connector forwards to Waitress on loopback, which passes requests to Flask, Flask-Login and Flask-WTF. Jinja serves HTML and local styles, scripts, fonts and artwork. JSON and HTML workflows share SQLAlchemy and PostgreSQL. Sensitive records include custody history, employee details, IP and MAC addresses, photos, signed cookies and administrator credentials. Spreadsheet imports and image uploads cross a separate trust boundary. SMTP is optional and was not exercised.

This review covers the active Flask source, dependency manifests, preview configuration and selected functional controls. The separate Django application on main was excluded from functional review. Git filename and selected secret-pattern checks covered both reachable commits before this update. No production penetration testing, payment transactions or load testing was performed. A status refers to the specific evidence below, not certification of a category. Line numbers refer to this release unless identified as baseline 906c672.

## Priorities and results

| # | Control | Status | Evidence, impact and remaining action |
|---|---|---|---|
|01|Access control|Fixed (retested)|High. app/security.py 45–62 requires sign-in by default and reserves role and account administration for Super Admin. Existing permission tests and anonymous network redirect passed. Review bespoke role grants periodically.|
|02|Object access|Passed (verified)|app/security.py 18–40 and app/network.py 34–84. A manager in another unit cannot list the test address or edit it. Tests also cover asset detail. Company-wide viewer roles remain global by design. Full tenant isolation is unverified.|
|03|API keys|Unverified|No tracked environment or private-key files and no matches for selected provider key patterns in the two baseline commits. This does not cover external logs, backups or every credential format. Enable repository secret scanning and rotate any exposed values.|
|04|Checkout pricing|Not Applicable|No checkout, tax or discount flow. Purchase price and repair costs are internal records.|
|05|Order quantities|Not Applicable|No shopping cart, shipment or refund flow.|
|06|Payment confirmation|Not Applicable|No payment API or webhook.|
|07|Rewards|Not Applicable|No coupon, credit or loyalty module.|
|08|Privilege changes|Pending|High. app/security.py 51–59 and app/routes/admin.py 90–160. Administrative endpoints now require Super Admin and user edits revoke sessions. Add dedicated delegated-role and last-administrator tests before wider use.|
|09|Authentication|Fixed (retested)|High. Baseline app/routes/auth.py 15–54 used process-local throttling. app/limits.py 15–35 now counts by address and account in the database. Limit response tested. No MFA, OTP, registration or recovery endpoints. Add MFA for organization use.|
|10|Prompt injection|Not Applicable|No model or AI tool runtime.|
|11|Browser injection|Fixed (retested)|Medium. Baseline app/templates/base.html 8–9 and 79–80 used remote scripts and styles. app/security.py 65–77 restricts scripts to local resources and disables framing. Tests check the policy and locally served files. Inline CSS remains allowed for UI compatibility.|
|12|Uploads|Fixed (retested)|High. Baseline app/utils/files.py 27–28 checked file prefixes only. Current lines 11–39 decode and re-encode JPEG/PNG with file and pixel limits. Tests verify invalid content rejection and trailing data removal. app/services/imports.py 42–65 limits spreadsheets. Malware scanning and parser isolation remain pending.|
|13|Secrets and environments|Pending|High. preview.py 7–16 reads the ignored preview configuration. A new signing key invalidates prior cookies. Bootstrap credentials were removed from the runtime file. The local migration file, first-login note and database backup need owner-only storage. Delete the note after rotation. CI provider settings and historic build logs unverified.|
|14|SQL and NoSQL|Passed (verified)|app/network.py 34–60 uses SQLAlchemy expressions, escaped substring matching and fixed filter choices. PostgreSQL queries and search tests passed. No NoSQL backend. This is a scoped functional check.|
|15|JWT|Not Applicable|Flask signed session cookies, no JWT issuer or verifier.|
|16|Rate limits and resource use|Pending|High. app/limits.py 15–35, config.py 34–37, preview.py 14–16. Shared five-minute counters, request bounds and a preview DB statement timeout. Fixed windows can affect shared offices. Proxy identity, edge quotas, infrastructure patching, large report limits and load behavior need production validation.|
|17|Row-level security|Pending|High. app/security.py 18–40 enforces ORM unit filtering. The original preview role was a PostgreSQL superuser. Runtime now uses a separate role verified without superuser, RLS bypass or audit deletion privileges. Native PostgreSQL RLS is not configured. Do not treat this as a hard multi-tenant boundary.|
|18|Security tokens|Passed (verified)|app/models/__init__.py 95–101 creates a random token for session revocation. app/__init__.py 38–44 validates it on reload. Old identifier rejection tested. No reset-token flow.|
|19|CSRF|Passed (verified)|app/__init__.py 31, app/security.py 86–89. API write without token rejected, valid write accepted. PostgreSQL IP update succeeded using a new token after login.|
|20|CORS|Passed (verified)|Login response test found no cross-origin grant. No cross-origin clients configured. Keep same-origin API access.|
|21|Server requests|Not Applicable|No user-controlled URL fetch feature found. SMTP uses server configuration. app/services/imports.py 51 disables workbook link preservation.|
|22|Session management|Fixed (retested)|High. Baseline user loader accepted an active numeric ID alone. app/routes/auth.py 24–78, config.py 34–35 and app/__init__.py 38–44 now clear login state, expire sessions and invalidate old credentials on logout or password change. Logout signs out all devices. Remembered sign-in lasts up to eight hours and can restore an idle session.|
|23|OAuth and SSO|Not Applicable|No application OAuth, OIDC or SAML endpoints. Cloudflare authentication is separate.|
|24|Prototype pollution|Unverified|No application-level deep merge found in app/static/js/app.js. npm audit reported zero known advisories. No complete manual third-party code review.|
|25|Regular expressions|Pending|Low. app/security.py 45–47 bounds query parameters. app/forms/__init__.py 38–42 bounds login fields. Review all third-party validators and form lengths before rollout.|
|26|WebSockets|Not Applicable|No application WebSocket endpoints.|
|27|Template injection|Passed (verified)|app/network.py 60–61 renders a fixed Jinja template with escaped variables. No dynamic user template rendering in the new pages.|
|28|Dependencies|Pending|High. requirements.txt 1–19. The installed Python inventory went from 81 advisory records across six packages to one in Pillow 13.0.0, CVE-2026-137940. pip-audit listed no fix. ImageMath is not used by this application. Monitor Pillow and recheck after updates. The npm audit covered Bootstrap 5.3.9, Bootstrap Icons 1.13.2, Chart.js 4.6.3 and dependencies.|
|29|Mass assignment|Fixed (retested)|Medium. app/routes/api.py 15–35 now rejects unknown fields by endpoint. Unknown role field and direct status writes rejected. Network writes require asset management permission and an unchanged previous value.|
|30|Configuration|Pending|High. config.py 63–69, preview.py 7–16 and app/security.py 65–79. Production preview checks secure cookies and uses loopback. Verify a stable managed hostname, trusted host allowlist, real client IP, monitoring, recovery and credential storage before production. Development and local HTTP Compose settings are unsuitable for public use.|

## Validation and operations

- Ran python -m pytest -q -o addopts='' --tb=short --disable-warnings in the updated environment. 57 passed. Fixtures use isolated SQLite and mostly disable CSRF. Session and API tests enable it explicitly where relevant.
- Ran PostgreSQL upgrade, schema comparison, test sign-in, IP update with CSRF, dashboard filter, asset detail, conflict filter, PDF export and downgrade to base on a disposable database. These passed after explicitly selecting psycopg2 and refreshing the test CSRF token. No production rollback was performed.
- Ran pip check, pip-audit on both frozen installed inventories, and npm audit on the frontend package installation. Advisory counts are package records, not a count of reachable application issues. The previous virtual environment was retained for rollback. Use .venv-next on this machine.
- The preview schema was backed up locally before migration c431_security. External backup recovery, device-level screenshots, end-to-end SMTP and GitHub-hosted CI results are unverified.
- Production preparation should include a dedicated database, restricted runtime grants, a vault for secrets, regular restore tests, a named tunnel, host controls and a decision on database RLS and MFA. Keep the current Quick Tunnel restricted to evaluation.

## Change inventory

Login and network UI changes are in app/templates, app/static, app/network.py, app/forms and app/routes. Security changes span app/__init__.py, app/security.py, app/limits.py, app/models, app/services/imports.py, app/utils/files.py, config.py, preview.py, requirements.txt and migrations/versions/c431_security.py. Tests live in tests/test_security_network.py. Run git diff --name-only 906c672..HEAD to enumerate every modified file, including vendored libraries, licenses, workflow and documentation.

## Cloud release addendum

| Evidence | Result and impact | Recommendation |
| --- | --- | --- |
| app/origin.py lines 8-35 and edge/worker.mjs lines 11-37 | Passed local origin checks. Key disclosure could allow impersonating the edge, a high risk. | Restrict service administration and rotate both copies together after exposure. |
| edge/worker.mjs lines 2-10 and cloud.py lines 12-18 | Local reminder handler checks passed. A sleeping instance can delay alerts, a medium risk. | Monitor scheduled events and check in-app notices. |
| app/security.py lines 17-42 and 95-98 | Hosted runtime can read users but cannot create schema objects, delete audit logs, update seals or change the migration version. Unit restrictions remain application enforced. Unrestricted SQL could expose other units, a high risk for shared tenancy. | Keep one database per organization and review raw SQL. Add database policies before sharing across tenants. |
| scripts/backup.py lines 16-40 | Encrypted snapshot restored. All 38 table counts and row digests matched. Loss of changes after provider retention expires remains a high risk. | Schedule independent encrypted exports and rehearse recovery. |
| requirements.txt line 13 | Pillow 13.0.0 advisory CVE-2026-137940 remains open. No fixed release reported. No application ImageMath call found. | Track the advisory and retest a patched release when available. |

Local validation covered 68 pytest cases with two warnings, Worker tests with a mock upstream, PostgreSQL upgrade, schema check, login, ticket and license writes, ten operations views, twenty login requests across four clients and isolated rollback. This does not establish production capacity, mail delivery, external identity integration or independent security certification.
