# Security policy

## Reporting

Report suspected vulnerabilities privately through GitHub's **Security → Report a vulnerability** flow when enabled. If unavailable, contact the repository owner through a private channel before sharing technical details. Avoid including live credentials or private research data.

## Scope and protections

The supported alpha is a local, single-user application. The launcher binds to loopback. API host and origin checks reduce browser-origin risks. The application is not an authenticated multi-user service and should not be exposed to the public internet.

Provider credentials are stored in backend memory for the process lifetime, excluded from public configuration responses and omitted from research storage. Cloud use requires explicit consent and sends bounded aggregate measurements to the selected provider. Custom endpoints require public HTTPS addresses. Local database files and exports can contain research data and should be protected by the operating system.

Please include reproduction steps, affected version and impact in private reports. Do not test third-party systems without authorization.
