# Native Python DNS Resolution Implementation

## What Changed

Replaced subprocess `dig` calls with native Python DNS library (`dnspython`) for:
- Better control over DNS query behavior
- No external dependencies on `dig` binary
- Direct access to DNS protocol flags and response data

## The DNS Resolution Loop Fix

### The Problem
Initial code had a double-nested loop:
```python
if response.rrset is not None:
    for rrset in response.rrset:          # ← Wrong: rrset is already a single RRset
        for rr in rrset:                   # ← Tries to iterate over RR text string
            rdata_str = rr.to_text()
            rdata_list.append(rdata_str)
```

When response.rrset contains:
```
alliedassetmanagement.ca. 441 IN NS ns43.domaincontrol.com.
alliedassetmanagement.ca. 441 IN NS ns44.domaincontrol.com.
```

The outer loop iteration gives `ns43.domaincontrol.com.` (a string), then the inner loop tries to iterate over that string character-by-character!

### The Fix
Direct iteration over the RRset:
```python
if response.rrset is not None:
    for rr in response.rrset:              # ✓ Iterate directly over RRs
        rdata_str = rr.to_text()
        rdata_list.append(rdata_str)
```

Now correctly extracts:
- `ns43.domaincontrol.com.`
- `ns44.domaincontrol.com.`

## Implementation Details

**Function:** `_dig(nameserver, name, rtype, timeout=5, recursive=False)`

Uses `dnspython` library:
- `dns.resolver.Resolver()` — Create resolver
- `resolver.nameservers = [nameserver]` — Set target NS
- `resolver.resolve(fqdn, rdtype)` — Query with type
- `resolver.set_flags()` — Control recursion (RD flag)
- `response.rrset` — Get result RRset
- `rr.to_text()` — Convert to string (dig +short format)

**Recursion Control:**
- `recursive=True` → `RD flag set` (for NS lookups)
- `recursive=False` → `RD flag unset` (for authoritative records)

## Benefits

✓ No subprocess overhead  
✓ Better error handling (DNS exceptions)  
✓ Direct control over DNS flags  
✓ Consistent output format  
✓ No dependency on `dig` binary availability
