# DNS Zone Migration Suite - Architecture Guide

## Overview

The DNS Zone Migration Suite is a modular framework for migrating DNS zones from multiple sources (GoDaddy, MarkMonitor, Infoblox) to Akamai EdgeDNS.

**Key Principle**: Separate concerns into reusable components that can be mixed and matched for different migration scenarios.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                  Zone Source (Abstract)                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │   GoDaddy    │  │ MarkMonitor  │  │  Infoblox    │     │
│  │  (File-based)│  │ (API-based)  │  │ (File-based) │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────┘
           │
           │ Produces DnsZone objects
           ▼
┌─────────────────────────────────────────────────────────────┐
│              Zone Models (Canonical Format)                 │
│  - DnsRecord                                                │
│  - DnsZone                                                  │
│  - ZoneMigrationPlan                                        │
└─────────────────────────────────────────────────────────────┘
           │
           │ Zones + Current Records
           ▼
┌─────────────────────────────────────────────────────────────┐
│            Zone Comparator (Change Detection)               │
│  - Compares current vs new records                          │
│  - Builds migration plan with changes                       │
└─────────────────────────────────────────────────────────────┘
           │
           │ Migration Plan
           ▼
┌─────────────────────────────────────────────────────────────┐
│          Zone Migrator (Orchestration)                      │
│  - Handles new zones                                        │
│  - Prompts for existing zones (if authoritative)            │
│  - Forces updates (if not authoritative)                    │
└─────────────────────────────────────────────────────────────┘
           │
           │ Apply Changes
           ▼
┌─────────────────────────────────────────────────────────────┐
│           EdgeDNS Client (API Wrapper)                      │
│  - Zone CRUD operations                                     │
│  - Changelist workflow                                      │
│  - Record add/delete/update                                 │
└─────────────────────────────────────────────────────────────┘
```

## Core Components

### 1. Zone Models (`zone_models.py`)

**Purpose**: Define canonical DNS data structures independent of source format.

**Classes**:
- `DnsRecord`: Single DNS record (A, MX, CNAME, etc.)
- `DnsZone`: Collection of records for a domain
- `ZoneMigrationPlan`: Plan showing what changes needed

**Why**: All sources convert to these models, so core logic is source-agnostic.

### 2. Zone Source (`zone_source.py`)

**Purpose**: Abstract base class for DNS zone data sources.

**Interface**:
```python
class ZoneSource(ABC):
    def read_zones(self) -> List[DnsZone]: pass
    def validate_zones(self, zones: List[DnsZone]) -> bool: pass
```

**Why**: New sources (MarkMonitor, Infoblox) simply extend this class with their specific logic.

### 3. Zone Comparator (`zone_comparator.py`)

**Purpose**: Compare current and new records, identify changes needed.

**Key Method**:
```python
def compare_zones(self, zone_name, current_records, new_zone, 
                  is_akamai_authoritative) -> ZoneMigrationPlan
```

**Why**: Centralized change detection logic reused by all migration types.

### 4. Zone Migrator (`zone_migrator.py`)

**Purpose**: Generic orchestration of migration workflow.

**Workflow**:
1. Check if zone exists
2. If new: create zone → migrate records
3. If existing:
   - If Akamai authoritative: prompt user for each change
   - If not authoritative: auto-apply changes
4. Submit all changes via changelist

**Why**: Business logic for handling zone conflicts is independent of source.

### 5. EdgeDNS Client (`edns_client.py`)

**Purpose**: Clean wrapper around EDNS API for migration operations.

**Methods**:
- `zone_exists()`, `is_authoritative()`, `get_current_records()`
- `create_zone()`, `delete_zone()`
- `apply_changes()` (uses changelist workflow)

**Why**: Migration code stays clean by using high-level client methods.

### 6. GoDaddy Source (`godaddy_source.py`)

**Purpose**: Implements `ZoneSource` for GoDaddy BIND-format files.

**Implements**:
- Parse .txt files in BIND zone format
- Convert to DnsZone objects
- Normalize record data (TTLs, trailing dots, etc.)

**Why**: Source-specific parsing logic isolated in one file.

## Adding New Source (e.g., MarkMonitor)

### Step 1: Create MarkMonitor Source Class

```python
# markmonitor_source.py
from zone_source import ZoneSource
from zone_models import DnsZone, DnsRecord

class MarkMonitorZoneSource(ZoneSource):
    def __init__(self, api_key: str, api_secret: str):
        super().__init__("MarkMonitor")
        self.api_key = api_key
        self.api_secret = api_secret
    
    def read_zones(self) -> List[DnsZone]:
        """Fetch zones from MarkMonitor API"""
        # Connect to MarkMonitor API
        # Fetch zones and records
        # Convert to DnsZone format
        # Return list
        pass
