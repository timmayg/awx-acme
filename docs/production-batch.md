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
| vault.theglens.net | 36 | 36 | ECC | CA default |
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

The shared Git project currently uses manual synchronization. Sync it after
merging catalog changes and before validating or running the batch. This setup
does not silently change the synchronization behavior of other jobs using the
same project.
