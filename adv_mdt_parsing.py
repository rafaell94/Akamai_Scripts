import xml.etree.ElementTree as ET
from lxml import etree, objectify


## https://www.datacamp.com/community/tutorials/python-xml-elementtree?utm_source=adwords_ppc&utm_campaignid=1455363063&utm_adgroupid=65083631748&utm_device=c&utm_keyword=&utm_matchtype=b&utm_network=g&utm_adpostion=&utm_creative=332602034364&utm_targetid=dsa-429603003980&utm_loc_interest_ms=&utm_loc_physical_ms=9070299&gclid=CjwKCAjwrKr8BRB_EiwA7eFapmyxUzz3ViKKWWkgb99AD9LZGidSgT4Wql3bN4t5X0LLwW-G3SwCVRoC2pwQAvD_BwE

class AdvMdtParsing:

    def __init__(self, xml, audit):

        self.debugWriter = None
        self.root = etree.fromstring(xml)
        self.fix_format()
        self.get_tags(self.root, audit)
        #self.get_criteria(self.root, 0)
        #self.debug()
        #print(audit)


    def debug(self):
        self.debugWriter = open("xmlfile.txt", "a")
        self.printxml(self.root)
        self.debugWriter.close()

    def printxml(self, root):
        for child in root:
            self.debugWriter.write(child.tag + "\n")
            self.printxml(child)

    def get_tags(self, root, audit, branch=0):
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
        comments = self.root.xpath('//comment()')
        for c in comments:
            p = c.getparent()
            p.remove(c)


