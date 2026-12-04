"""Parser for Edge Load Balancing advanced-metadata XML (dinners migration).

Extracts ENV variable match environments and their origin settings from the
metadata tree with lxml.
"""
import xml.etree.ElementTree as ET
from lxml import etree, objectify


## https://www.datacamp.com/community/tutorials/python-xml-elementtree?utm_source=adwords_ppc&utm_campaignid=1455363063&utm_adgroupid=65083631748&utm_device=c&utm_keyword=&utm_matchtype=b&utm_network=g&utm_adpostion=&utm_creative=332602034364&utm_targetid=dsa-429603003980&utm_loc_interest_ms=&utm_loc_physical_ms=9070299&gclid=CjwKCAjwrKr8BRB_EiwA7eFapmyxUzz3ViKKWWkgb99AD9LZGidSgT4Wql3bN4t5X0LLwW-G3SwCVRoC2pwQAvD_BwE

class DinnersMigration:
    """Parses ELB advanced-metadata XML into per-environment origin settings."""

    def __init__(self, xml):
        """Parse the XML and extract default origin values and environments.

        Args:
            xml: Advanced-metadata XML string to parse.
        """
        self.environments = {}
        self.environments_count = 0
        self.criteria = {}
        self.current_criteria = {}
        self.current_criteria_branch = 0
        self.criteria_count = 0
        self.default_port = ''
        self.default_TLS_port = ''
        self.default_server_dns_name = ""
        self.default_server_dns_status = ""
        self.root = etree.fromstring(xml)
        self.fix_format()
        self.get_environments(self.root, 0)
        #self.get_criteria(self.root, 0)


    def get_environments(self, root, branch_level):
        """Scan children for default origin settings and ENV variable matches.

        At branch level 0 it records the default origin port, TLS port, DNS
        name and DNS status; any match:variable element whose name contains
        "ENV" is handed to inject_environment.

        Args:
            root: Element whose children are scanned.
            branch_level: Current recursion depth (0 at the document root).
        """
        for child in root:
            if branch_level == 0:
                if "{uri:akamai.com/metadata/forward/5.0}origin-server.port" in child.tag:
                    self.default_port = child.text
                if "{uri:akamai.com/metadata/match/5.0}request.protocol" in child.tag:
                    for niece  in child:
                        if "{uri:akamai.com/metadata/forward/5.0}origin-server.port" in niece.tag:
                            self.default_TLS_port = niece.text

                if "{uri:akamai.com/metadata/forward/5.0}origin-server.dns-name.value" in child.tag:
                    self.default_server_dns_name = child.text

                if "{uri:akamai.com/metadata/forward/5.0}origin-server.dns-name.status" in child.tag:
                    self.default_server_dns_status = child.text

            if "{uri:akamai.com/metadata/match/5.0}variable" in child.tag:
                if ("name" in child.attrib and "ENV" in child.attrib["name"]):
                    self.inject_environment(child, branch_level +1)

 #           if "{uri:akamai.com/metadata/match/5.0}" in child.tag:
  ##              if self.criteria_count == 0:
    #                self.current_criteria[self.criteria_count] = child.tag
     #               self.criteria_count = self.criteria_count + 1


      #          elif self.current_criteria_branch == branch_level:
 #                   self.criteria_count = self.criteria_count - 1

#                elif self.current_criteria_branch < branch_level:
 #                       self.criteria_count = self.criteria_count + 1

  #                  if self.current_criteria_branch > branch_level:

   #             self.criteria[self.criteria_count] =


        #        self.current_criteria_branch



    def inject_environment(self, root, branch_level):
        """Record one environment and its child settings, recursing on nesting.

        Args:
            root: match:variable element representing the environment.
            branch_level: Recursion depth used when nested ENV matches exist.
        """

        self.inject_environment_root(root)

        for child in root:
            self.inject_environment_child(child, self.environments_count - 1)

            if "{uri:akamai.com/metadata/match/5.0}variable" in child.tag:
                if ("name" in child.attrib and "ENV" in child.attrib["name"]):
                    self.get_environments(root, branch_level + 1)

    def inject_environment_root(self, root):
        """Create a new environment entry from the element's attributes.

        Copies name, prefix, suffix, regex, value and related match
        attributes into self.environments and increments the counter.

        Args:
            root: match:variable element with the environment attributes.
        """
        self.environments[self.environments_count] = {}
        self.environments[self.environments_count]["name"] = root.attrib["name"]

        if ("prefix" in root.attrib):
            self.environments[self.environments_count]["prefix"] = root.attrib["prefix"]

        if ("suffix" in root.attrib):
            self.environments[self.environments_count]["suffix"] = root.attrib["suffix"]

        if ("regex" in root.attrib):
            self.environments[self.environments_count]["regex"] = root.attrib["regex"]

        if ("value" in root.attrib):
            self.environments[self.environments_count]["value"] = root.attrib["value"]

        if ("value-case" in root.attrib):
            self.environments[self.environments_count]["value-case"] = root.attrib["value-case"]

        if ("value-wildcard" in root.attrib):
            self.environments[self.environments_count]["value-wildcard"] = root.attrib["value-wildcard"]

        if ("value-escape" in root.attrib):
            self.environments[self.environments_count]["value-escape"] = root.attrib["value-escape"]

        if ("value-in-range" in root.attrib):
            self.environments[self.environments_count]["value-in-range"] = root.attrib["value-in-range"]

        if ("allow-null-inputs" in root.attrib):
            self.environments[self.environments_count]["allow-null-inputs"] = root.attrib[
                "allow-null-inputs"]

        if ("result" in root.attrib):
            self.environments[self.environments_count]["result"] = root.attrib["result"]

        self.environments_count = self.environments_count + 1

    def inject_environment_child(self, child, env_number):
        """Record origin settings from a child element into an environment.

        Captures DNS name/status, host header, origin port, TLS port and
        alternate forward SSL port values.

        Args:
            child: Child element of the environment's match:variable.
            env_number: Index of the environment entry to update.
        """

        if "{uri:akamai.com/metadata/forward/5.0}origin-server.dns-name.value" in child.tag:
            self.environments[env_number]["dns-name"] = child.text

        if "{uri:akamai.com/metadata/forward/5.0}origin-server.dns-name.status" in child.tag:
            self.environments[env_number]["dns-status"] = child.text

        if "{uri:akamai.com/metadata/forward/5.0}modify-host-header.value" in child.tag:
            self.environments[env_number]["host-header-name"] = child.text

        if "{uri:akamai.com/metadata/forward/5.0}}modify-host-header.status" in child.tag:
            self.environments[env_number]["host-header-status"] = child.text

        if "{uri:akamai.com/metadata/forward/5.0}origin-server.port" in child.tag:
            self.environments[env_number]["server-port"] = child.text

        if "{uri:akamai.com/metadata/match/5.0}request.protocol" in child.tag:
            for niece in child:
                if "{uri:akamai.com/metadata/forward/5.0}origin-server.port" in niece.tag:
                    self.environments[env_number]["TLS-server-port"] = niece.text

                if "{uri:akamai.com/metadata/security/5.0}ssl.allow-alt-forward-ssl-port" in niece.tag:
                    self.environments[env_number]["alt-forward-ssl-port"] = niece.text

    def fix_format(self):
        """Strip all XML comment nodes from the parsed tree."""
        comments = self.root.xpath('//comment()')
        for c in comments:
            p = c.getparent()
            p.remove(c)


