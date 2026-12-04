# DNS Comparison Tool — Records Filtering & Behavior

## Overview

The DNS comparison tool (`dns_compare.py`) compares DNS records between your current internet authoritative nameservers and Akamai EdgeDNS.

## Why Records May Be Skipped

Records are filtered out at several stages:

### 1. **SOA Records Excluded (Always)**
   - **What:** Start Of Authority records at the zone apex
   - **Why:** SOA is zone management metadata, not user-facing DNS data
   - **Example:** `example.com SOA ns1.example.com. hostmaster.example.com. ...`
   - **Impact:** These never appear in comparison reports

### 2. **Deduplication: Same Name + Type = One Test**
   - **What:** If the zone file contains multiple entries with identical name and record type
   - **Why:** Redundant entries in zone files are consolidated
   - **Impact:** "Records parsed" count will be **higher** than "Unique records" count
   - **Example:**
     ```
     www.example.com  3600  IN  A  192.0.2.1
     www.example.com  3600  IN  A  192.0.2.2  ← Same name+type, deduplicated
     ```
     Result: Only **one query** for `www.example.com A` is issued

   **Log evidence:**
   ```
   Zone 'example.com': 15 records parsed
   Loaded zone 'example.com': 8 unique record(s)  ← 7 records filtered
   ```

### 3. **Zone Skipped: Missing Internet Nameserver**
   - **What:** Script cannot resolve the authoritative (current) nameserver via DNS
   - **Why:** Unable to determine what the "source of truth" is
   - **Impact:** Entire zone is skipped with warning
   - **Cause:** Zone may not be live on internet, or DNS NS lookup failed
   - **Log message:**
     ```
     No internet NS found for 'example.com' — skipping zone
     ```

### 4. **Zone Skipped: Missing Akamai Nameserver**
   - **What:** Script cannot fetch the Akamai NS for the zone
   - **Why:** Zone may not exist in Akamai EdgeDNS yet, or API call failed
   - **Impact:** Entire zone is skipped with warning
   - **Lookup strategy:**
     1. First tries to find apex NS records in Akamai's recordsets
     2. Falls back to `nameServer` field in zone settings
     3. If both fail → zone skipped
   - **Log message:**
     ```
     No Akamai NS found for 'example.com' — skipping zone
     ```

## Filtering Flow Diagram

```
Zone File / API
    ↓
[Parse Records]
    ↓
[Filter SOA] ← SOA records removed
    ↓
[Deduplicate by name+type] ← Only one (name, type) pair per record
    ↓
"Unique records per zone"
    ↓
[Lookup Internet NS] 
    ↓ FAIL → Skip entire zone
[Lookup Akamai NS]
    ↓ FAIL → Skip entire zone
    ↓ SUCCESS
[Compare Each Record]
    ↓
[Report]
```

## Real Example from Logs

```
Zone 'alliedassetmanagement.ca': 15 records parsed
Loaded zone 'alliedassetmanagement.ca': 8 unique record(s)

→ 7 records filtered:
  - ~1 SOA record
  - ~6 duplicates (same name+type appearing multiple times)
```

## How to Detect Filtering

1. **Check the log file** (`dns_compare_*.log`):
   ```bash
   grep "records parsed" dns_compare_*.log
   grep "Loaded zone" dns_compare_*.log
   # Math: parsed - loaded = filtered records
   ```

2. **Check the report** (`dns_comparison_*.txt`):
   - Shows only "Unique records" that were tested
   - If records are missing, check if zone was skipped with:
     ```bash
     grep -i "skipping zone" dns_compare_*.log
     ```

3. **Run with verbose logging**:
   ```bash
   python3 dns_compare.py --source bind --input ./zones --verbose 2>&1 | tee debug.log
   ```

## Common Scenarios

### Scenario 1: Fewer records in report than in zone file
**Cause:** Deduplication + SOA filtering  
**Resolution:** Normal. Check log to see breakdown.

### Scenario 2: Zone completely missing from report
**Cause:** Zone skipped because internet NS or Akamai NS not found  
**Resolution:**
- Verify zone is live: `dig NS example.com @8.8.8.8`
- Verify zone exists in Akamai: Check EdgeDNS dashboard or API
- Check log for details: `grep "example.com" dns_compare_*.log | grep -i skip`

### Scenario 3: Some records have "no response" from internet NS
**Status:** Shows as ERROR  
**Cause:** Authoritative nameserver not responding (timeout/unreachable)  
**Resolution:** May indicate zone delegation issue or NS performance problem

## Record Types Tested

All record types except SOA:
- A, AAAA, CNAME, MX, NS, TXT, SRV, PTR, DNAME, SPF, CAA, etc.

## Notes

- **Query Mode:** All queries use `dig +short +norecurse` (non-recursive, direct NS query)
- **Sort:** Record values are sorted alphabetically before comparison (order-independent)
- **Timeout:** Each query has 5-second timeout with 2 retries
- **Exit Code:**
  - `0` = All records match
  - `2` = Differences found (not an error, just informational)
  - `1` = Fatal error (missing tool, API failure, etc.)
