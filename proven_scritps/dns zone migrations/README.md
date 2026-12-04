# DNS Zone Migration Suite - Usage Guide

## Quick Start

### bind to Akamai Migration

#### 1. Export Zones from bind

- Log into bind domain manager
- For each domain, export DNS records in BIND format
- Save to a directory (e.g., `./bind_zones/`)

#### 2. Prepare Akamai Credentials

Ensure `~/.edgerc` contains valid EdgeDNS credentials:

```ini
[default]
client_secret = your_secret
client_token = your_token
access_token = your_access_token
host = akaa-xxxx.luna.akamaiapis.net
```

#### 3. Test with Dry-Run

Simulate without making changes:

```bash
python3 migrate.py --source bind --input ./bind_zones --dry-run --verbose
```

Expected output shows:
- Zones parsed
- Records identified
- Changes that would be applied

#### 4. Run Migration

Apply actual changes:

```bash
python3 migrate.py --source bind --input ./bind_zones \
    --contract-id ctr_1-xxxx \
    --group-id 12345 \
    --verbose
```

#### 5. Verify in EdgeDNS

- Check all zones created
- Verify all records present
- Confirm TTLs match source

## Command Reference

### migrate.py (Unified CLI)

```bash
python3 migrate.py [OPTIONS]

REQUIRED:
  --source, -s {bind,markmonitor,infoblox}
                        Migration source

COMMON OPTIONS:
  --edgerc FILE            Path to .edgerc (default: ~/.edgerc)
  --section NAME           Section in .edgerc (default: default)
  --contract-id ID         Contract ID for zone creation
  --group-id ID            Group ID for zone creation
  --dry-run               Simulate without API calls
  --verbose               Enable debug logging

SOURCE-SPECIFIC OPTIONS:
  [bind]
  --input DIR             Directory with .txt zone files

  [MarkMonitor]
  --api-key KEY           API key
  --api-secret SECRET     API secret

  [Infoblox]
  --input DIR             Directory with export files
  --infoblox-format FMT    Export format (json, csv, etc.)
```

### Examples

**bind migration with dry-run:**
```bash
python3 migrate.py --source bind --input ./zones --dry-run
```

**bind migration with verbose logging:**
```bash
python3 migrate.py --source bind --input ./zones --verbose
```

**MarkMonitor migration (when implemented):**
```bash
python3 migrate.py --source markmonitor --api-key KEY --api-secret SECRET
```

**Infoblox migration (when implemented):**
```bash
python3 migrate.py --source infoblox --input ./exports --infoblox-format json
```

## Zone Conflict Handling

### Scenario 1: Akamai is Authoritative

When Akamai manages the zone (has Akamai nameservers):

```
⚠ Akamai is authoritative for 'example.com'. Review changes:

[ADD] www.example.com A
  RDATA: ['192.0.2.1']
Approve? (y/n): y

[UPDATE] mail.example.com MX
  Current: ['10 mail1.example.com.']
  New:     ['10 mail2.example.com.']
Approve? (y/n): n

[DELETE] old.example.com A
  RDATA: ['192.0.2.99']
Approve? (y/n): y
```

Only approved changes are applied.

### Scenario 2: Akamai is NOT Authoritative

When another provider is authoritative:

```
Akamai is not authoritative
Enforcing input data...
Applying 5 record change(s) for 'example.com'...
✓ Changes applied
```

All changes auto-applied to match source data.

## Record Type Support

| Type | Supported | Notes |
|------|-----------|-------|
| A | ✓ | IPv4 addresses |
| AAAA | ✓ | IPv6 addresses |
| CNAME | ✓ | Canonical names; @ resolved to apex |
| MX | ✓ | Mail exchangers with priority |
| NS | ✓ | Handled by Akamai; skipped in migration |
| TXT | ✓ | Text records (SPF, DKIM, etc.); quoted |
| SOA | ✓ | Start of Authority; skipped |
| SRV | ✓ | Service records |
| CAA | ✓ | Certificate Authority |
| PTR | ✓ | Pointer records |

