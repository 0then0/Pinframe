# Security and privacy

Security fixes are applied to the latest revision of the `main` branch.

## Reporting a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/0then0/Pinframe/security/advisories/new) when enabled. Otherwise contact a maintainer privately via their GitHub profile. If no private channel is listed, open a public issue requesting a contact channel without including any sensitive details.

Include the revision, affected route or importer, impact and minimal safe reproduction on disposable data. Keep credentials, private game IDs, identifiable photos and real user records out of reports. Please coordinate disclosure with maintainers.

## Image removal

To request removal, send the public source ID and reason to the operator of the affected instance. Operators can immediately mark a photo Removed, which blocks game access and future routine imports. Removal retains the file and audit record. Address any required storage, backup or distribution changes separately.

## Operating a public instance

Operators must use HTTPS, private database and media volumes, independent secrets, restricted admin access, backups and request limits at the network edge. Share only challenge URLs. Anyone holding a game UUID can play that game. The built-in limiter is per process. Self-hosters control their catalog and retention.

See the [hosting guide](docs/hosting.md) for deployment and backup instructions.
