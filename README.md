# akam-v2 — Akamai Automation Scripts

A collection of Python scripts for automating Akamai {OPEN} API tasks: bulk property onboarding, configuration auditing/modification, Edge Hostname (EHN) updates, EdgeDNS zone management, and advanced-metadata (XML) parsing.

All scripts authenticate through the Akamai EdgeGrid library using a local `.edgerc` credentials file (by default `/Users/rlopezso/.edgerc`), optionally with an account switch key and a named `.edgerc` section.

## Bulk onboarding setup

- Python 3.9+
- An `.edgerc` file with valid Akamai EdgeGrid credentials and permissions for
  the PAPI and Domain Validation APIs
- Dependencies for `bulk_onboard.py` and its local API-client imports:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

`requirements.txt` covers the bulk onboarding script only. Other scripts in
this repository may require additional packages.

## Repository layout

```
akam-v2/
├── *.py                  # API client modules + workflow/audit scripts (see below)
├── requirements.txt      # Runtime dependencies for bulk_onboard.py
├── data/
│   ├── input/            # CSV/TXT input files consumed by the scripts
│   ├── logs/             # Per-run timestamped log folders + downloaded configs
│   └── output/           # Result lists (updated / not-updated hostnames, etc.)
├── proven_scritps/       # Stable, battle-tested scripts
│   ├── extract_advanced_behaviors.py
│   └── dns zone migrations/   # GoDaddy → EdgeDNS migration tooling (has its own README)
└── tests/                # Unit tests
```

## Core API client modules (libraries)

These modules wrap Akamai {OPEN} API endpoints and are imported by the workflow scripts. They are not meant to be run directly.

| Module | API | Purpose |
|---|---|---|
| [connection.py](./connection.py) | — | Base HTTP client. Builds an EdgeGrid-signed `requests` session from an `.edgerc` file/section, handles account switch keys, and executes all API requests (`execute_request`). |
| [property.py](./property.py) | PAPI (`/papi/v1`) | Property Manager operations: search/create/clone properties, get/create/update/activate versions, fetch rule trees (JSON or XML), hostnames per version/account, EHN creation, group/CP-code/product lookups. |
| [configurations.py](./configurations.py) | PAPI | The main workhorse for bulk configuration work. Given a list of property names (or a whole account in bulk mode), it concurrently fetches rule trees, searches/injects/removes behaviors (e.g. `datastream`, `lds`, `advanced`), creates and updates new versions, activates to STAGING/PRODUCTION, and persists progress to pickle files under `data/logs/<timestamp>/` so runs can be resumed with `loadfromfile=True`. |
| [edns.py](./edns.py) | Config DNS (`/config-dns/v2`) | EdgeDNS zone/recordset management: create/delete zones, check zone existence & Akamai authoritativeness, read/update record sets, and changelist workflow (create, add/delete records, submit). |
| [ehn.py](./ehn.py) | HAPI (internal) | Edge Hostname operations: get an EHN (optionally with delivery policy), PATCH/PUT updates to EHN fields. |
| [ccm.py](./ccm.py) | CCM (`/ccm/v1`) | Cloud Certificate Manager: list/get/create/update/patch/delete certificates and list hostname/certificate bindings. |
| [cps.py](./cps.py) | CPS (`/cps/v2`) | Fetch active certificates for a contract. |
| [contract.py](./contract.py) | Contract API | List contract identifiers for the account. |
| [dom.py](./dom.py) | Domain Validation (`/domain-validation/v1`) | Search domain-validation status for hostnames (used to gate onboarding). |

## Parsing helpers

| Module | Purpose |
|---|---|
| [adv_mdt_parsing.py](./adv_mdt_parsing.py) | Parses the advanced-metadata XML embedded in `advanced` behaviors (via `lxml`) and collects audit findings (Site Shield, SureRoute, Origin Health Detection tags). Used by the audit scripts. |
| [dinners_migration.py](./dinners_migration.py) | Parses advanced-metadata XML to extract origin "environments" (origin-server ports, DNS names, criteria branches) for the dinners migration project. |

