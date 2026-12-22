# Origins audit

[`origins_audit.py`](./origins_audit.py) reports potential origins for
property hostnames in an Akamai account. It reads property hostnames and JSON
rule trees through the Property Manager API; it does not change properties.

## Setup

Use Python 3.9 or later and Akamai API credentials with read access to the
account's properties, versions, hostnames, and rule trees. From the repository
root, install this script's dependencies in a virtual environment:

```bash
python3 -m venv "$HOME/venvs/origins-audit"
source "$HOME/venvs/origins-audit/bin/activate"
python -m pip install -r "proven_scritps/origin audit/origins_audit_requirements.txt"
```

The script imports the repository's `core` modules, so keep it in this
repository. Configure an `.edgerc` file, for example:

```ini
[Default]
host = your-api-host
client_token = your-client-token
client_secret = your-client-secret
access_token = your-access-token
```

Keep actual credentials private and do not commit them.

## Run

From the repository root:

```bash
python "proven_scritps/origin audit/origins_audit.py" \
  --edgerc ~/.edgerc \
  --section Default \
  --switch-key ACCOUNT_SWITCH_KEY
```

All options are optional:

| Option | Default | Description |
|---|---|---|
| `--edgerc` | `~/.edgerc` | Credentials file path. |
| `--section` | `Default` | Section in the credentials file; section names are case-sensitive. |
| `--switch-key` | empty | Account switch key. When omitted, the connection can use `account_key` from the selected section. |

Use `--help` to display the available options. The script checks that the
credentials file is readable and the selected section exists before starting.
This check does not verify that credentials are valid or have API permissions.

## Report

The script prints the absolute report path and writes
`data/logs/<run-timestamp>/origins_report_YYYYMMDD_HHMMSS.csv`, relative to the
working directory. The CSV contains:

| Column | Meaning |
|---|---|
| `configuration` | Property name. |
| `hostname` | Property hostname. |
| `origin hostname` | Origin hostname or NetStorage download domain, as configured. |
| `origin status` | `configured` for a literal value, `variable` for a value containing a variable, or `not configured` if empty or missing. This is not a health check. |
| `match` | `hostname match` when the rule path is known to match that hostname; `conditional` when matching depends on other request criteria or cannot be determined. |
| `rule path` | The path to the origin behavior in the rule tree. |
| `inherited criteria` | JSON describing criteria on the rule and its ancestors. |

For each property, the script selects the production version if available,
otherwise staging, otherwise the latest version. Properties without a usable
version are skipped.

Rules are processed in tree order. A later definite match removes earlier
origin candidates for that hostname; later conditional candidates remain.
Conditional rows are possible origins, not a guarantee of the effective
origin for a specific request. Advanced metadata is not interpreted.

The downloaded `config_json/` directory for the run is deleted after the CSV
is written successfully. It is retained if report creation fails. Logs and
the CSV remain in the run directory and may contain account information.