## Migration Report

After completion:

```
======================================================================
  MIGRATION REPORT — bind → Akamai EdgeDNS
  2026-08-10 18:45:32
======================================================================

Zones:
  Processed: 5
  Created:   4
  Updated:   1
  Skipped:   0
  Failed:    0

Records:
  Created/Updated: 127

======================================================================
```

## Troubleshooting

### "No zones parsed"

- Verify zone files have `.txt` extension
- Check file format is valid BIND (has `$ORIGIN` directive)
- Check file encoding is UTF-8

### "Edgerc not found"

- Run `akamai auth login` to generate credentials
- Or manually create `~/.edgerc`:

```ini
[default]
client_secret = SECRET
client_token = TOKEN
access_token = ACCESS
host = akaa-xxxx.luna.akamaiapis.net
```

### "Zone already exists" during creation

- Zone exists in Akamai but not considered during export
- Script will prompt for changes if Akamai is authoritative
- Or auto-update if not authoritative
- Use `--dry-run` to preview changes first

### "Failed to apply changes"

- Check API response in verbose logs
- Verify contract-id and group-id are correct
- Ensure .edgerc credentials are valid
- Try smaller batch of zones to isolate issue

## Performance

- Small zones (< 50 records): ~ 5-10 seconds
- Medium zones (50-200 records): ~ 20-30 seconds
- Large zones (200+ records): ~ 1 minute

Each zone is processed sequentially. To optimize:

1. **Parallel processing**: Run multiple migration scripts with different zone sets
2. **Batch mode**: Use dry-run to validate all zones first, then run live

## Limitations

1. **One zone per file**: Each `.txt` must contain exactly one zone
2. **No zone history**: Only current records migrated
3. **No DNSSEC**: DNSSEC settings not handled
4. **Interactive mode**: Authoritative zone prompts require terminal
5. **Comment preservation**: Zone comments not migrated

## Advanced

### Dry-Run with Verbose Output

```bash
python3 migrate.py --source bind --input ./zones --dry-run --verbose 2>&1 | tee migration.log
```

### Migrate Single Zone

If directory has one zone file:

```bash
mkdir single_zone
cp zones/example.com.txt single_zone/
python3 migrate.py --source bind --input ./single_zone
```

### Review Changes Only

Use dry-run with verbose to see detailed changes:

```bash
python3 migrate.py --source bind --input ./zones --dry-run --verbose > changes.txt
```

## Integration with Scripts

Use programmatically:

```python
from bind_source import bindZoneSource
from zone_migrator import ZoneMigrator
from edns_client import EdgeDNSClient

# Load zones
source = bindZoneSource("./zones")
zones = source.read_zones()

# Migrate
edns = EdgeDNSClient("~/.edgerc")
migrator = ZoneMigrator(source, edns, contract_id="ctr_1-xxx")
stats = migrator.migrate(zones)

# Check results
if stats['zones_failed'] > 0:
    print(f"Failed: {stats['errors']}")
```

## Next Steps

- See [ARCHITECTURE.md](README_ARCHITECTURE.md) for adding MarkMonitor, Infoblox
- See [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md) for detailed architecture


## Zone Conflict Handling

### Scenario 1: Akamai is Authoritative

When Akamai manages the zone (has Akamai nameservers):

```
⚠ Akamai is authoritative for 'example.com'. Review changes:

[ADD] www.example.com A
  RDATA: ['192.0.2.1']
Approve? (y/n): y

[UPDATE] mail.example.com MX
  Current: ['10 mail1.example.com.']
  New:     ['10 mail2.example.com.']
Approve? (y/n): n

[DELETE] old.example.com A
  RDATA: ['192.0.2.99']
Approve? (y/n): y
```

Only approved changes are applied.

### Scenario 2: Akamai is NOT Authoritative

When another provider is authoritative:

