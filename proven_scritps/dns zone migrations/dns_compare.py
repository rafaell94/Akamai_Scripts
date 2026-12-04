#!/usr/bin/env python3
"""
DNS Comparison Tool

Compare DNS responses between the current authoritative nameservers (internet)
and Akamai EdgeDNS nameservers.

IMPORTANT: This tool loads ORIGINAL zone file records WITHOUT transformations.
This allows you to detect when records changed during migration.

Example:
  - Zone file:   www  CNAME  @
  - Internet NS: www  CNAME  centerstreetws.com.  (original)
  - Akamai NS:   www  A      192.0.2.x  (migrated/transformed)
  - Comparison: Shows DIFF (records are different!)

This proves the migration successfully transformed the records, or it shows if
the migration didn't complete properly.

RECORDS FILTERING & DEDUPLICATION
─────────────────────────────────

Records may be excluded from comparison for the following reasons:

  1. **SOA Records Skipped** — SOA (Start Of Authority) records are zone 
     management metadata, not user-facing DNS data, so they're excluded.
  
  2. **Duplicate Name+Type** — If a zone file contains the same record name 
     and type multiple times (common in BIND exports), only one is tested. 
     This is why "records parsed" > "unique records tested".
     Example: If zone file has both "www.example.com A" entries, only one 
     query is issued.
  
  3. **Zones Without Nameservers** — If the script cannot discover either:
     - Internet NS (via DNS NS query), or
     - Akamai NS (via API recordsets or zone settings)
     then the entire zone is skipped with a warning.
  
  4. **Comparison Skipped Per-Zone** — If a zone cannot provide both 
     internet and Akamai nameservers, no records in that zone are compared.

SOURCES
─────────────────────────────────────────────────────────────────────────────
  bind      - Records to test come from BIND-format zone files (--input dir)
  infoblox  - Records to test come from Infoblox exported zone files (--input dir)
  akamai    - Records to test are fetched directly from the Akamai EdgeDNS API

For all sources, the Akamai nameservers are fetched via the Akamai API and the
current authoritative (internet) nameservers are resolved from public DNS.
"""

import os
import re
import sys
import logging
import argparse
from datetime import datetime
from typing import Dict, List, NamedTuple, Optional, Tuple

