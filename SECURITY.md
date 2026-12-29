# Before moving claims data to AWS

**Stop before real protected health information (PHI).** The shipped build is an educational demo for HAPI public test data and fictional records. Public test systems can contain unexpected material. Protect local files, keep them off synced drives and never upload records to HAPI. Anyone with access to this laptop may be able to read the web summaries or local files.

## What the demo protects

- Source selection is fixed. It uses local fixtures or HTTPS reads from HAPI R4. The client checks paging origin, refuses redirects, caps retries and limits logging. Raw records, quarantined data and the Spark workspace are excluded from the packaged examples.
- The application binds to 127.0.0.1. It rejects foreign hosts, cross-site requests and unsupported filters. A read-only connection serves six approved aggregate projections. The patient table stays in Delta. No direct SQL, file browser or patient lookup endpoint exists.
- Every release must pass reconciliation and content checks. A checksum detects accidental file changes. The last validated snapshot remains available if a new export fails. An integrity failure on the selected file stops access. The browser shows a release ID and timestamp.
- The portable viewer and CSV button are for packaged examples. Newly generated snapshots have no CSV button. People with access can still copy API responses. Hashes are not proof of de-identification. Small groups and repeated queries may disclose information.

**Remaining risks.** There is no identity provider, fine-grained production authorization, managed key system, enterprise audit trail or formal disclosure review here. The file digest is not a signature. A person who can rewrite both files can replace the digest. Data and temporary files on disk depend on OS protection. Keep this demonstration on an encrypted, private device.

## Version 2 operating boundary

A seventh read-only Operations view computes volume and payment comparisons from those six summary projections. Its historical workload model never uses person-level inputs, and does not call any outside inference service. Do not publish forecasts or signals across payer boundaries. Keep both Linux data backups and Windows rollback copies private. Hash checks are for integrity and do not encrypt either copy.

The HAPI host is locked in code. The local Spark builder refuses a cluster runtime. The local launcher, file locks, paths, SQLite export, portable viewer and unauthenticated HTTP server must stay out of a PHI deployment. See the [production design and launch gates](docs/FHIR_Production_Guide.pdf). An approved integration needs its own credentials, tests, risk review and deployment system.

## AWS rollout checklist

These are proposed controls and acceptance tests. Nothing has been provisioned. Use synthetic data to prove the controls first.

| Step | What to implement | Evidence before approval |
|---|---|---|
| 1. Authority | Document the payer, permitted purpose, required fields, user roles and retention. Complete a risk assessment. Confirm applicable Business Associate Agreements (BAAs) with AWS, Databricks and relevant vendors. Check each service, feature, workspace and region. Enable the Databricks HIPAA compliance security profile wherever PHI is processed. | Privacy, security and data owners sign off. The service inventory and contracts cover every data path. |
| 2. Private storage | Separate production and development accounts. Use private S3 storage for each layer and quarantine. Block public access, deny insecure transport and apply customer-managed KMS encryption with restricted key policies. Protect temporary files, checkpoints and backups too. Restrict network paths using VPC endpoints and controlled egress. | Anonymous and unauthorized reads, insecure transport, and access using the wrong role or key fail. Test with fictional canary data. |
| 3. Access | Replace the public source with an authorized payer system under a separate approved configuration. Use short-lived IAM roles and a secrets manager. Separate ingestion, transformation, publication and reader privileges. Use Unity Catalog for table permissions. Require sign-in and MFA. Authorize each request by user role and payer, enforced server-side. | A dashboard reader cannot access Bronze, Silver, patient-level Gold or another payer. A revoked user loses access. Test both API and storage paths. |
| 4. Reporting | Replace local SQLite, unauthenticated HTTP and the portable viewer with a private service over TLS and governed aggregate views. Suppress small cells and complementary groups to reduce inference. Review repeated filters, downloads and exports. Apply approved tokenization where needed. Keep PHI out of paths, logs, traces, URLs and Git. | A reviewer cannot reconstruct a small group through filters or totals. Export requires separate authorization. No sensitive content appears in browser errors or monitoring. |
| 5. Operations | Record access and changes. Explicitly enable relevant CloudTrail S3 object data events, Databricks audit logs and application access auditing. Protect logs separately. Alert on unusual exports, denied access and policy changes. Test backup restore, key recovery, retention, incident response and revocation. | Demonstrate one traced access, one alert, a restore and a failed-release rollback. Review permissions periodically. |

A payer can generally use the records it is authorized to process for permitted operations. Its internal FHIR store or claims warehouse may supply them. Patient-directed APIs do not grant automatic access to every member's EOB. Use the minimum necessary data. Treat even aggregated outputs as restricted until the privacy review determines otherwise.

## Keep performance measurable

1. **Measure first.** Track records per minute, bytes scanned, failed pages, job cost, data freshness and dashboard latency. A small synthetic baseline is enough for development.
2. **Move the right data.** Keep bounded incremental searches and deduplicated writes. At scale, test supported bulk extraction or change feeds. Use changed EOB keys and affected reporting periods for Silver and Gold, including late updates, reversals and deletions. Reconcile periodically against a full baseline.
3. **Manage storage.** Use managed Delta tables and approved storage credentials. Replace local locks and pointer files with an atomic release manifest and a single publisher. Compact small files and cluster only on frequently filtered columns when scans justify it. Avoid per-patient partitioning. Align cleanup with recovery and retention obligations.
4. **Protect serving capacity.** Precompute aggregates, paginate large results, apply rate and query limits, isolate refresh compute and auto-stop idle compute. Key any cache by authorized payer, user scope, filters and release. Test isolation and performance under load before rollout.

## Official references

[HHS payment and operations](https://www.hhs.gov/hipaa/for-professionals/privacy/guidance/disclosures-treatment-payment-health-care-operations/index.html) · [HHS cloud guidance](https://www.hhs.gov/hipaa/for-professionals/special-topics/cloud-computing/index.html) · [HHS de-identification](https://www.hhs.gov/hipaa/for-professionals/privacy/special-topics/de-identification/index.html) · [AWS eligible services](https://aws.amazon.com/compliance/hipaa-eligible-services-reference/) · [S3 security](https://docs.aws.amazon.com/AmazonS3/latest/userguide/security-best-practices.html) · [IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html) · [S3 object logging](https://docs.aws.amazon.com/AmazonS3/latest/userguide/cloudtrail-logging-s3-info.html) · [Databricks HIPAA](https://docs.databricks.com/aws/en/security/privacy/hipaa) · [Delta optimization](https://docs.databricks.com/aws/en/optimizations/predictive-optimization)
