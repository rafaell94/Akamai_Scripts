"""
Generic zone migrator.

Orchestrates migration of zones from any source to Akamai EdgeDNS.
Handles zone conflict resolution and record change management.
"""

import logging
import sys
from typing import List, Optional

from zone_models import DnsZone, ZoneMigrationPlan
from zone_source import ZoneSource
from zone_comparator import ZoneComparator
from edns_client import EdgeDNSClient


class ZoneMigrator:
    """Generic zone migration orchestrator."""
    
    def __init__(self, source: ZoneSource, edns_client: EdgeDNSClient,
                 contract_id: str = "", group_id: Optional[int] = None,
                 dry_run: bool = False):
        self.source = source
        self.edns = edns_client
        self.contract_id = contract_id
        self.group_id = group_id
        self.dry_run = dry_run
        self.logger = logging.getLogger(self.__class__.__name__)
        self.comparator = ZoneComparator()
    
    def migrate(self, zones: List[DnsZone]) -> dict:
        """
        Migrate zones to EdgeDNS.

        Returns:
            Stats dict with zones_created, zones_skipped, records_migrated, etc.
        """
        stats = {
            'zones_processed': len(zones),
            'zones_created': 0,
            'zones_updated': 0,
            'zones_skipped': 0,
            'zones_failed': 0,
            'records_created': 0,
            'errors': [],
            'zones': []  # Per-zone details
        }

        for zone in zones:
            self.logger.info(f"\n{'='*70}")
            self.logger.info(f"Processing zone: {zone.name}")
            self.logger.info(f"{'='*70}")

            zone_stats = {
                'name': zone.name,
                'status': 'unknown',
                'records_added': [],
                'records_modified': [],
                'records_deleted': [],
                'error': None
            }

            try:
                if not self._migrate_zone(zone, stats, zone_stats):
                    stats['zones_failed'] += 1
                    zone_stats['status'] = 'failed'
            except Exception as e:
                self.logger.error(f"Exception migrating zone: {e}")
                stats['zones_failed'] += 1
                zone_stats['status'] = 'failed'
                zone_stats['error'] = str(e)
                stats['errors'].append(f"{zone.name}: {str(e)}")

            stats['zones'].append(zone_stats)

        return stats
    
    def _migrate_zone(self, zone: DnsZone, stats: dict, zone_stats: dict) -> bool:
        """Migrate a single zone."""
        self.logger.info(f"Zone '{zone.name}': {len(zone.records)} records from {zone.source}")

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would process zone")
            stats['zones_skipped'] += 1
            zone_stats['status'] = 'skipped'
            return True

        # Check if zone exists
        zone_exists = self.edns.zone_exists(zone.name)

        if not zone_exists:
            # New zone: create and migrate records
            return self._migrate_new_zone(zone, stats, zone_stats)
        else:
            # Existing zone: compare and prompt/update
            return self._handle_existing_zone(zone, stats, zone_stats)
    
    def _migrate_new_zone(self, zone: DnsZone, stats: dict, zone_stats: dict) -> bool:
        """Migrate a new zone (doesn't exist in Akamai)."""
        self.logger.info(f"Creating new zone '{zone.name}'...")

        # Create zone
        if not self.edns.create_zone(zone.name, self.contract_id, self.group_id):
            self.logger.error(f"Failed to create zone")
            return False

        # Get records to migrate
        recordsets = self._zone_to_recordsets(zone)
        if not recordsets:
            self.logger.info(f"No records to migrate")
            stats['zones_created'] += 1
            zone_stats['status'] = 'created'
            return True

        self.logger.info(f"Migrating {len(recordsets)} recordsets...")

        # Build changes (all new)
        changes = {'to_add': recordsets, 'to_update': [], 'to_delete': []}

        # Apply via changelist
        if self.edns.apply_changes(zone.name, changes):
            self.logger.info(f"✓ Zone migration complete")
            stats['zones_created'] += 1
            stats['records_created'] += len(recordsets)
            zone_stats['status'] = 'created'
            zone_stats['records_added'] = [f"{r['name']} {r['type']}" for r in recordsets]
            return True
        else:
            self.logger.error(f"Failed to apply changes")
            return False
    
    def _handle_existing_zone(self, zone: DnsZone, stats: dict, zone_stats: dict) -> bool:
        """Handle zone that already exists in Akamai."""
        self.logger.info(f"Zone already exists in Akamai")

        # Get current records
        current = self.edns.get_current_records(zone.name)
        is_auth = self.edns.is_authoritative(zone.name)

        self.logger.info(f"Akamai is {'authoritative' if is_auth else 'not authoritative'}")

        # Build plan
        plan = self.comparator.compare_zones(zone.name, current, zone, is_auth)

        if not plan.has_changes:
            self.logger.info(f"✓ No changes needed")
            stats['zones_skipped'] += 1
            zone_stats['status'] = 'skipped'
            return True

        self.logger.info(f"Changes: +{len(plan.changes['to_add'])} "
                        f"~{len(plan.changes['to_update'])} "
                        f"-{len(plan.changes['to_delete'])}")

        if is_auth:
            # Prompt user
            if not self._prompt_for_changes(zone.name, plan):
                stats['zones_skipped'] += 1
                zone_stats['status'] = 'skipped'
                return True

        # Apply changes
        if self.edns.apply_changes(zone.name, plan.changes):
            self.logger.info(f"✓ Changes applied")
            stats['zones_updated'] += 1
            stats['records_created'] += plan.total_changes
            zone_stats['status'] = 'updated'
            zone_stats['records_added'] = [f"{r['name']} {r['type']}" for r in plan.changes['to_add']]
            zone_stats['records_modified'] = [
                f"{c['current']['name']} {c['current']['type']}: {c['current']['rdata']} → {c['new']['rdata']}"
                for c in plan.changes['to_update']
            ]
            zone_stats['records_deleted'] = [f"{r['name']} {r['type']}" for r in plan.changes['to_delete']]
            return True
        else:
            self.logger.error(f"Failed to apply changes")
            return False
    
    def _prompt_for_changes(self, zone: str, plan: ZoneMigrationPlan) -> bool:
        """Prompt user for approval of changes (if authoritative)."""
        self.logger.warning(f"\n⚠ Akamai is authoritative. Review changes:")
        
        approved = {'to_add': [], 'to_update': [], 'to_delete': []}
        
        # Additions
        for record in plan.changes['to_add']:
            self.logger.info(f"\n[ADD] {record['name']} {record['type']}")
            self.logger.info(f"  RDATA: {record['rdata']}")
            if self._prompt_yes_no("Approve? "):
                approved['to_add'].append(record)
        
        # Updates
        for change in plan.changes['to_update']:
            curr = change['current']
            new = change['new']
            self.logger.info(f"\n[UPDATE] {new['name']} {new['type']}")
            self.logger.info(f"  Current: {curr.get('rdata')}")
            self.logger.info(f"  New:     {new['rdata']}")
            if self._prompt_yes_no("Approve? "):
                change_copy = dict(change)
                approved['to_update'].append(change_copy)
        
        # Deletions
        for record in plan.changes['to_delete']:
            self.logger.info(f"\n[DELETE] {record['name']} {record['type']}")
            self.logger.info(f"  RDATA: {record.get('rdata')}")
            if self._prompt_yes_no("Approve? "):
                approved['to_delete'].append(record)
        
        # Update plan with approved changes
        plan.changes = approved
        return plan.has_changes
    
    @staticmethod
    def _prompt_yes_no(prompt: str) -> bool:
        """Prompt user for yes/no response."""
        while True:
            response = input(f"{prompt} (y/n): ").strip().lower()
            if response in ('y', 'yes'):
                return True
            elif response in ('n', 'no'):
                return False
    
    @staticmethod
    def _zone_to_recordsets(zone: DnsZone) -> List[dict]:
        """Convert DnsZone records to recordset format."""
        recordsets_by_key = {}
        
        for record in zone.records:
            # Skip SOA and NS (managed by Akamai)
            if record.record_type in ("SOA", "NS", "RRSIG", "DNSKEY", "NSEC3PARAM", "NSEC3"):
                continue
            
            key = record.key()
            
            if key not in recordsets_by_key:
                recordsets_by_key[key] = {
                    'name': record.name.rstrip('.'),
                    'type': record.record_type,
                    'ttl': record.ttl,
                    'rdata': []
                }
            
            recordsets_by_key[key]['rdata'].extend(record.rdata)
        
        return list(recordsets_by_key.values())
