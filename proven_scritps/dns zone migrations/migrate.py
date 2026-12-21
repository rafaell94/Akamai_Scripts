#!/usr/bin/env python3
"""
Unified DNS Zone Migration CLI

Migrate zones from multiple sources (BIND, MarkMonitor, Infoblox) to Akamai EdgeDNS.
Source is specified via --source parameter.
"""

import sys
import os
import logging
import argparse
from datetime import datetime
from typing import Optional

# Add current directory to path for local module imports
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)


LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"


def print_report(stats: dict, source: str, timestamp: str = "") -> None:
    """Print migration report with per-zone details and save to file."""
    report = []

    report.append(f"\n{'='*70}")
    report.append(f"  MIGRATION REPORT — {source.upper()} → Akamai EdgeDNS")
    report.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"{'='*70}")
    report.append(f"\nZones Summary:")
    report.append(f"  Processed: {stats['zones_processed']}")
    report.append(f"  Created:   {stats['zones_created']}")
    report.append(f"  Updated:   {stats['zones_updated']}")
    report.append(f"  Skipped:   {stats['zones_skipped']}")
    report.append(f"  Failed:    {stats['zones_failed']}")
    report.append(f"\nRecords:")
    report.append(f"  Created/Updated: {stats['records_created']}")

    # Per-zone details grouped by status
    if stats.get('zones'):
        report.append(f"\n{'='*70}")
        report.append("Per-Zone Details:")
        report.append(f"{'='*70}")

        # Group zones by status
        zones_by_status = {}
        for zone in stats['zones']:
            status = zone['status']
            if status not in zones_by_status:
                zones_by_status[status] = []
            zones_by_status[status].append(zone)

        # Display in order: created, updated, skipped, failed
        status_order = ['created', 'updated', 'skipped', 'failed']
        status_labels = {
            'created': '✓ CREATED',
            'updated': '~ UPDATED',
            'skipped': '⊘ SKIPPED',
            'failed': '✗ FAILED'
        }

        for status in status_order:
            if status in zones_by_status:
                zones = zones_by_status[status]
                report.append(f"\n{status_labels[status]} ({len(zones)}):")

                for zone in zones:
                    status_icon = {
                        'created': '✓',
                        'updated': '~',
                        'skipped': '⊘',
                        'failed': '✗'
                    }.get(zone['status'], '?')

                    report.append(f"  {status_icon} {zone['name']}")

                    if zone['error']:
                        report.append(f"      Error: {zone['error']}")

                    if zone['records_added']:
                        report.append(f"      Added ({len(zone['records_added'])}):")
                        for rec in zone['records_added'][:3]:
                            report.append(f"        + {rec}")
                        if len(zone['records_added']) > 3:
                            report.append(f"        ... and {len(zone['records_added']) - 3} more")

                    if zone['records_modified']:
                        report.append(f"      Modified ({len(zone['records_modified'])}):")
                        for rec in zone['records_modified'][:3]:
                            report.append(f"        ~ {rec}")
                        if len(zone['records_modified']) > 3:
                            report.append(f"        ... and {len(zone['records_modified']) - 3} more")

                    if zone['records_deleted']:
                        report.append(f"      Deleted ({len(zone['records_deleted'])}):")
                        for rec in zone['records_deleted'][:3]:
                            report.append(f"        - {rec}")
                        if len(zone['records_deleted']) > 3:
                            report.append(f"        ... and {len(zone['records_deleted']) - 3} more")

    if stats['errors']:
        report.append(f"\n{'='*70}")
        report.append(f"Errors ({len(stats['errors'])}):")
        for error in stats['errors']:
            report.append(f"  - {error}")

    report.append(f"\n{'='*70}\n")

    # Print to console
    report_text = '\n'.join(report)
    print(report_text)

    # Save to file with same timestamp as log file
    if not timestamp:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    summary_file = f"summary_{timestamp}.txt"
    try:
        with open(summary_file, 'w') as f:
            f.write(report_text)
        logger = logging.getLogger("migrate")
        logger.info(f"Summary saved to: {summary_file}")
    except Exception as e:
        print(f"Error saving summary to {summary_file}: {e}")


