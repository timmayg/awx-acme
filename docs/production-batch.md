# Production ACME batch setup

Prepared December 4, 2026. This batch is configured for read-only validation;
production activation is a separate cutover. Existing production schedules and
install workflows remain in place.

## Configuration

- Template: **107**, `ACME - ARI Prod Batch`.
- Project: **11**, `Git - awx-acme`, shared with staging template **106**.
- Playbook: `003-renew-acme-certificates.yaml`.
- Extra variable: `certificate_catalog: vars/acme-ari-certificates-prod.yaml`.
- Inventory **5**; execution environment **10** (`timmay-prod:v2.2`).
- Service credentials: Cloudflare **9**, LE Prod **14**, Vault **12**, Webex **16**.
- PKCS12 credential: **23**, `ACME - ARI Prod PKCS12`, using secret credential
  type **42**. The existing production export passphrase is retained encrypted
  in AAP and is not stored in the catalog or template extra variables.
- Default job type is Check, with job-type prompting enabled.
- Concurrent jobs are disabled; timeout is 1800 seconds.
- A twice-daily Run schedule is prepared disabled. Do not enable it while the
  legacy production issuance schedules remain enabled for the same FQDNs.

## Catalog provenance

All 15 unique FQDNs using LE Prod credential 14 are included. Duplicate template
settings were compared before deduplication; the two duplicate groups matched.
The legacy v2 playbook hard-codes ECC and omits the ACME profile, so those
entries explicitly retain ECC and use an empty profile (CA default). Other
entries retain their configured key size, profile and SANs. The four existing
SANs on `lab-ftd.timslab.fun` are preserved as a list.

| FQDN | Source template IDs | Selected source | Key | Profile |
| --- | --- | ---: | --- | --- |
| awx.theglens.net | 80 | 80 | ECC | CA default |
| ise1.theglens.net | 27 | 27 | ECC | CA default |
| lab-ftd.timslab.fun | 41 | 41 | ECC | CA default |
| vault-16.timslab.fun | 30 | 30 | ECC | CA default |
| vault.theglens.net | 36 | 36 | ECC | shortlived (changed Dec 5, 2026) |
| win-files.timslab.fun | 39 | 39 | ECC | CA default |
| ssl-vpn.theglens.net | 40, 79 | 40 | ECC | tlsserver |
| awx-demo.theglens.net | 37 | 37 | RSA | classic |
| ise-lab1-1.timslab.fun | 67, 46 | 67 | ECC | shortlived |
| lab-ftd.theglens.net | 42 | 42 | ECC | classic |
| proto-asa-01.timslab.fun | 94 | 94 | ECC | classic |
| rhel-aap-01.timslab.fun | 45 | 45 | RSA | classic |
| rhel-aap-02.timslab.fun | 91 | 91 | RSA | classic |
| short-ecc.timslab.fun | 44 | 44 | ECC | shortlived |
| stage-v3-cert.timslab.fun | 28 | 28 | ECC | shortlived |

## Validation and operational notes

Read-only Check job **167254** inspected the existing `awx.theglens.net`
certificate because its legacy ARI template omitted key settings. It confirmed
ECC secp384r1 (384 bits), matching the new catalog entry. The stored Vault
certificate expired on **July 29, 2026**, and Check mode reported `would_renew`
at Vault version **7**. This is a finding about the certificate stored in Vault,
not evidence about which certificate a live service currently serves. No
production certificate was issued or renewed by this setup work.

The playbook now enforces the production ACME directory for production catalogs,
as it already does for staging. Offline tests cover rejection of a staging
credential for a production catalog and successful read-only processing with
the production directory.

Before live activation, inspect every Check result, resolve any Vault or ARI
errors, and confirm how installation jobs select Vault versions. Disable the
legacy issuance schedules before enabling the consolidated schedule. Preserve
old templates and schedule definitions for rollback.

The shared Git project has update-on-launch disabled. Verify its checked-out
revision after merges and before validating or running the batch. For this
validation it was synchronized to the merged PR #5 commit. This setup did not
change the existing project's synchronization configuration.


## Completed AAP validation

PR **#5** was merged as `7662a8f79f54a80d799e9529c9fb63172d6d07c4`.
Staging Check job **167262** passed all seven FQDNs on project **11** with no
Vault writes. Production Check job **167265** passed all 15 FQDNs at that same
revision, with **no Vault writes**, 11 skips and four `would_renew` decisions.

| FQDN | Check result | Vault version |
| --- | --- | ---: |
| awx.theglens.net | would_renew | 7 |
| ise1.theglens.net | skipped | 50 |
| lab-ftd.timslab.fun | skipped | 11 |
| vault-16.timslab.fun | skipped | 4 |
| vault.theglens.net | skipped | 15 |
| win-files.timslab.fun | skipped | 7 |
| ssl-vpn.theglens.net | would_renew | 8 |
| awx-demo.theglens.net | skipped | 8 |
| ise-lab1-1.timslab.fun | skipped | 127 |
| lab-ftd.theglens.net | skipped | 12 |
| proto-asa-01.timslab.fun | skipped | 1 |
| rhel-aap-01.timslab.fun | skipped | 10 |
| rhel-aap-02.timslab.fun | would_renew | 1 |
| short-ecc.timslab.fun | skipped | 72 |
| stage-v3-cert.timslab.fun | would_renew | 8 |

Schedule **36**, `ACME - ARI Prod - Every 12 Hours`, was verified disabled with
Run job type. Staging schedule **35** also remained disabled. Existing production
schedules were not modified. The redundant project **105**,
`ACME - Staging Batch (main)`, was permanently deleted after confirming that no
job template used it; its absence was verified through AAP. Templates **106**
and **107** both use the existing project **11**, `Git - awx-acme`.

All **11** offline integration tests passed, including the production-directory
checks. Both catalog preparation and Ansible syntax validation passed. The four
`would_renew` results are pending live production cutover; no renewal was forced
or performed by the setup jobs.
