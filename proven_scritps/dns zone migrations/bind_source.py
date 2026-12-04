"""
BIND DNS zone file source.

Reads BIND-format zone files and converts them
to canonical DnsZone format for migration.
"""

import re
import logging
from pathlib import Path
from typing import List, Optional

from zone_source import ZoneSource
from zone_models import DnsZone, DnsRecord


# Pattern to extract $ORIGIN directive
_ORIGIN_RE = re.compile(r'^\$ORIGIN\s+([a-z0-9._-]+\.?)\s*$', re.IGNORECASE)

# Pattern to match BIND record lines
_RECORD_RE = re.compile(
    r'^([a-z0-9._@-]+|\s+)\s+'     # name
    r'(\d+)\s+'                     # ttl
    r'(IN|in)\s+'                   # class
    r'([A-Z]+)\s+'                  # type
    r'(.*)$',                        # rdata
    re.IGNORECASE
)

# Skip comments and blank lines
_SKIP_RE = re.compile(r'^\s*(;|$)')


class BindZoneSource(ZoneSource):
    """Reads BIND-format zone files."""
    
    def __init__(self, directory: str):
        super().__init__("BIND")
        self.directory = directory
    
    def read_zones(self) -> List[DnsZone]:
        """Read all .txt zone files from directory."""
        dir_path = Path(self.directory)
        
        if not dir_path.is_dir():
            self.logger.error(f"Directory not found: {self.directory}")
            return []
        
        zones: List[DnsZone] = []
        txt_files = sorted(dir_path.glob("*.txt"))
        
        if not txt_files:
            self.logger.warning(f"No .txt files found in {self.directory}")
            return []
        
        for txt_file in txt_files:
            self.logger.info(f"Parsing {txt_file.name}...")
            zone = self._parse_file(str(txt_file))
            if zone:
                zones.append(zone)
        
        return zones
    
    def _parse_file(self, filepath: str) -> Optional[DnsZone]:
        """Parse a single BIND zone file."""
        try:
            path = Path(filepath)
            text = path.read_text(encoding="utf-8", errors="replace")
            
            # Extract zone origin
            zone_origin = self._extract_origin(text.splitlines())
            if not zone_origin:
                zone_origin = path.stem.lower().rstrip(".")
            
            zone = DnsZone(name=zone_origin, source=self.source_name)
            
            # Parse records
            lines = text.splitlines()
            i = 0
            while i < len(lines):
                line = lines[i].rstrip()
                i += 1
                
                # Skip comments and blank lines
                if _SKIP_RE.match(line):
                    continue
                
                # Handle multi-line records (SOA with parentheses)
                if '(' in line and ')' not in line:
                    while i < len(lines) and ')' not in lines[i]:
                        line += " " + lines[i].rstrip()
                        i += 1
                    if i < len(lines):
                        line += " " + lines[i].rstrip()
                        i += 1
                
                # Try to parse as record
                record = self._parse_line(line, zone_origin, zone_origin)
                if record:
                    zone.records.append(record)
            
            if zone.records:
                self.logger.info(f"Zone '{zone.name}': {len(zone.records)} records parsed")
                self._resolve_cname_apex_to_a_record(zone)
                return zone
            else:
                self.logger.warning(f"No records found in {path.name}")
                return None
                
        except Exception as e:
            self.logger.error(f"Failed to parse {filepath}: {e}")
            return None
    
    @staticmethod
    def _extract_origin(lines: List[str]) -> Optional[str]:
        """Extract $ORIGIN directive."""
        for line in lines:
            m = _ORIGIN_RE.match(line)
            if m:
                return m.group(1).lower().rstrip(".")
        return None

    @staticmethod
    def _resolve_cname_apex_to_a_record(zone: 'DnsZone') -> None:
        """Convert CNAME @ records to A records using apex A value.

        When a CNAME points to @ (zone apex), convert it to an A record
        with the same value as the apex A record.
        """
        from zone_models import DnsRecord

        # Find apex A record
        apex_fqdn = f"{zone.name}."
        apex_a = zone.get_record_by_key(apex_fqdn, "A")

        if not apex_a or not apex_a.rdata:
            return  # No apex A record to reference

        # Find and convert CNAME records pointing to zone FQDN (from @ conversion)
        records_to_remove = []
        records_to_add = []

        for record in zone.records:
            if record.record_type == "CNAME" and record.rdata:
                # Check if CNAME points to zone FQDN (converted from @)
                if apex_fqdn in record.rdata:
                    # Convert CNAME to A record with apex A's rdata
                    new_a_record = DnsRecord(
                        name=record.name,
                        record_type="A",
                        ttl=record.ttl,
                        rdata=apex_a.rdata.copy()
                    )
                    records_to_remove.append(record)
                    records_to_add.append(new_a_record)

        # Apply changes
        for record in records_to_remove:
            zone.records.remove(record)
        zone.records.extend(records_to_add)
    
    @staticmethod
    def _parse_line(line: str, zone_origin: str, record_zone_origin: str) -> Optional[DnsRecord]:
        """Parse a single BIND record line."""
        line = line.strip()
        if not line or _SKIP_RE.match(line):
            return None

        m = _RECORD_RE.match(line)
        if not m:
            return None

        name_raw = m.group(1).strip()
        ttl_str = m.group(2)
        rtype = m.group(4).upper()
        rdata_raw = m.group(5).strip()

        if not name_raw or not rtype:
            return None

        # Convert name to FQDN (and lowercase for DNS compatibility)
        if name_raw == "@":
            name = f"{zone_origin}."
        else:
            # Replace @ within a label (e.g. _foo.@ → _foo.zone) before appending zone
            name_raw = re.sub(r'\.@$', '', name_raw).replace('@', zone_origin)
            if not name_raw.endswith("."):
                name = f"{name_raw}.{zone_origin}."
            else:
                name = name_raw

        # Normalize to lowercase (DNS names are case-insensitive)
        name = name.lower()

        try:
            ttl = int(ttl_str)
        except ValueError:
            ttl = 3600

        # Parse rdata
        rdata = BindZoneSource._parse_rdata(rtype, rdata_raw, record_zone_origin)

        if not rdata:
            return None

        return DnsRecord(
            name=name,
            record_type=rtype,
            ttl=ttl,
            rdata=rdata
        )
    
    @staticmethod
    def _parse_rdata(rtype: str, raw: str, zone_origin: str = "") -> List[str]:
        """Parse and normalize rdata based on record type."""
        if not raw:
            return []

        rtype = rtype.upper()

        # Filter placeholder values (GoDaddy parked domains, etc.)
        if raw.strip().lower() == "parked":
            return []

        # SOA: preserve full record
        if rtype == "SOA":
            return [raw.replace("\n", " ").replace("  ", " ").strip()]

        # MX: ensure priority and trailing dot
        if rtype == "MX":
            parts = raw.split(None, 1)
            if len(parts) == 2:
                priority, target = parts
                if not target.endswith("."):
                    target += "."
                return [f"{priority} {target}"]
            return []

        # TXT: handle quoted strings and normalize whitespace
        if rtype == "TXT":
            val = raw.strip()
            if '\t' in val:
                val = val.replace('\t', ' ')
                val = val.strip()
            elif not val.startswith('"'):
                val = f'"{val}"'
            # Collapse doubled outer quotes: ""value"" → "value"
            val = val.strip()
            while val.startswith('""') and val.endswith('""') and len(val) > 4:
                val = val[1:-1]
            return [val]

        # CNAME / NS / PTR: ensure trailing dot, convert @ to zone origin
        if rtype in ("CNAME", "NS", "PTR", "DNAME"):
            target = raw.strip()
            if target == "@":
                if zone_origin:
                    target = f"{zone_origin}."
                else:
                    return ["@"]
            if not target.endswith("."):
                target += "."
            return [target]

        # SRV: normalize spacing, lowercase, ensure trailing dot on target
        if rtype == "SRV":
            parts = raw.split()
            if len(parts) >= 4:
                # Format: priority weight port target (with single spaces, lowercase)
                priority, weight, port, target = parts[0], parts[1], parts[2], parts[3].lower()
                if not target.endswith("."):
                    target += "."
                # Normalize to single spaces between fields
                return [f"{priority} {weight} {port} {target}"]
            return [raw.strip()]

        # Default: return as-is
        return [raw.strip()]