```
Akamai is not authoritative
Enforcing input data...
Applying 5 record change(s) for 'example.com'...
✓ Changes applied
```

All changes auto-applied to match source data.

## Record Type Support

| Type | Supported | Notes |
|------|-----------|-------|
| A | ✓ | IPv4 addresses |
| AAAA | ✓ | IPv6 addresses |
| CNAME | ✓ | Canonical names; @ resolved to apex |
| MX | ✓ | Mail exchangers with priority |
| NS | ✓ | Handled by Akamai; skipped in migration |
| TXT | ✓ | Text records (SPF, DKIM, etc.); quoted |
| SOA | ✓ | Start of Authority; skipped |
| SRV | ✓ | Service records |
| CAA | ✓ | Certificate Authority |
| PTR | ✓ | Pointer records |

## Migration Report

After completion:

```
======================================================================
  MIGRATION REPORT — bind → Akamai EdgeDNS
  2026-08-10 18:45:32
======================================================================

Zones:
  Processed: 5
  Created:   4
  Updated:   1
  Skipped:   0
  Failed:    0

Records:
  Created/Updated: 127

======================================================================
```

## Troubleshooting

### "No zones parsed"

- Verify zone files have `.txt` extension
- Check file format is valid BIND (has `$ORIGIN` directive)
- Check file encoding is UTF-8

### "Edgerc not found"

- Run `akamai auth login` to generate credentials
- Or manually create `~/.edgerc`:

```ini
[default]
client_secret = SECRET
client_token = TOKEN
access_token = ACCESS
host = akaa-xxxx.luna.akamaiapis.net
```

### "Zone already exists" during creation

- Zone exists in Akamai but not considered during export
- Script will prompt for changes if Akamai is authoritative
- Or auto-update if not authoritative
- Use `--dry-run` to preview changes first

### "Failed to apply changes"

- Check API response in verbose logs
- Verify contract-id and group-id are correct
- Ensure .edgerc credentials are valid
- Try smaller batch of zones to isolate issue

## Performance

- Small zones (< 50 records): ~ 5-10 seconds
- Medium zones (50-200 records): ~ 20-30 seconds
- Large zones (200+ records): ~ 1 minute

Each zone is processed sequentially. To optimize:

1. **Parallel processing**: Run multiple migration scripts with different zone sets
2. **Batch mode**: Use dry-run to validate all zones first, then run live

## Limitations

1. **One zone per file**: Each `.txt` must contain exactly one zone
2. **No zone history**: Only current records migrated
3. **No DNSSEC**: DNSSEC settings not handled
4. **Interactive mode**: Authoritative zone prompts require terminal
5. **Comment preservation**: Zone comments not migrated

## Advanced

### Dry-Run with Verbose Output

```bash
python3 migrate_from_bind.py \
    --input ./zones \
    --dry-run \
    --verbose 2>&1 | tee migration.log
```

### Migrate Single Zone

If directory has one zone file:

```bash
mkdir single_zone
cp zones/example.com.txt single_zone/
python3 migrate_from_bind.py --input ./single_zone
```

### Review Changes Only

Use dry-run with verbose to see detailed changes:

```bash
python3 migrate_from_bind.py \
    --input ./zones \
    --dry-run \
    --verbose > changes.txt
```

## Integration with Scripts

Use programmatically:

```python
from bind_source import bindZoneSource
from zone_migrator import ZoneMigrator
from edns_client import EdgeDNS Client

# Load zones
source = bindZoneSource("./zones")
zones = source.read_zones()

# Migrate
edns = EdgeDNSClient("~/.edgerc")
migrator = ZoneMigrator(source, edns, contract_id="ctr_1-xxx")
stats = migrator.migrate(zones)

# Check results
if stats['zones_failed'] > 0:
    print(f"Failed: {stats['errors']}")
```

## Next Steps

- See [ARCHITECTURE.md](README_ARCHITECTURE.md) for adding MarkMonitor, Infoblox
- See [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md) for detailed architecture
