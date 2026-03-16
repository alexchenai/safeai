# SafeAI Legal Go-Live Checklist

This checklist is the minimum legal and governance baseline for launching SafeAI publicly.

It is not legal advice. If SafeAI is offered as a hosted service, sold commercially, integrated into regulated workflows, or distributed through enterprise contracts, get qualified counsel to review these items.

## 1. Ownership and rights

- [ ] Confirm all code, docs, examples, images, and branding assets are owned by the project or used with permission.
- [ ] Confirm no employer, client, or former collaborator has retained IP rights in any part of the repository.
- [ ] Confirm no confidential or proprietary material was copied into the repository.
- [ ] Review notebooks, examples, fixtures, and screenshots for third-party content or personal data.
- [ ] Maintain a record of who controls the GitHub org, releases, package publishing, and security settings.

## 2. Open source license compliance

- [x] Repository license selected: Apache License 2.0.
- [ ] Verify all dependencies and bundled assets are license-compatible with Apache-2.0 distribution.
- [ ] Preserve required notices for third-party code, fonts, icons, templates, or copied snippets.
- [ ] Keep SPDX headers and REUSE metadata current when adding new files.
- [ ] Verify package metadata and published artifacts reference the correct license and repository URLs.

## 3. Contributor rights and inbound licensing

- [x] Contributions require Developer Certificate of Origin sign-off.
- [ ] Enforce sign-off checks in CI or branch protection if not already enabled.
- [ ] State clearly that submitted contributions are licensed under the repository's Apache-2.0 terms.
- [ ] Decide whether DCO is sufficient or whether future commercial plans require a CLA.

## 4. Trademarks and brand use

- [ ] Search for conflicting uses of the `SafeAI` name and any primary logos in relevant markets.
- [ ] Decide whether the project name and logo will be registered as trademarks.
- [ ] Publish permitted and prohibited uses of the project name, logo, and badges.
- [ ] Ensure Apache-2.0 license language is not misread as a trademark grant.

## 5. Privacy and data protection

- [ ] Document what personal data the website, docs site, CLI, SDK, dashboard, and any hosted service collect.
- [ ] Publish a privacy notice covering collection, use, retention, sharing, and user rights.
- [ ] Confirm whether analytics, telemetry, crash reporting, contact forms, or mailing lists are enabled.
- [ ] If processing customer data, define controller/processor roles and data processing terms.
- [ ] If serving EU or UK users, assess GDPR/UK GDPR requirements including lawful basis and transfer mechanism.
- [ ] If serving California users, ensure online privacy notice obligations are met.

## 6. Product terms and acceptable use

- [ ] Publish Terms of Use for the website and any hosted product.
- [ ] Add acceptable-use restrictions for abuse, illegal activity, reverse engineering where applicable, and credential misuse.
- [ ] Add warranty disclaimer and limitation of liability language appropriate for the product.
- [ ] Add suspension and termination rights for hosted services.
- [ ] Add contact details for legal notices and abuse reports.

## 7. Security and vulnerability handling

- [x] Security reporting policy published.
- [ ] Confirm repository security features are enabled at the org level, including advisories and secret scanning where available.
- [ ] Confirm response SLAs and contact addresses are monitored by more than one person.
- [ ] Avoid publishing unsupported security guarantees that operations cannot meet in practice.

## 8. Marketing and compliance claims

- [ ] Review README, docs, website, and pitch copy for absolute claims such as `secure`, `guaranteed`, `compliant`, `immutable`, or `prevents all prompt injection`.
- [ ] Reframe claims to what SafeAI actually does and what evidence exists to support it.
- [ ] Avoid implying SafeAI alone makes a customer HIPAA, GDPR, PCI-DSS, SOC 2, or AI Act compliant.
- [ ] Keep benchmarking, detection-rate, and enforcement claims reproducible and documented.

## 9. Regulated and international distribution

- [ ] Review whether any hosted offering, enterprise contract, or deployment flow triggers sector-specific obligations.
- [ ] Review export-control implications of distributing software with encryption or shipping binaries.
- [ ] If expanding into the EU, revisit AI Act positioning before marketing SafeAI as part of regulated AI workflows.

## 10. Launch operations

- [ ] Document who approves releases, incident communications, takedown requests, and legal updates.
- [ ] Confirm at least two maintainers have admin access to GitHub, package registries, and domain/DNS.
- [ ] Keep a dated copy of launch policies as they existed on launch day.
- [ ] Re-review this checklist before each major commercial milestone.

## Current repo status

Present in repo:

- `LICENSE`
- `CONTRIBUTING.md`
- `CODE_OF_CONDUCT.md`
- `SECURITY.md`
- `PRIVACY.md`
- `TERMS.md`
- `TRADEMARKS.md`

Still requires operational follow-through:

- Ownership verification outside the repo
- Dependency and asset license review
- Trademark clearance and filing decision
- Privacy review of any real telemetry, signups, or hosted product
- Security settings verification at the GitHub org level
