import xml.etree.ElementTree as ET
from lxml import etree, objectify


## https://www.datacamp.com/community/tutorials/python-xml-elementtree?utm_source=adwords_ppc&utm_campaignid=1455363063&utm_adgroupid=65083631748&utm_device=c&utm_keyword=&utm_matchtype=b&utm_network=g&utm_adpostion=&utm_creative=332602034364&utm_targetid=dsa-429603003980&utm_loc_interest_ms=&utm_loc_physical_ms=9070299&gclid=CjwKCAjwrKr8BRB_EiwA7eFapmyxUzz3ViKKWWkgb99AD9LZGidSgT4Wql3bN4t5X0LLwW-G3SwCVRoC2pwQAvD_BwE

class DinnersMigration:

    def __init__(self, xml):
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

        self.inject_environment_root(root)

        for child in root:
            self.inject_environment_child(child, self.environments_count - 1)

            if "{uri:akamai.com/metadata/match/5.0}variable" in child.tag:
                if ("name" in child.attrib and "ENV" in child.attrib["name"]):
                    self.get_environments(root, branch_level + 1)

    def inject_environment_root(self, root):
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
        comments = self.root.xpath('//comment()')
        for c in comments:
            p = c.getparent()
            p.remove(c)


