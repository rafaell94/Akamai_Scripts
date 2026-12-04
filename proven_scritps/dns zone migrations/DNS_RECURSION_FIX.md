# DNS Recursion Settings Fix

## The Problem

When querying for CNAME records without understanding the recursion behavior:

1. **Nameserver Lookups** — Need recursion to resolve NS records from public DNS
   - Example: `dig @8.8.8.8 centerstreetws.com NS`
   - Public DNS needs to look up and return the authoritative nameservers

2. **Record Comparisons** — Should NOT use recursion (norecurse mode)
   - Example: `dig @a1-20.akam.net www.centerstreetws.com CNAME +norecurse`
   - Want to test what the authoritative NS returns directly
   - Without `+norecurse`, the NS might follow CNAME chains and return intermediate results

## The Solution

Updated the `_dig()` function with a `recursive` parameter:

```python
def _dig(nameserver, name, rtype, timeout=5, recursive=False):
    """
    Query a specific nameserver with dig.
    
    recursive=True  → use +recurse (for NS lookups)
    recursive=False → use +norecurse (for record comparisons)
    """
```

### Usage

**NS Lookups (Recursion Enabled):**
```python
# Find current internet NS for zone
_dig(resolver, zone, "NS", recursive=True)

# Find Akamai NS for zone  
_dig(akamai_ns, zone, "NS", recursive=True)
```

**Record Comparisons (No Recursion):**
```python
# Compare actual records (default behavior)
_dig(internet_ns, record_name, "A", recursive=False)   # same as default
_dig(akamai_ns, record_name, "CNAME", recursive=False) # same as default
```

## What This Fixes

**Before:** Querying `www.centerstreetws.com CNAME` without `+norecurse` could:
- Follow the CNAME chain to the apex
- Return intermediate results
- Miss the actual CNAME record

**After:** 
- NS lookups use recursion to resolve nameservers from public DNS ✓
- Record queries use no-recursion to test authoritative NS directly ✓
- CNAME records properly returned as-is ✓

---

**Summary:** Each query type now uses the appropriate recursion setting:
- Nameserver discovery: `+recurse` (enabled)
- Record comparison: `+norecurse` (disabled) — **DEFAULT**
