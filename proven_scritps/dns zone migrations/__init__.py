"""
DNS Zone Migration Suite

Modular framework for migrating DNS zones from various sources
(BIND, MarkMonitor, Infoblox, etc.) to Akamai EdgeDNS.

Core Components:
- zone_models: Canonical data models
- zone_source: Abstract base for zone sources
- zone_comparator: Record comparison and change detection
- zone_migrator: Generic migration orchestrator
- edns_client: EdgeDNS API client

Sources:
- bind_source: BIND-format zone file reader

Command-line:
- migrate.py: Unified migration CLI
"""

__version__ = "1.0.0"
__author__ = "Akamai DNS Migration Suite"