```

### Step 2: Use Generic Migrator

```python
# migrate_from_markmonitor.py
from markmonitor_source import MarkMonitorZoneSource
from zone_migrator import ZoneMigrator
from edns_client import EdgeDNSClient

source = MarkMonitorZoneSource(api_key, api_secret)
edns_client = EdgeDNSClient(edgerc_path)
migrator = ZoneMigrator(source, edns_client, contract_id, group_id)
stats = migrator.migrate(zones)
```

**That's it!** No need to rewrite:
- Comparison logic
- Change detection
- Zone conflict handling
- Changelist workflow
- Orchestration

### Step 3: Extend if Needed

If MarkMonitor needs special handling:

```python
class MarkMonitorMigrator(ZoneMigrator):
    def _migrate_zone(self, zone, stats):
        # Custom logic here
        # Can call parent methods: super()._migrate_zone()
        pass
```

## Usage Patterns

### File-based Migration (GoDaddy, Infoblox)

1. Export files from source
2. Call migrator with file path
3. Tool handles rest

```bash
python3 migrate_from_godaddy.py --input ./zones --contract-id abc123
```

### API-based Migration (MarkMonitor)

1. Provide API credentials
2. Tool fetches zones automatically
3. Same workflow as file-based

```bash
python3 migrate_from_markmonitor.py --api-key KEY --api-secret SECRET
```

## Key Design Benefits

1. **Separation of Concerns**
   - Source extraction (godaddy_source.py)
   - Change detection (zone_comparator.py)
   - Workflow orchestration (zone_migrator.py)
   - API integration (edns_client.py)

2. **Code Reuse**
   - Zone conflict handling works for all sources
   - Changelist workflow used by all sources
   - Comparison logic independent of source

3. **Testability**
   - Mock Zone Sources for testing
   - Test Zone Comparator independently
   - Test Migrator without API calls (dry-run)

4. **Extensibility**
   - Add new sources without touching core logic
   - Override specific methods in migrator if needed
   - Add hooks for custom validation/processing

5. **Maintainability**
   - Each file has single responsibility
   - Clear interfaces between components
   - Easy to debug/fix issues

## Future Migrations

### MarkMonitor (API-based)

```python
class MarkMonitorZoneSource(ZoneSource):
    def read_zones(self) -> List[DnsZone]:
        # Call MarkMonitor API
        # Parse API response
        # Return DnsZone objects
```

### Infoblox (File-based)

```python
class InfobloxZoneSource(ZoneSource):
    def read_zones(self) -> List[DnsZone]:
        # Parse Infoblox export format
        # Extract zones and records
        # Return DnsZone objects
```

Both use the same `ZoneMigrator` and workflow!

## Testing

### Test Individual Components

```python
# Test parser independently
source = GoDaddyZoneSource("./test_zones")
zones = source.read_zones()
assert len(zones) == 2

# Test comparator independently
plan = comparator.compare_zones("example.com", current, new, False)
assert len(plan.changes['to_add']) == 3

# Test migrator in dry-run
migrator = ZoneMigrator(source, edns_client, dry_run=True)
stats = migrator.migrate(zones)  # No API calls made
```

### Test with Real API

```python
migrator = ZoneMigrator(source, edns_client, dry_run=False)
stats = migrator.migrate(zones)  # Makes actual API calls
```

## File Structure

```
dns zone migrations/
├── __init__.py
├── zone_models.py          # Core data models
├── zone_source.py          # Abstract base for sources
├── zone_comparator.py      # Change detection logic
├── zone_migrator.py        # Migration orchestrator
├── edns_client.py          # EdgeDNS API wrapper
│
├── godaddy_source.py       # GoDaddy implementation
├── migrate_from_godaddy.py # GoDaddy CLI
│
├── markmonitor_source.py   # (Future) MarkMonitor implementation
├── migrate_from_markmonitor.py
│
├── infoblox_source.py      # (Future) Infoblox implementation
├── migrate_from_infoblox.py
│
└── README_ARCHITECTURE.md  # This file
```

## Migration Checklist for New Source

- [ ] Create `<source>_source.py` extending `ZoneSource`
- [ ] Implement `read_zones()` method
- [ ] Test source independently produces valid `DnsZone` objects
- [ ] Create `migrate_from_<source>.py` CLI using generic `ZoneMigrator`
- [ ] Test with dry-run mode first
- [ ] Test with real API calls
- [ ] Document source-specific options/requirements
