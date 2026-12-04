"""
Common data models for DNS zone migrations.

Provides canonical representations of DNS zones, records, and changes
that are independent of the source (BIND, MarkMonitor, Infoblox, etc.)
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class DnsRecord:
    """Represents a single DNS record."""
    name: str           # FQDN with trailing dot
    record_type: str    # Uppercase type (A, MX, CNAME, etc.)
    ttl: int            # Time to live in seconds
    rdata: List[str]    # List of rdata values (handles multi-value records)
    
    def key(self) -> tuple:
        """Generate unique key for this record."""
        return (self.name, self.record_type)


@dataclass
class DnsZone:
    """Represents a complete DNS zone."""
    name: str                          # Zone name without trailing dot
    records: List[DnsRecord] = field(default_factory=list)
    source: str = ""                   # Source name (bind, markmonitor, etc.)
    
    def get_record_by_key(self, name: str, rtype: str) -> Optional[DnsRecord]:
        """Get a record by name and type."""
        for record in self.records:
            if record.name == name and record.record_type == rtype:
                return record
        return None


@dataclass
class RecordChange:
    """Represents a single record change (add/update/delete)."""
    action: str         # 'ADD', 'UPDATE', 'DELETE'
    record: DnsRecord   # The record to change
    old_record: Optional[DnsRecord] = None  # For UPDATE actions


@dataclass
class ZoneMigrationPlan:
    """Plan for migrating a zone."""
    zone_name: str
    zone_exists: bool
    is_akamai_authoritative: bool
    changes: Dict = field(default_factory=lambda: {
        'to_add': [],
        'to_update': [],
        'to_delete': []
    })
    
    @property
    def has_changes(self) -> bool:
        """Check if there are any changes."""
        return bool(
            self.changes['to_add'] or 
            self.changes['to_update'] or 
            self.changes['to_delete']
        )
    
    @property
    def total_changes(self) -> int:
        """Total number of changes."""
        return (
            len(self.changes['to_add']) +
            len(self.changes['to_update']) +
            len(self.changes['to_delete'])
        )
