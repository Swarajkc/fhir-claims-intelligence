# FHIR Claims Intelligence

**Why did November’s 132 active reports grow to 144 in December while reported payments fell by $3,243?** Start with this synthetic payer example. The dashboard shows the contribution of more payment observations (+$4,515.50) and a lower average (−$7,758.50). It identifies 22 December payments that need dates before Finance can use them for cash reporting.

**Version 2.0.0 · Local, synthetic and public test data only.** No production access, patient scoring, financial certification or claims decisions. The [deployment guide](docs/FHIR_Production_Guide.pdf) defines a separate controlled implementation for a payer.

## Start here

- **Existing Windows project** · [Preview and apply the code-only update](docs/upgrade.md). Keep the old folder. Never extract over it.
- **Presentation** · Download and open [the guided example](docs/FHIR_Payer_Walkthrough.html) in a browser, or use [dashboard.html](dashboard.html) without the guide. Both contain fixed test summaries. GitHub’s source view cannot run them.
- **New installation** · Open Windows CMD in the extracted project root. [Install Ubuntu prerequisites](docs/runbook.md) once, then run `wsl -d Ubuntu -- bash ./run_ubuntu.sh`. No Docker, AWS or Databricks account required.
- **Already ran Ubuntu** · Open Windows CMD in the existing project and use the following commands.

```cmd
wsl -d Ubuntu -- bash ./run_ubuntu.sh --status
wsl -d Ubuntu -- bash ./run_ubuntu.sh --serve-only
```

Open [localhost:8000](http://localhost:8000). Check **Synthetic demo**, **Local run** and the release ID in the footer. Select **Operations**. Stop the server with Ctrl+C. Serving the saved release does not run Spark, install dependencies or request HAPI data.

## How the data moves

```mermaid
flowchart TD
    A["Generated FHIR R4"] --> C["Stage one source and verify pages"]
    B["Public HAPI test API"] --> C
    C --> D["Bronze · Original JSON and versions"]
    D --> E["Silver · Typed links, service lines and amounts"]
    E --> Q["Quality issues and quarantine"]
    E --> F["Gold · Six analytical tables"]
    Q --> F
    F --> V["Reconcile the candidate"]
    V -->|Pass| P["Publish approved summaries to SQLite"]
    V -->|Fail| K["Keep the last good release"]
    P --> W["FastAPI · Seven dashboard tabs"]
    K --> W
```

**Bronze** preserves the input. **Silver** uses PySpark and Spark SQL to verify references and separate the EOB header, items and financial amounts. A report with two lab lines and a $122 payment contributes one $122 payment. **Gold** computes six Delta tables for volume, finances, services, providers, utilization and quality. Only selected columns and patient activity bands reach SQLite. The seventh view reads those summaries without rewriting your existing data.

An ExplanationOfBenefit (EOB) describes how a submission was processed. Multiple EOBs can refer to one submitted Claim. A reported payment is separate from eligibility, payable benefit, member liability and settled cash.

## What a payer can do

| Team | Dashboard question | Practical check |
|---|---|---|
| Claims operations | Was activity unusual? | Compare observed EOBs with a simple regression and last month. Validate workload against actual receipts and backlog. |
| Finance | Why did payments change? | Compare consecutive billing months in one currency, then reconcile to remittances and the payment ledger. |
| Network operations | Can we trust provider attribution? | Resolve unlinked provider references before comparing volumes. |
| Data quality | Which issues affect the report? | Review repeated identifiers, quarantine and unmapped lines. Check the denominator for every rule. |

[Operations model and limits](docs/operations.md) · [Security boundary](SECURITY.md) · [Testing](docs/verification.md) · [Safe Git handoff](docs/upgrade.md#git-handoff)

## Documentation in this release

| File | Purpose |
|---|---|
| [Quick start](FHIR_Quick_Start.pdf) | One page for Windows CMD, backup and locating your data |
| [Presenter guide](docs/FHIR_Claims_Presenter_Guide.pdf) | Speaking notes, all seven tabs, worked example and script directory |
| [Deployment guide](docs/FHIR_Production_Guide.pdf) | Payer sources, AWS storage, Databricks design, release controls and security tests |
| [Runbook](docs/runbook.md) | Commands, failures, recovery and source selection |
| [Data dictionary](design/dictionary.md) | 25 table contracts, keys and fields |
| [Original source study](docs/FHIR_Phase_1_Report.pdf) and [design proposal](docs/architecture/FHIR_Phase_2_Architecture.pdf) | Historical evidence. Use the current runbook for setup. |

The local app binds to loopback and has no production login. Keep source records, results, credentials and backups outside Git and cloud-synced folders. This is an engineering demonstration. No cloud resources or real healthcare data are required.