## Workflow scripts (runnable)

### Onboarding

- [bulk_onboard.py](./bulk_onboard.py) — Bulk hostname onboarding from a CSV with columns `group_id, cert_id, config_name, config_source, hostname, origin, sec_conf_name, sec_pol_name`. The CSV reader requires all eight headers; `group_id`, `cert_id`, `hostname`, and `origin` must be populated on every row. `config_source` is needed when the named target property does not already exist. The workflow:
  1. Reads the CSV and checks the account for existing hostnames. The inventory mode is selected by the `performe_recursive_active_hostanme_check` argument in the final `main(...)` call: `True` uses the hostname endpoint for hard-coded group `grp_135659`; `False` scans properties across all groups and reads each property's production, staging, or latest version.
  2. Skips rows whose hostname is already present.
  3. Checks remaining hostnames through DOM validation scopes in order: `DOMAIN`, `WILDCARD`, then `HOST`.
  4. Unless `dry_run=True`, modifies an existing property or creates a new `prd_Fresca` property from the first row's `config_source`, creates a CP code, adds origin rules and hostname assignments, and requests STAGING activation.

  **Important:** The module calls `main(...)` unconditionally at the bottom, so importing it also starts the workflow. Review the final call's `.edgerc` path, section, contract ID, CSV path, inventory flag, and `dry_run` value before running. Use `dry_run=True` to perform reads and validation without creating or changing properties. With `dry_run=False`, the script makes real Akamai API changes. Logs go to `data/logs/onboarding.log`; run it with `.venv/bin/python bulk_onboard.py` after setup.
- [bulk_onboard copy.py](<./bulk_onboard copy.py>) — Earlier working copy of `bulk_onboard.py` kept for reference.
- [onboard.py](./onboard.py) — Minimal single-property onboarding example: creates a property with a hardcoded configuration and a CCM certificate request (ENHANCED_TLS, RSA 2048). Template/scratch script — edit the hardcoded values before use.

### Edge Hostname updates

- [modify_ehns.py](./modify_ehns.py) — Bulk-updates a field on Edge Hostnames (e.g. `slotNumber`, `productId`, `ipVersionBehavior`) from `data/input/ehns.csv` (columns: `ehn, old data, new data`). Validates the current value before patching, runs with a thread pool + retries, and writes results to `data/output/updated_ehns.txt`, then prints updated vs. failed EHNs. Configure the `EHN_updater(...)` call at the bottom (`.edgerc` path, switch key, email, comments, `update_field`).

### EdgeDNS updates

- [modify_edgedns.py](./modify_edgedns.py) — Bulk-edits secondary EdgeDNS zones listed in `data/input/edge_zones.txt`; removes specified master IPs from each zone's settings (e.g. decommissioned DNS masters). Writes results to `data/output/updated_edns.txt` and `data/output/no_update_edns_required.txt` and prints an updated/no-change/failed summary. Configure the `EDGEDNS_updater(...)` call at the bottom (switch key, IPs to remove, change comments).

### Behavior injection / removal

- [behavior_injection.py](./behavior_injection.py) — Injects a behavior (e.g. `datastream`) into a list of configurations via [configurations.py](./configurations.py), creates new versions, and activates to STAGING and/or PRODUCTION. Includes helpers to resume from a saved pickle (`activate_stg`, `activate_only_stg`, `activate_prod`).
- [remove_adv_mtd.py](./remove_adv_mtd.py) — Removes/handles `advanced` (advanced metadata) behaviors on configurations from `data/input/config_list.txt`, creates/updates new versions, activates them, and dumps the run state to `del.json`.

### Audits (read-only)

Each of these fetches the production rule trees for the configurations in `data/input/config_list.txt` (or a whole account in bulk mode) and walks every rule/behavior:

