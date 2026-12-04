"""Parser for Akamai advanced-metadata XML used by SR/SS/OHD audits.

Walks the metadata tree with lxml to extract SureRoute, Site Shield and
Origin Health Detection settings into an audit dictionary.
"""
import xml.etree.ElementTree as ET
from lxml import etree, objectify


## https://www.datacamp.com/community/tutorials/python-xml-elementtree?utm_source=adwords_ppc&utm_campaignid=1455363063&utm_adgroupid=65083631748&utm_device=c&utm_keyword=&utm_matchtype=b&utm_network=g&utm_adpostion=&utm_creative=332602034364&utm_targetid=dsa-429603003980&utm_loc_interest_ms=&utm_loc_physical_ms=9070299&gclid=CjwKCAjwrKr8BRB_EiwA7eFapmyxUzz3ViKKWWkgb99AD9LZGidSgT4Wql3bN4t5X0LLwW-G3SwCVRoC2pwQAvD_BwE

class AdvMdtParsing:
    """Parses advanced-metadata XML and appends findings to an audit dict."""

    def __init__(self, xml, audit):
        """Parse the XML and populate the audit dict in place.

        Args:
            xml: Advanced-metadata XML string to parse.
            audit: Dict with 'sr', 'ss' and 'ohd' lists that findings are
                appended to.
        """

        self.debugWriter = None
        self.root = etree.fromstring(xml)
        self.fix_format()
        self.get_tags(self.root, audit)
        #self.get_criteria(self.root, 0)
        #self.debug()
        #print(audit)


    def debug(self):
        """Dump all element tags of the parsed tree to xmlfile.txt (appends)."""
        self.debugWriter = open("xmlfile.txt", "a")
        self.printxml(self.root)
        self.debugWriter.close()

    def printxml(self, root):
        """Recursively write each child element's tag to the debug writer."""
        for child in root:
            self.debugWriter.write(child.tag + "\n")
            self.printxml(child)

    def get_tags(self, root, audit, branch=0):
        """Recursively scan the tree for cache-parent and availability tags.

        forward:cache-parent elements are classified as Site Shield ('ss')
        when their policy is site-shield, otherwise as SureRoute ('sr');
        forward:availability elements feed the Origin Health Detection
        ('ohd') list. Recurses into match elements and the root level.

        Args:
            root: Current lxml element.
            audit: Dict with 'sr', 'ss' and 'ohd' lists to append to.
            branch: Current recursion depth (0 at the document root).
        """
        if "{uri:akamai.com/metadata/forward/5.0}cache-parent" in root.tag:
            audit_result = {}
            self.get_cache_parents(root, audit_result)
            new_audit = {}
            if "policy" in audit_result and audit_result["policy"] == "site-shield":
                if "customMap" in audit_result:
                    new_audit["ssmap"] = audit_result["customMap"]
                if len(new_audit) > 0:
                    audit["ss"].append(new_audit)
            else:
                if "testObjectUrl" in audit_result:
                    new_audit["testObjectUrl"] = audit_result["testObjectUrl"]
                if "customMap" in audit_result:
                    new_audit["customMap"] = audit_result["customMap"]
                if len(new_audit) > 0:
                    audit["sr"].append(new_audit)
        elif "{uri:akamai.com/metadata/forward/5.0}availability" in root.tag:
            audit_result = {}
            self.get_ohd(root, audit_result)
            if len(audit_result) > 0:
                audit["ohd"].append(audit_result)
        elif "{uri:akamai.com/metadata/match/5.0" in root.tag or branch == 0:
            for child in root:
                self.get_tags(child,audit, branch+1)

    def get_cache_parents(self, root, audit_result):
        """Recursively collect url, map and policy values from a cache-parent.

        Args:
            root: cache-parent element (or descendant) to inspect.
            audit_result: Dict receiving 'testObjectUrl', 'customMap' and
                'policy' values.
        """
        if "url" in root.tag:
            audit_result["testObjectUrl"] = root.text
        elif "map" in root.tag:
            audit_result["customMap"] = root.text
        elif "policy" in root.tag:
            audit_result["policy"] = root.text
        else:
            for child in root:
                self.get_cache_parents(child, audit_result)

    def get_ohd(self, root, audit_result):
        """Recursively collect Origin Health Detection settings.

        Args:
            root: availability element (or descendant) to inspect.
            audit_result: Dict receiving 'retryCount', 'retryInterval' and
                'maximumReconnects' values.
        """
        if "badip-retry-count" in root.tag:
            audit_result["retryCount"] = root.text
        elif "bad-ip-retry-interval" in root.tag:
            audit_result["retryInterval"] = root.text
        elif "max-reconnects" in root.tag:
            audit_result["maximumReconnects"] = root.text
        else:
            for child in root:
                self.get_ohd(child, audit_result)

    def fix_format(self):
        """Strip all XML comment nodes from the parsed tree."""
        comments = self.root.xpath('//comment()')
        for c in comments:
            p = c.getparent()
            p.remove(c)


