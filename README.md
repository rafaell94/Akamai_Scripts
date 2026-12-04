# akam-v2 — Akamai Automation Scripts

A collection of Python scripts for automating Akamai {OPEN} API tasks: bulk property onboarding, configuration auditing/modification, Edge Hostname (EHN) updates, EdgeDNS zone management, and advanced-metadata (XML) parsing.

All scripts authenticate through the Akamai EdgeGrid library using a local `.edgerc` credentials file (by default `/Users/rlopezso/.edgerc`), optionally with an account switch key and a named `.edgerc` section.

## Prerequisites

- Python 3.9+
- An `.edgerc` file with valid Akamai API credentials
- Dependencies:

```bash
pip install requests edgegrid-python lxml tqdm tldextract urllib3 openpyxl
```

## Repository layout

```
akam-v2/
├── *.py                  # API client modules + workflow/audit scripts (see below)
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

- [bulk_onboard.py](./bulk_onboard.py) — Bulk hostname onboarding driven by `data/input/onboarding.csv` (columns: `group_id, cert_id, config_name, config_source, hostname, origin, sec_conf_name, sec_pol_name`). Flow:
  1. Reads the CSV and builds the list of hostnames already onboarded in the group/contract.
  2. Skips already-onboarded hosts.
  3. Validates remaining hosts against the Domain Validation API ([dom.py](./dom.py)).
  4. (Onboarding step) Adds hostnames + origins to the target property's rule tree and hostname list, creating a new version.
  Logs to `data/logs/onboarding.log` and prints a summary of already-onboarded / invalid hosts. Edit the `edgerc`, `section`, and `contract_id` constants at the top before running. Run with `python bulk_onboard.py`.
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
- [download_xml_and_json.py](./download_xml_and_json.py) — Downloads each configuration's rule tree as both JSON and XML (saved under `data/logs/<timestamp>/`) and parses advanced metadata for auditing.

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
python -m unittest tests.test_bulk_onboard_rate_limit
```

Covers the rate-limit/retry handling used by [bulk_onboard.py](./bulk_onboard.py) through [connection.py](./connection.py).

## Notes & caveats

- Most runnable scripts configure themselves through **hardcoded constants** (edgerc path, switch key, contract/group IDs, emails, comments) near the top or in the `if __name__ == "__main__":` block — review and edit these before every run.
- Activation emails and peer-reviewer/customer fields default to internal Akamai addresses; update them per change ticket.
- Scripts that create or activate property versions make **real changes** to production accounts. Audit scripts are read-only.
