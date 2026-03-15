# Security Policy

## Supported versions

Until the first stable release, only the default branch (`main`) is considered supported for security fixes.

| Version | Supported |
|:--------|:----------|
| `main` branch | ✅ Active support |
| Latest PyPI release | ✅ Security fixes |
| Older releases | ❌ No support — please upgrade |

## Reporting a vulnerability

**Do not open a public issue for security vulnerabilities.**

Preferred channels (in order):

1. **GitHub Private Vulnerability Reporting** — use the [Security Advisories](https://github.com/enendufrankc/safeai/security/advisories) tab on this repository (preferred)
2. **Email** — [safeai.security@proton.me](mailto:safeai.security@proton.me) for direct contact
3. **Maintainer contact** — reach out to maintainers listed in [`MAINTAINERS.md`](docs/project/maintainers.md) if the above channels are unavailable

## What to include in a report

- Title and severity assessment (Critical / High / Medium / Low)
- Affected component(s) and version(s)
- Reproduction steps or proof of concept
- Demonstrated impact
- Environment details (OS, Python version, SafeAI version)
- Suggested remediation (if available)

## Response targets

| Stage | Target |
|:------|:-------|
| Initial acknowledgment | Within **48 hours** |
| Triage and severity assessment | Within **5 business days** |
| Status updates | At least **weekly** until resolution |
| Fix release | Based on severity (see below) |

### Fix timelines by severity

| Severity | Target fix timeline |
|:---------|:-------------------|
| Critical | Within 7 days |
| High | Within 14 days |
| Medium | Within 30 days |
| Low | Next scheduled release |

## Embargo and disclosure policy

- Reported vulnerabilities are kept under a **90-day embargo** from the date of acknowledgment.
- During the embargo, the fix is developed privately and coordinated with the reporter.
- If a fix is ready before the embargo expires, we will coordinate an early disclosure with the reporter's consent.
- If no fix is available after 90 days, the reporter may disclose publicly. We ask for 14 additional days of grace if a fix is imminent.
- Credit is given to the reporter in the security advisory unless they request anonymity.

## Escalation

If you do not receive an acknowledgment within 48 hours, or if you believe a report is not being handled appropriately:

1. Email [safeai.security@proton.me](mailto:safeai.security@proton.me) with "ESCALATION" in the subject line
2. Contact maintainers directly via the channels listed in [`MAINTAINERS.md`](docs/project/maintainers.md)

## Disclosure process

1. Confirm report validity and impact.
2. Identify affected versions and fix strategy.
3. Prepare a patch and regression tests.
4. Coordinate release timing and advisory publication with the reporter.
5. Publish advisory with remediation guidance and reporter credit.

## Out of scope

The following are generally out of scope unless they demonstrate a concrete boundary-control bypass in SafeAI itself:

- Model hallucinations without enforcement-layer bypass
- Prompt injection examples with no SafeAI policy/control failure
- Vulnerabilities only present in unsupported forks or heavily modified local deployments

## Security updates

Security fixes will be communicated through:

- [GitHub Security Advisories](https://github.com/enendufrankc/safeai/security/advisories)
- Repository releases with `[SECURITY]` tag in the changelog
- PyPI package updates