- [ss_sr_ohd_audit.py](./ss_sr_ohd_audit.py) — Audits for **Site Shield (ss)**, **SureRoute (sr)**, and **Origin Health Detection (ohd)**, both as native behaviors and inside advanced-metadata XML.
- [true_client_ip_audit.py](./true_client_ip_audit.py) — Audits `origin` behaviors for `enableTrueClientIp` / `trueClientIpHeader` settings.
- [download_xml_and_json.py](./proven_scritps/download_xml_and_json.py) — Downloads each configuration's rule tree as both JSON and XML (saved under `data/logs/<timestamp>/`). Review the hardcoded `.edgerc` path and account switch key, then run `python proven_scritps/download_xml_and_json.py` from the repository root. The audit and report steps are currently disabled.
- [origins_audit.py](./proven_scritps/origins_audit.py) — Downloads hostnames and JSON rules and writes `origins_report_YYYYMMDD_HHMMSS.csv` in the run's `data/logs/<timestamp>/` folder, printing its path to the console. After the report is written successfully, the run's downloaded `config_json/` folder is deleted. Each row is a potentially applicable native origin behavior, including inherited rule criteria and the rule path. A definite hostname match replaces all earlier origins for that hostname; later conditional origins remain alongside it. `conditional` means that request criteria or an unsupported hostname match cannot be determined from the hostname alone, so these rows are candidates rather than definitive origins. NetStorage download domains and unresolved origin variables are reported as configured; empty origin hostnames are flagged as `not configured`. Advanced metadata is not interpreted. Run from the repository root with `python proven_scritps/origins_audit.py --edgerc ~/.edgerc --switch-key ACCOUNT_SWITCH_KEY --section SECTION`. The script checks that the specified or default `.edgerc` file and section exist before starting.

### Project-specific

- [dinners.py](./dinners.py) — "Dinners" migration analysis: extracts origin/datacenter/GTM environment data from rule trees and advanced metadata via [dinners_migration.py](./dinners_migration.py).

## Proven scripts

- [proven_scritps/extract_advanced_behaviors.py](./proven_scritps/extract_advanced_behaviors.py) — Extracts and deduplicates (hashes) all `advanced` behaviors across an account's configurations, optionally exporting to Excel (`openpyxl`).
- [proven_scritps/dns zone migrations/](<./proven_scritps/dns zone migrations>) — Complete GoDaddy/BIND → Akamai EdgeDNS zone migration and comparison tooling (`migrate.py`, `dns_compare.py`, `bind_source.py`, `edns_client.py`). See its own [README.md](<./proven_scritps/dns zone migrations/README.md>) and companion docs in that folder.

## Data conventions

- **Inputs** (`data/input/`):
  - `config_list.txt` — one property/configuration name per line (used by audits, behavior injection, removal scripts).
  - `onboarding.csv` — bulk onboarding requests (see header above).
  - `ehns.csv` — EHN change requests (`ehn, old data, new data`).
  - `edge_zones.txt` — one DNS zone per line.
- **Logs** (`data/logs/`): each `Configuration` run creates a `<unix-timestamp>/` folder containing per-config JSON/XML rule trees, a debug log, and `configurations_data.pkl` (pickled run state used to resume interrupted runs).
- **Outputs** (`data/output/`): plain-text result lists (`updated_edns.txt`, `no_update_edns_required.txt`, `updated_ehns.txt`).

## Tests

```bash
.venv/bin/python -m unittest tests.test_bulk_onboard_rate_limit
```

The current test module is not in sync with the onboarding implementation: it
references `OnboardingRequestError` and `build_current_onboarded_hostnames`,
which are not defined in [bulk_onboard.py](./bulk_onboard.py), and its retry
expectation differs from [connection.py](./connection.py). The command currently
fails; update the tests or implementation before treating this suite as a
passing verification.

## Notes & caveats

- Most runnable scripts configure themselves through **hardcoded values** (edgerc path, switch key, contract/group IDs, emails, comments) near the top or in the main block — review and edit these before every run.
- Activation emails and peer-reviewer/customer fields default to internal Akamai addresses; update them per change ticket.
- Scripts that create or activate property versions make **real changes** to production accounts. Audit scripts are read-only.
