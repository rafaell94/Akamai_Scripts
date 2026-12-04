"""
Zone record comparison and change detection.

Compares current records in Akamai with new records from a source
and builds a migration plan with all necessary changes.
"""

import logging
from typing import List, Dict, Optional

from zone_models import DnsRecord, DnsZone, ZoneMigrationPlan


class ZoneComparator:
    """Compares zones and identifies changes needed."""

    MANAGED_RECORD_TYPES = {"SOA", "NS"}

    @staticmethod
    def _comparison_key(name: str, record_type: str) -> tuple:
        """Normalize values only for matching logic; preserve original data for output."""
        return (name.rstrip('.').lower(), record_type.upper())
    
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def compare_zones(self, zone_name: str, current_records: List[Dict], 
                      new_zone: DnsZone, is_akamai_authoritative: bool) -> ZoneMigrationPlan:
        """
        Compare current and new records to build migration plan.
        
        Args:
            zone_name: Zone name
            current_records: Current records in Akamai (API response format)
            new_zone: New zone with records from source
            is_akamai_authoritative: Whether Akamai is authoritative
            
        Returns:
            ZoneMigrationPlan with identified changes
        """
        # Convert current records to common format
        current_by_key = self._index_records(current_records)
        
        # Convert new records to common format, grouping multi-value records.
        # Key by the name WITHOUT trailing dot so it matches Akamai's recordset
        # names (see _index_records); otherwise every record shows up in both
        # to_add and to_delete and the values get wiped instead of migrated.
        new_by_key = {}
        for record in new_zone.records:
            # Skip Akamai-managed zone metadata and DNSSEC records.
            if record.record_type in self.MANAGED_RECORD_TYPES:
                continue
            name = record.name.rstrip('.')
            key = self._comparison_key(name, record.record_type)
            if key not in new_by_key:
                new_by_key[key] = {
                    'name': name,
                    'type': record.record_type,
                    'ttl': record.ttl,
                    'rdata': []
                }
            new_by_key[key]['rdata'].extend(record.rdata)
        
        # Build plan
        plan = ZoneMigrationPlan(
            zone_name=zone_name,
            zone_exists=bool(current_records),
            is_akamai_authoritative=is_akamai_authoritative
        )
        
        # Find additions and updates
        for key, new_rec in new_by_key.items():
            if key not in current_by_key:
                plan.changes['to_add'].append(new_rec)
            else:
                curr_rec = current_by_key[key]
                if sorted(curr_rec.get('rdata', [])) != sorted(new_rec.get('rdata', [])):
                    print(f"[UPDATE CANDIDATE] {key[0]} {key[1]} | CURRENT={curr_rec.get('rdata')} | NEW={new_rec.get('rdata')}")
                    self.logger.info(
                        "UPDATE candidate for %s %s | current=%s | new=%s",
                        key[0], key[1], curr_rec.get('rdata'), new_rec.get('rdata')
                    )
                    plan.changes['to_update'].append({
                        'current': curr_rec,
                        'new': new_rec
                    })
        
        # Find deletions
        for key, curr_rec in current_by_key.items():
            if key not in new_by_key:
                plan.changes['to_delete'].append(curr_rec)
        
        self.logger.debug(f"Migration plan for '{zone_name}': "
                         f"add={len(plan.changes['to_add'])}, "
                         f"update={len(plan.changes['to_update'])}, "
                         f"delete={len(plan.changes['to_delete'])}")
        
        return plan
    
    @staticmethod
    def _index_records(records: List[Dict]) -> Dict[tuple, Dict]:
        """
        Index records by (name, type) key.

        Args:
            records: List of record dicts

        Returns:
            Dict keyed by (name, type)
        """
        indexed = {}
        for record in records:
            if record['type'] in ZoneComparator.MANAGED_RECORD_TYPES:
                continue
            key = ZoneComparator._comparison_key(record['name'], record['type'])
            indexed[key] = record
        return indexed
