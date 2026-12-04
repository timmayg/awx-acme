# ARI 01–07 staging batch migration

Prepared December 4, 2026. PR #3 was merged as `c42fcc04cab8835f3ed8085b842d9f9aff42d3af`.
The seven-certificate catalog was committed to `main` as `2d8060aeb4aaaf7b4380bcc99e2303b1f64a6b63`.

## Replacement configuration

- AAP project **105**: `ACME - Staging Batch (main)`, following `main` with update-on-launch enabled.
- Job template **106**: `ACME - ARI 01–07 Staging Batch`.
- Playbook: `003-renew-acme-certificates.yaml`.
- Catalog: `vars/acme-ari-certificates-staging.yaml`.
- Inventory **5**, execution environment **10**, image `quay.io/timmayg/timmay-prod:v2.2`.
- Existing credentials: Cloudflare **9**, LE Stage **15**, Vault **12**, Webex **16**.
- New protected PKCS12 credential **22**, custom type **42** with a secret input. It retains the existing shared export passphrase, stored encrypted by AAP and injected at runtime. The template contains no plaintext passphrase.
- Schedule **35**: `ARI 01–07 - Every 6 Hours`, created **disabled**, with explicit Run job type.
- Schedule recurrence: `DTSTART:20261205T001723Z RRULE:FREQ=HOURLY;INTERVAL=6`.
- Simultaneous runs disabled; timeout 1800 seconds.

## Source review and validation

All seven old templates use `003-create-acme-certificate-ari.yaml`, inventory 5, and the same four service credentials. Template 52 references EE14 while the other six reference EE10; both EE records currently point to the exact same v2.2 image. All seven catalog entries are processed by the single replacement template on EE10.

The catalog retains each FQDN, zone, key type, key size and ACME profile. Legacy force-renewal overrides on 01, 06 and 07 are not migrated; renewal eligibility is decided by ARI and the adaptive expiration backstop.

AAP Check job **167224** completed successfully at catalog commit `2d8060aeb4aaaf7b4380bcc99e2303b1f64a6b63`. Every certificate was skipped as not due, with **no Vault writes**:

| FQDN | Legacy template | Legacy schedule | Key/profile | Observed Vault version |
| --- | ---: | ---: | --- | ---: |
| aa-test-ari-01.timslab.fun | 52 | 25 | ECC / shortlived | 104 |
| aa-test-ari-02.timslab.fun | 54 | 26 | ECC / shortlived | 68 |
| aa-test-ari-03.timslab.fun | 55 | 27 | ECC / shortlived | 72 |
| aa-test-ari-04.timslab.fun | 56 | 28 | RSA 4096 / classic | 10 |
| aa-test-ari-05.timslab.fun | 81 | 32 | RSA 2048 / classic | 5 |
| aa-test-ari-06.timslab.fun | 59 | 33 | ECC / shortlived | 570 |
| aa-test-ari-07.timslab.fun | 83 | 34 | RSA 4096 / classic | 558 |

The catalog parsed successfully and the batch passed an Ansible syntax check. The underlying batch implementation previously passed nine offline tests and staging first issuance, multi-SAN issuance, real renewal, artifact read-back, cleanup and repeat-run tests documented in `batch-renewal.md`.

## Cutover and rollback

The user elected to disable the legacy schedules personally. This migration did not edit or delete any legacy templates or schedules. At the last verification, schedules 25, 26, 27, 28, 32, 33 and 34 were still enabled; schedule 35 remained disabled. No legacy jobs were active at the validation snapshot.

Before enabling schedule 35, confirm that all seven legacy schedules are disabled and that no old issuance job or test workflow is currently processing these FQDNs. Then enable the new schedule with its Run job type. No force-renewal setting is needed.

To roll back, disable schedule 35 first and restore the seven legacy schedules as appropriate. Original template configurations and recurrence rules remain available in AAP. Do not run both architectures against the same FQDN simultaneously.
