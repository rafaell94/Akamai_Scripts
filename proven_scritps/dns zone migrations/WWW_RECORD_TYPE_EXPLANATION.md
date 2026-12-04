# DNS Record Types: www as A vs CNAME

## What Your Zone Files Contain

Looking at the test results, your zones define `www` as **A records**, not CNAMEs:

```
✓ OK     A        www.alliedassetmanagement.ca
✓ OK     A        www.arisewm.com
✓ OK     A        www.aurorawealthadvisory.com
```

This means the zone files have entries like:
```
www  3600  IN  A  192.0.2.1
```

NOT:
```
www  3600  IN  CNAME  example-cdn.akamai.net.
```

## When Should www be A vs CNAME?

### www as A Record (Your Current Setup)
- Direct IP address to your server
- Straightforward, no additional DNS lookup needed
- All zones are currently using this pattern

### www as CNAME (Alternative)
- Points to another hostname (e.g., CDN, load balancer)
- Example: `www CNAME example-cdn.akamai.net.`
- Extra DNS lookup required
- Flexible for changing the target without updating the A record

## Why It Matters for DNS Comparison

The comparison tool **tests what's in the zone files/API**:
- If zone file says `www` is A → tests A record
- If zone file says `www` is CNAME → tests CNAME record
- **The tool doesn't change or suggest** DNS record types

## To Change www to CNAME

If you want `www` to point to Akamai instead of direct IP:

1. **Edit zone files** or **use Akamai EdgeDNS API** to change:
   ```
   Old:  www  3600  IN  A  192.0.2.1
   New:  www  3600  IN  CNAME  www-akamai.example.com.
   ```

2. **Re-run comparison** after migration

The script will detect the change and test the new CNAME instead of A.

---

**Bottom line:** Your zone files contain A records for www. That's what's being tested. 
If you want them as CNAMEs, update the zone files first, then run the comparison again.
