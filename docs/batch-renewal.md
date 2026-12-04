# Batch certificate renewal

`003-renew-acme-certificates.yaml` reads a Git-managed catalog and processes each
certificate serially. Use one AAP template and one schedule per credential set.
Production and staging require separate templates because AAP injects the ACME
account and directory for the whole job.

## Files and configuration

| File | Purpose |
| --- | --- |
| `003-create-acme-certificate-ari.yaml` | Compatible single-FQDN entry point |
| `003-renew-acme-certificates.yaml` | Batch entry point |
| `tasks/acme-certificate.yaml` | Per-certificate state, error collection and private artifact cleanup |
| `tasks/acme-decision.yaml` | Vault checks, ARI and expiration backstop |
| `tasks/acme-issue.yaml` | Existing issuance, DNS cleanup and Vault persistence |
| `vars/acme-certificates.yaml` | Initial two-certificate staging pilot |
| `vars/acme-certificates-mcp-test.yaml` | Dedicated new FQDNs for staging first issuance |

Select another catalog with the AAP variable `certificate_catalog`, relative to
the playbook directory. A catalog has this shape:

```yaml
certificate_defaults:
  key_type: RSA
  rsa_key_size: 2048
  acme_profile: classic
certificates:
  - fqdn: server.example.com
    zone: example.com
    sans:
      - DNS:server.example.com
      - DNS:alias.example.com
```

Entries may override `key_type`, `rsa_key_size`, `acme_profile`, `sans`,
`remaining_days`, `remaining_percentage`, and `vault_kv_version`. Defaults may
contain the key, profile and remaining-lifetime settings. A version override must
match the current Vault version. Duplicate FQDNs, paths, unrelated zones and
unsupported keys fail validation before contacting external services. Forced
renewal is deliberately unavailable in the batch entry point.

Keep Vault tokens, Cloudflare tokens, ACME account keys, Webex tokens, and PKCS#12
passphrases in AAP credentials or protected launch inputs. Never put them in the
catalog. `acme_notify: false` suppresses Webex messages during validation.
Catalogs marked `acme_environment: staging` require the exact Let's Encrypt
staging directory and reject other credentials before service calls. Missing
issuance inputs fail before a private key or ACME order is created.

## Renewal decisions and results

Vault is read before each decision. Authentication and connectivity failures are
errors, never permission to issue. First issuance requires an independently
confirmed missing secret in a KV v2 mount. Vault writes retain the existing
field names, including the legacy PKCS#12 fields, and use compare-and-swap.
After writing, the playbook reads back the version and every artifact and
verifies their contents. Results include the observed `vault_version`.

ARI uses the existing `start` algorithm. The expiration backstop defaults to
one-third of the certificate lifetime remaining, or half for certificates with
a lifetime under ten days. An explicit `remaining_days` takes priority; otherwise
`remaining_percentage` can override the adaptive default. If ARI fails, the same
backstop is checked without ARI. See the
[Let's Encrypt integration guide](https://letsencrypt.org/docs/integration-guide/).

Check mode reads Vault and renewal information, then reports `skipped`,
`would_issue`, `would_renew`, or `failed` for every entry. It does not generate
keys, order certificates, change DNS, write Vault, or send notifications.
Normal mode additionally reports `issued` or `renewed`. A failure does not prevent
later entries from being checked; the final job fails if any entry failed.
`acme_results` is also published as AAP workflow artifacts. `vault_written` tells
operators whether issuance was persisted before a later cleanup or notification
error. Temporary private artifacts are isolated per certificate and removed in
an `always` block. DNS cleanup failures remain job failures even if Vault was
successfully updated.

## AAP rollout

1. Use an isolated AAP project pinned to the PR branch or commit. Use Localhost
   inventory ID 5 and the existing execution environment ID 10.
2. For staging, select Cloudflare credential 9, LE Stage credential 15 and Vault
   credential 12. Add Webex credential 16 only when notifications are desired.
3. Run check mode against the pilot. Run first issuance against the dedicated
   `mcp-batch-*` catalog with staging credentials. Repeat the run and confirm
   that certificates outside their window are skipped without a Vault write.
4. Build the production catalog from actual AAP `extra_vars`, retaining SANs,
   key parameters, profiles, and lifetime overrides. Resolve duplicate FQDNs
   before migration. Keep staging-only and one-off jobs out of that catalog.
5. Validate a real renewal and its Vault version, then verify the install path
   and certificate served by the target device. This playbook persists
   certificates in Vault; it does not install them on devices.
6. Disable each migrated certificate's old schedules before enabling the new
   batch schedule. Preserve old templates and schedule definitions for rollback.
   Use a fixed 12-hour check interval with an off-minute start time. ARI and the
   backstop determine renewal, so lifetime changes do not require schedule edits.
7. Roll back by disabling the batch schedule before restoring the prior schedules.

Do not run old issuance jobs and the batch simultaneously for the same FQDN.
CAS prevents stale Vault writes, but it cannot undo duplicate certificate orders.

## Inventory findings from December 4, 2026

The existing configuration requires reconciliation before production cutover:

- ARI test templates 52, 59 and 83 explicitly force renewal. The new catalog
  excludes those overrides.
- Several FQDNs have multiple templates, including `ssl-vpn.theglens.net`,
  `ise-lab1-1.timslab.fun`, and `ise1.theglens.net`. Some use different ACME
  credential sets, so they must not be blindly combined by template name.
- Template 79's display name mentions an IP address, but its `fqdn` variable is
  `ssl-vpn.theglens.net`. Use the actual variable when building the catalog.
- Schedule 18 is named "Every 61 Days" but its recurrence is yearly. Several
  other schedules include expired end dates. Names and enabled flags alone do
  not establish whether a schedule will run again.
- Separate install templates and the ISE workflow exist. Confirm their Vault
  version behavior and dependencies before changing production issuance timing.

## Local validation

Install the declared collections, then run:

```sh
ansible-galaxy collection install -r collections/requirements.yaml
ansible-playbook -i localhost, 003-renew-acme-certificates.yaml --syntax-check
ansible-playbook -i localhost, 003-create-acme-certificate-ari.yaml --syntax-check
python -m unittest discover -s tests -v
```

The tests execute the real batch control flow using isolated service doubles.
They cover skip-and-continue, check-mode write prevention, error aggregation,
ARI outage fallback, lifetime-aware thresholds, optional-variable isolation,
duplicate and invalid catalogs, and forced-renewal rejection. They require a
Python environment with PyYAML and `ansible-playbook` on PATH. They use no
credentials or network. AAP staging runs supply the end-to-end issuance check.