def build_parser() -> argparse.ArgumentParser:
    """Build command-line argument parser."""
    p = argparse.ArgumentParser(
        description="Migrate DNS zones from multiple sources to Akamai EdgeDNS",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
SOURCES:
  bind         BIND-format zone files
  markmonitor  MarkMonitor API (future)
  infoblox     Infoblox exported zone files (future)

EXAMPLES:
  # BIND zone file migration
  python3 migrate.py --source bind --input ./zones

  # Dry-run
  python3 migrate.py --source bind --input ./zones --dry-run

  # MarkMonitor (when available)
  python3 migrate.py --source markmonitor --api-key KEY --api-secret SECRET
        """
    )
    
    # Source selection
    p.add_argument("--source", "-s", required=True,
                   choices=["bind", "markmonitor", "infoblox"],
                   help="Migration source")
    
    # Common options
    p.add_argument("--edgerc", default="~/.edgerc",
                   help="Akamai .edgerc file (default: ~/.edgerc)")
    p.add_argument("--section", default="default",
                   help="Section in .edgerc (default: default)")
    p.add_argument("--contract-id", default="",
                   help="Akamai contract ID, should not contain the ctr_ portion of it")
    p.add_argument("--group-id", type=int, default=None,
                   help="Akamai group ID")
    p.add_argument("--dry-run", action="store_true",
                   help="Simulate without API calls")
    p.add_argument("--verbose", "-v", action="store_true",
                   help="Enable DEBUG logging")
    
    # BIND options
    p.add_argument("--input", "-i",
                   help="[BIND] Directory with .txt zone files")
    
    # MarkMonitor options (future)
    p.add_argument("--api-key",
                   help="[MarkMonitor] API key")
    p.add_argument("--api-secret",
                   help="[MarkMonitor] API secret")
    
    # Infoblox options (future)
    p.add_argument("--infoblox-format",
                   help="[Infoblox] Export format (json, csv, etc.)")
    
    return p


def validate_bind_args(args) -> bool:
    """Validate BIND-specific arguments."""
    if not args.input:
        print("Error: --input required for bind source")
        return False
    return True


def validate_markmonitor_args(args) -> bool:
    """Validate MarkMonitor-specific arguments."""
    if not args.api_key or not args.api_secret:
        print("Error: --api-key and --api-secret required for markmonitor source")
        return False
    return True


def validate_infoblox_args(args) -> bool:
    """Validate Infoblox-specific arguments."""
    if not args.input:
        print("Error: --input required for infoblox source")
        return False
    return True


def main() -> int:
    """Main entry point."""
    parser = build_parser()
    args = parser.parse_args()

    # Setup logging to file and console with timestamp
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_file = f"migration_{timestamp}.log"

    # File handler
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT))

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG if args.verbose else logging.INFO)
    console_handler.setFormatter(logging.Formatter(LOG_FORMAT))

    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    logger = logging.getLogger("migrate")
    logger.info(f"Log file: {log_file}")

    # Validate edgerc
    edgerc_path = os.path.expanduser(args.edgerc)
    if not os.path.exists(edgerc_path) and not args.dry_run:
        logger.error(f"Edgerc not found: {edgerc_path}")
        return 1

    try:
        # Route to source-specific handler
        if args.source == "bind":
            return _migrate_bind(args, logger, edgerc_path, timestamp)
        elif args.source == "markmonitor":
            return _migrate_markmonitor(args, logger, edgerc_path, timestamp)
        elif args.source == "infoblox":
            return _migrate_infoblox(args, logger, edgerc_path, timestamp)
        else:
            logger.error(f"Unknown source: {args.source}")
            return 1

    except Exception as e:
        logger.error(f"Migration failed: {e}", exc_info=args.verbose)
        return 1


def _migrate_bind(args, logger, edgerc_path: str, timestamp: str) -> int:
    """Migrate from BIND zone files."""
    # Validate args
    if not validate_bind_args(args):
        return 1
    
    from zone_migrator import ZoneMigrator
    from bind_source import BindZoneSource
    from edns_client import EdgeDNSClient
    
    logger.info(f"Reading zones from: {args.input}")
    source = BindZoneSource(args.input)
    zones = source.read_zones()
    
    if not zones:
        logger.error("No zones parsed")
        return 1
    
    logger.info(f"Parsed {len(zones)} zone(s)")
    
    if args.dry_run:
        logger.info("[DRY-RUN MODE] - No changes will be made")
    
    # Create migrator
    edns_client = EdgeDNSClient(edgerc_path, args.section)
    migrator = ZoneMigrator(
        source=source,
        edns_client=edns_client,
        contract_id=args.contract_id,
        group_id=args.group_id,
        dry_run=args.dry_run
    )
    
    # Run migration
    logger.info("Starting migration...\n")
    stats = migrator.migrate(zones)
    
    # Print report
    print_report(stats, "BIND", timestamp)
    
    return 0 if stats['zones_failed'] == 0 else 1


def _migrate_markmonitor(args, logger, edgerc_path: str, timestamp: str) -> int:
    """Migrate from MarkMonitor."""
    # Validate args
    if not validate_markmonitor_args(args):
        return 1
    
    logger.info("MarkMonitor source not yet implemented")
    logger.info("To implement:")
    logger.info("  1. Create MarkMonitorZoneSource(ZoneSource)")
    logger.info("  2. Implement read_zones() to fetch from API")
    logger.info("  3. Return List[DnsZone] objects")
    
    print("""
MarkMonitor Migration Not Yet Implemented

To add MarkMonitor support, create:
  
  class MarkMonitorZoneSource(ZoneSource):
      def __init__(self, api_key: str, api_secret: str):
          super().__init__("MarkMonitor")
          self.api_key = api_key
          self.api_secret = api_secret
      
      def read_zones(self) -> List[DnsZone]:
          # Connect to MarkMonitor API
          # Fetch zones and records
          # Return List[DnsZone]
          pass

Then this CLI will automatically work with the generic ZoneMigrator!
    """)
    
    return 1


def _migrate_infoblox(args, logger, edgerc_path: str, timestamp: str) -> int:
    """Migrate from Infoblox."""
    # Validate args
    if not validate_infoblox_args(args):
        return 1
    
    logger.info("Infoblox source not yet implemented")
    logger.info("To implement:")
    logger.info("  1. Create InfobloxZoneSource(ZoneSource)")
    logger.info("  2. Implement read_zones() to parse files")
    logger.info("  3. Return List[DnsZone] objects")
    
    print("""
Infoblox Migration Not Yet Implemented

To add Infoblox support, create:
  
  class InfobloxZoneSource(ZoneSource):
      def __init__(self, input_dir: str):
          super().__init__("Infoblox")
          self.input_dir = input_dir
      
      def read_zones(self) -> List[DnsZone]:
          # Parse Infoblox export files
          # Extract zones and records
          # Return List[DnsZone]
          pass

Then this CLI will automatically work with the generic ZoneMigrator!
    """)
    
    return 1


if __name__ == "__main__":
    sys.exit(main())