# Add current directory for local module imports, and repo root for edns/connection
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
for _p in (_HERE, _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

LOG_FORMAT = "%(message)s"

# Record types that are zone-internal and should not be compared
# SOA and NS are zone management metadata, not user-facing DNS records
_SKIP_TYPES = {"SOA", "NS", "DNSKEY", "RRSIG", "NSEC3", "NSEC3PARAM"}

# Default public resolver used to look up authoritative nameservers
_DEFAULT_RESOLVER = "8.8.8.8"


# ─────────────────────────────────────────────────────────────────────────────
# Data model
# ─────────────────────────────────────────────────────────────────────────────

class RecordResult(NamedTuple):
    name: str
    rtype: str
    internet_ns: str
    akamai_ns: str
    internet_response: List[str]
    akamai_response: List[str]
    status: str   # "OK" | "DIFF" | "ERROR"
    error: str


# ─────────────────────────────────────────────────────────────────────────────
# DNS query helpers
# ─────────────────────────────────────────────────────────────────────────────

def _dig(
    nameserver: str,
    name: str,
    rtype: str,
    timeout: int = 5,
    recursive: bool = False,
    follow_referrals: bool = False,
    _referral_depth: int = 0,
) -> List[str]:
    import subprocess

    fqdn = name.rstrip(".") + "."

    cmd = [
        "dig",
        f"@{nameserver.rstrip('.')}",
        fqdn,
        rtype.upper(),
        "+recurse" if recursive else "+norecurse",
        f"+time={timeout}",
        "+tries=1",
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 2)
        # print(f"dig command: {' '.join(cmd)}")
        # print(f"dig stdout: {result.stdout}")
        # print(nameserver)
    except subprocess.TimeoutExpired:
        raise TimeoutError(f"DNS query timed out: {nameserver} {fqdn} {rtype}")
    except FileNotFoundError:
        raise RuntimeError("'dig' command not found; install bind-utils or dnsutils")

    output = result.stdout

    if "status: NXDOMAIN" in output:
        return []

    def _parse_section(text: str, section_header: str):
        """Yield (name, ttl, cls, rtype, rdata) tuples from a named dig section."""
        in_section = False
        for line in text.splitlines():
            if f";; {section_header} SECTION:" in line:
                in_section = True
                continue
            if in_section:
                if not line.strip() or line.startswith(";"):
                    break
                parts = line.split(None, 4)
                if len(parts) == 5:
                    yield parts

    answer = sorted(parts[4] for parts in _parse_section(output, "ANSWER"))
    if answer:
        return answer

    # No answer — check authority section for referral NS records
    referral_ns = [
        parts[4].rstrip(".")
        for parts in _parse_section(output, "AUTHORITY")
        if parts[3].upper() == "NS"
    ]

    if referral_ns:
        if follow_referrals and _referral_depth < 5:
            for ref_ns in referral_ns:
                try:
                    return _dig(
                        ref_ns, name, rtype,
                        timeout=timeout,
                        follow_referrals=True,
                        _referral_depth=_referral_depth + 1,
                    )
                except Exception:
                    continue
            return []
        if not follow_referrals:
            raise RuntimeError(
                f"referral/no authoritative answer from {nameserver} for {fqdn} {rtype}"
            )

    return []



def _get_ns_from_public(zone: str, resolver: str) -> List[str]:
    """Resolve NS records for a zone using the given public resolver with recursion enabled."""
    try:
        ns_list = _dig(resolver, zone, "NS", timeout=5, recursive=True)
        zone_lower = zone.rstrip(".").lower()
        return [
            ns.rstrip(".")
            for ns in ns_list
            if ns.strip() and ns.rstrip(".").lower() != zone_lower
        ]
    except Exception:
        return []


def _pick_working_ns(ns_list: List[str], zone: str) -> str:
    """Return the first NS from the list that answers a SOA query for the zone."""
    for ns in ns_list:
        try:
            result = _dig(ns, zone, "SOA", timeout=4)
            if result is not None:  # [] is a valid response (NODATA); exception means unreachable
                return ns
        except Exception:
            continue
    return ns_list[0] if ns_list else ""


def _get_akamai_ns(edns_client, zone: str, logger: logging.Logger) -> List[str]:
    """
    Retrieve Akamai nameservers for a zone via the EdgeDNS API.

    Strategy 1 — NS records from zone recordset API (preferred):
      The zone will have NS records at the apex pointing to Akamai's own servers.

    Strategy 2 — nameServer field in zone settings:
      Fallback for zones where recordset NS records are unavailable.
    """
    # Strategy 1: apex NS records from zone recordset API
    try:
        records = edns_client.get_current_records(zone)
        zone_apex = zone.rstrip(".")
        for rec in records:
            if (
                rec.get("type", "").upper() == "NS"
                and rec.get("name", "").rstrip(".") == zone_apex
            ):
                # Only accept NS entries that are actual Akamai infrastructure servers
                ns_list = [
                    ns.rstrip(".")
                    for ns in rec.get("rdata", [])
                    if ns.strip() and "akam.net" in ns
                ]
                if ns_list:
                    logger.debug(f"Akamai NS for '{zone}' from recordsets: {ns_list}")
                    return ns_list
    except Exception as exc:
        logger.debug(f"Could not get Akamai NS from recordsets for '{zone}': {exc}")

    # Strategy 2: zone settings nameServer field
    try:
        response = edns_client.edns.get_zone_settings(zone)
        if hasattr(response, "status_code") and response.status_code == 200:
            data = response.json()
            ns_data = data.get("nameServer", {})
            if isinstance(ns_data, list):
                return [ns.rstrip(".") for ns in ns_data if ns.strip()]
            if isinstance(ns_data, dict):
                for key in ("list", "servers", "nameservers", "nameServer"):
                    val = ns_data.get(key)
                    if isinstance(val, list):
                        return [ns.rstrip(".") for ns in val if ns.strip()]
    except Exception as exc:
        logger.debug(f"Could not get Akamai NS from zone settings for '{zone}': {exc}")

    logger.warning(f"Could not determine Akamai nameservers for zone '{zone}'")
    return []


# ─────────────────────────────────────────────────────────────────────────────
# Record loaders
# ─────────────────────────────────────────────────────────────────────────────

def _load_from_files(input_dir: str, logger: logging.Logger) -> Dict[str, List[Tuple[str, str]]]:
    """
    Parse BIND-format zone files from a directory.

    Works for both BIND and Infoblox exports (Infoblox can export in BIND format).
    Uses BindZoneSourceRaw to load ORIGINAL zone file records (no transformations).
    This allows comparison to detect when migration changed record types.
    
    Returns {zone_name: [(record_name, record_type), ...]} with deduplication.
    """
    from bind_source_raw import BindZoneSourceRaw

    source = BindZoneSourceRaw(input_dir)
    zones = source.read_zones()

    if not zones:
        logger.error(f"No zones parsed from '{input_dir}'")
        return {}

    records_by_zone: Dict[str, List[Tuple[str, str]]] = {}
    for zone in zones:
        seen: set = set()
        entries: List[Tuple[str, str]] = []
        zone_apex = zone.name.rstrip(".")
        for rec in zone.records:
            if rec.record_type in _SKIP_TYPES:
                continue
            # Expand BIND @ origin marker: _foo.@.zone.com → _foo.zone.com
            rname = re.sub(r'\.@(?=[.])', '', rec.name.rstrip(".")).replace('@', zone_apex)
            key = (rname, rec.record_type.upper())
            if key not in seen:
                seen.add(key)
                entries.append(key)
        if entries:
            records_by_zone[zone.name] = entries
            logger.info(f"  Loaded zone '{zone.name}': {len(entries)} unique record(s)")

    total = sum(len(v) for v in records_by_zone.values())
    logger.info(f"Total: {total} records across {len(records_by_zone)} zone(s)")
    return records_by_zone


def _load_from_akamai(edns_client, logger: logging.Logger) -> Dict[str, List[Tuple[str, str]]]:
    """
    Fetch zones and records from the Akamai EdgeDNS API.

    Returns {zone_name: [(record_name, record_type), ...]} with deduplication.
    """
    pheaders = {"Accept": "application/json"}
    try:
        response = edns_client.edns.con.execute_request(
            "get", "/config-dns/v2/zones", False, pheaders
        )
    except Exception as exc:
        logger.error(f"Failed to list Akamai zones: {exc}")
        return {}

    if not hasattr(response, "status_code") or response.status_code != 200:
        logger.error(
            f"Failed to list Akamai zones: HTTP {getattr(response, 'status_code', 'N/A')}"
        )
        return {}

    data = response.json()
    raw_zones = data.get("zones", [])
    zone_names = [
        (z["zone"] if isinstance(z, dict) else z) for z in raw_zones
    ]
    logger.info(f"Found {len(zone_names)} zone(s) in Akamai")

    records_by_zone: Dict[str, List[Tuple[str, str]]] = {}
    for zone_name in zone_names:
        try:
            zone_records = edns_client.get_current_records(zone_name)
            seen: set = set()
            entries: List[Tuple[str, str]] = []
            for rec in zone_records:
                rtype = rec.get("type", "").upper()
                if rtype in _SKIP_TYPES:
                    continue
                key = (rec.get("name", "").rstrip("."), rtype)
                if key not in seen:
                    seen.add(key)
                    entries.append(key)
            if entries:
                records_by_zone[zone_name] = entries
                logger.info(f"  Zone '{zone_name}': {len(entries)} unique record(s)")
        except Exception as exc:
            logger.warning(f"  Could not fetch records for zone '{zone_name}': {exc}")

    total = sum(len(v) for v in records_by_zone.values())
    logger.info(f"Total: {total} records across {len(records_by_zone)} zone(s)")
    return records_by_zone


# ─────────────────────────────────────────────────────────────────────────────
# Comparison
# ─────────────────────────────────────────────────────────────────────────────

def _compare_record(
    name: str,
    rtype: str,
    internet_ns: str,
    akamai_ns: str,
    logger: logging.Logger,
) -> RecordResult:
    """Query both nameservers for a single record and return a comparison result."""
    internet_resp: List[str] = []
    akamai_resp: List[str] = []
    errors: List[str] = []
    
    try:
        internet_resp = _dig(internet_ns, name, rtype, recursive=True)
        # print(f"internet_resp: {internet_resp}")
    except Exception as exc:
        errors.append(f"internet query error: {exc}")
        logger.debug(f"  Internet query failed ({name} {rtype}): {exc}")

    try:
        akamai_resp = _dig(akamai_ns, name, rtype)
        # print(f"akamai_resp: {akamai_resp}")
    except Exception as exc:
        errors.append(f"akamai query error: {exc}")
        logger.debug(f"  Akamai query failed ({name} {rtype}): {exc}")

    error_str = "; ".join(errors)
    if error_str:
        status = "ERROR"
    elif not internet_resp and not akamai_resp:
        status = "ERROR"
        error_str = "no answer from either nameserver"
    elif internet_resp == akamai_resp:
        status = "OK"
    else:
        status = "DIFF"

    return RecordResult(
        name=name,
        rtype=rtype,
        internet_ns=internet_ns,
        akamai_ns=akamai_ns,
        internet_response=internet_resp,
        akamai_response=akamai_resp,
        status=status,
        error=error_str,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Akamai stored-name validation
# ─────────────────────────────────────────────────────────────────────────────

def _scan_invalid_akamai_names(
    edns_client,
    zone_names: List[str],
    logger: logging.Logger,
) -> Dict[str, List[str]]:
    """Return {zone: [record_names]} for Akamai records whose names contain '@'."""
    anomalies: Dict[str, List[str]] = {}
    for zone in zone_names:
        try:
            records = edns_client.get_current_records(zone)
            bad = [
                f"{rec.get('type','?')} {rec.get('name','?')}"
                for rec in records
                if "@" in rec.get("name", "")
            ]
            if bad:
                anomalies[zone] = bad
                logger.warning(f"  [{zone}] {len(bad)} record(s) with '@' in stored name")
        except Exception as exc:
            logger.debug(f"  Could not scan Akamai names for '{zone}': {exc}")
    return anomalies


# ─────────────────────────────────────────────────────────────────────────────
# Report generation
# ─────────────────────────────────────────────────────────────────────────────

def _build_report(
    zone_results: Dict[str, List[RecordResult]],
    source: str,
    timestamp: str,
    invalid_names: Optional[Dict[str, List[str]]] = None,
    issues_only: bool = True,
) -> str:
    """Render a human-readable comparison report."""
    total_ok = total_diff = total_error = 0
    for results in zone_results.values():
        for r in results:
            if r.status == "OK":
                total_ok += 1
            elif r.status == "DIFF":
                total_diff += 1
            else:
                total_error += 1
    total = total_ok + total_diff + total_error

    W = 72
    lines: List[str] = [
        "",
        "=" * W,
        f"  DNS COMPARISON REPORT  —  {source.upper()} vs Akamai EdgeDNS",
        f"  Generated : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * W,
        "",
        "Summary:",
        f"  Total records tested : {total}",
        f"  ✓ OK  (match)        : {total_ok}",
        f"  ✗ DIFF (mismatch)    : {total_diff}",
        f"  ! ERROR              : {total_error}",
        "",
        "=" * W,
        "Per-Zone Details:",
        "=" * W,
    ]

    _STATUS_ORDER = {"DIFF": 0, "ERROR": 1, "OK": 2}

    for zone_name in sorted(zone_results):
        results = zone_results[zone_name]
        z_ok = sum(1 for r in results if r.status == "OK")
        z_diff = sum(1 for r in results if r.status == "DIFF")
        z_err = sum(1 for r in results if r.status == "ERROR")

        if issues_only and z_diff == 0 and z_err == 0:
            continue

        lines += [
            "",
            f"Zone: {zone_name}",
            f"  Records: {len(results)}  |  ✓ OK: {z_ok}  ✗ DIFF: {z_diff}  ! ERROR: {z_err}",
            f"  Internet NS : {results[0].internet_ns if results else 'N/A'}",
            f"  Akamai NS   : {results[0].akamai_ns if results else 'N/A'}",
            "  " + "-" * (W - 2),
        ]

        for r in sorted(results, key=lambda x: (_STATUS_ORDER.get(x.status, 9), x.name, x.rtype)):
            if r.status == "OK":
                continue

            elif r.status == "DIFF":
                internet_vals = ", ".join(r.internet_response) if r.internet_response else "(no response)"
                akamai_vals   = ", ".join(r.akamai_response)   if r.akamai_response   else "(no response)"
                col = max(len(r.internet_ns), len(r.akamai_ns)) + 2
                lines += [
                    "=" * W,
                    "diff",
                    f"❌ Difference found for {r.name} [{r.rtype}]:",
                    f"  {r.internet_ns + ':':<{col}} {internet_vals}",
                    f"  {r.akamai_ns + ':':<{col}} {akamai_vals}",
                    "=" * W,
                ]

            else:  # ERROR
                internet_vals = ", ".join(r.internet_response) if r.internet_response else "(no response)"
                akamai_vals   = ", ".join(r.akamai_response)   if r.akamai_response   else "(no response)"
                col = max(len(r.internet_ns), len(r.akamai_ns)) + 2
                lines += [
                    "=" * W,
                    "error",
                    f"⚠ Error for {r.name} [{r.rtype}]: {r.error}",
                    f"  {r.internet_ns + ':':<{col}} {internet_vals}",
                    f"  {r.akamai_ns + ':':<{col}} {akamai_vals}",
                    "=" * W,
                ]

    if invalid_names:
        lines += [
            "",
            "=" * W,
            "  AKAMAI STORED-NAME ANOMALIES  (records with '@' in name)",
            "=" * W,
        ]
        for zone_name in sorted(invalid_names):
            lines.append(f"\nZone: {zone_name}")
            for entry in invalid_names[zone_name]:
                lines.append(f"  ⚠ INVALID NAME  {entry}")

    lines += ["", "=" * W, ""]
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Compare DNS records between live authoritative NS and Akamai EdgeDNS",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
SOURCES:
  bind      BIND-format zone files  (requires --input)
  infoblox  Infoblox exported zone files in BIND format  (requires --input)
  akamai    Records and NS fetched directly from Akamai EdgeDNS API

EXAMPLES:
  # Compare BIND zone files vs Akamai
  python3 dns_compare.py --source bind --input ./zones

  # Compare Infoblox exports vs Akamai
  python3 dns_compare.py --source infoblox --input ./infoblox_exports

  # Fetch everything from Akamai API and compare against internet NS
  python3 dns_compare.py --source akamai

  # Use a different edgerc section and save report to a specific file
  python3 dns_compare.py --source bind --input ./zones --section staging \\
      --output report.txt
        """,
    )
    p.add_argument(
        "--source", "-s",
        required=True,
        choices=["bind", "infoblox", "akamai"],
        help="Record source: bind/infoblox (from files) or akamai (from API)",
    )
    p.add_argument(
        "--input", "-i",
        help="[bind/infoblox] Directory containing zone files",
    )
    p.add_argument(
        "--edgerc",
        default="~/.edgerc",
        help="Path to Akamai .edgerc credentials file (default: ~/.edgerc)",
    )
    p.add_argument(
        "--section",
        default="default",
        help="Section in .edgerc to use (default: default)",
    )
    p.add_argument(
        "--resolver",
        default=_DEFAULT_RESOLVER,
        metavar="IP",
        help=f"Public DNS resolver used to discover authoritative NS (default: {_DEFAULT_RESOLVER})",
    )
    p.add_argument(
        "--output", "-o",
        help="Report output file (default: dns_comparison_<timestamp>.txt)",
    )
    p.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable DEBUG logging",
    )
    return p


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = f"dns_compare_{timestamp}.log"

    # ── Logging ──────────────────────────────────────────────────────────────
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT))

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG if args.verbose else logging.INFO)
    console_handler.setFormatter(logging.Formatter(LOG_FORMAT))

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    logger = logging.getLogger("dns_compare")
    logger.info(f"Log file: {log_file}")

    # ── Argument validation ───────────────────────────────────────────────────
    if args.source in ("bind", "infoblox") and not args.input:
        logger.error(f"--input is required for source '{args.source}'")
        return 1

    edgerc_path = os.path.expanduser(args.edgerc)
    if not os.path.exists(edgerc_path):
        logger.error(f".edgerc not found: {edgerc_path}")
        return 1

    # ── EdgeDNS client ────────────────────────────────────────────────────────
    from edns_client import EdgeDNSClient

    try:
        edns_client = EdgeDNSClient(edgerc_path, args.section)
    except Exception as exc:
        logger.error(f"Failed to initialise EdgeDNS client: {exc}")
        return 1

    # ── Load records to test ──────────────────────────────────────────────────
    logger.info(f"Loading records (source: {args.source})")
    if args.source in ("bind", "infoblox"):
        records_by_zone = _load_from_files(args.input, logger)
    else:
        records_by_zone = _load_from_akamai(edns_client, logger)

    if not records_by_zone:
        logger.error("No records found to compare — exiting")
        return 1

    # ── Compare records zone by zone ──────────────────────────────────────────
    zone_results: Dict[str, List[RecordResult]] = {}

    for zone_name in sorted(records_by_zone):
        entries = records_by_zone[zone_name]
        logger.info(f"=================================================================")
        logger.info(f"=================================================================")
        logger.info(f"=================================================================")
        logger.info(f"=================================================================")
        logger.info(f"\nZone: {zone_name}  ({len(entries)} records)")

        internet_ns_list = _get_ns_from_public(zone_name, args.resolver)
        akamai_ns_list = _get_akamai_ns(edns_client, zone_name, logger)
        if not internet_ns_list:
            logger.warning(f"  No internet NS found for '{zone_name}' — skipping zone")
            continue
        if not akamai_ns_list:
            logger.warning(f"  No Akamai NS found for '{zone_name}' — skipping zone")
            continue

        # Use one NS from each pool for queries; prefer a responsive internet NS
        internet_ns = _pick_working_ns(internet_ns_list, zone_name)
        akamai_ns = akamai_ns_list[0]
        logger.info(f"  Internet NS : {internet_ns}")
        logger.info(f"  Akamai NS   : {akamai_ns}")

        results: List[RecordResult] = []
        for rec_name, rec_type in entries:
            logger.debug(f"  Querying {rec_type} {rec_name}")
            result = _compare_record(rec_name, rec_type, internet_ns, akamai_ns, logger)
            results.append(result)
            akamai_text = ", ".join(result.akamai_response) if result.akamai_response else "(no response)"
            internet_text = ", ".join(result.internet_response) if result.internet_response else "(no response)"

            logger.info(f"{rec_type} {rec_name}")
            logger.info(f"  Akamai: {akamai_text}")
            logger.info(f"  Internet: {internet_text}")
            if result.status == "ERROR" and result.error:
                logger.info(f"  Error: {result.error}")
            else:
                logger.info(f"  Status: {result.status}")

        zone_results[zone_name] = results

    if not zone_results:
        logger.error("No zones were compared")
        return 1

    # ── Akamai stored-name anomaly scan ──────────────────────────────────────
    logger.info("Scanning Akamai for records with '@' in stored name...")
    invalid_names = _scan_invalid_akamai_names(
        edns_client, list(zone_results.keys()), logger
    )

    # ── Report ────────────────────────────────────────────────────────────────
    report_all   = _build_report(zone_results, args.source, timestamp, invalid_names, issues_only=False)
    report_issues = _build_report(zone_results, args.source, timestamp, invalid_names, issues_only=True)
    print(report_issues)

    base = args.output or f"dns_comparison_{timestamp}"
    # Strip .txt extension if provided so we can add suffixes
    if base.endswith(".txt"):
        base = base[:-4]
    all_file    = f"{base}_all.txt"
    issues_file = f"{base}_issues.txt"

    try:
        with open(all_file, "w", encoding="utf-8") as fh:
            fh.write(report_all)
        logger.info(f"Full report saved to:   {all_file}")
        with open(issues_file, "w", encoding="utf-8") as fh:
            fh.write(report_issues)
        logger.info(f"Issues report saved to: {issues_file}")
    except Exception as exc:
        logger.error(f"Failed to save report: {exc}")
        return 1

    total_diffs = sum(
        sum(1 for r in results if r.status == "DIFF")
        for results in zone_results.values()
    )
    # Exit 0 = all match, 2 = diffs found (not an error, just informational)
    return 0 if total_diffs == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
