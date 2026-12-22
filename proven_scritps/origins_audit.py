"""Script that bulk-downloads property rule trees (XML and JSON) to disk.

Fetches each account configuration's rules via the Configuration pipeline;
the SR/SS/OHD audit and report steps are present but disabled.
"""
import json
import os
import sys
import traceback
import warnings

warnings.filterwarnings(
    "ignore",
    message=r"urllib3 v2 only supports OpenSSL",
    module=r"urllib3",
)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.adv_mdt_parsing import AdvMdtParsing
from core.property import Property
from core.configurations import Configuration
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

data = None

def look_for_rule(configuration):
    """Initialize the audit lists and scan the production rule-tree JSON.

    Args:
        configuration: Configuration dict with a 'prod_Version_json' file
            path; receives an 'audit' dict with 'sr', 'ss' and 'ohd' lists.
    """
    configuration["audit"] = {}
    configuration["audit"]["sr"] = []
    configuration["audit"]["ss"] = []
    configuration["audit"]["ohd"] = []
    if configuration['prod_Version_json'] is not None:
        with open(configuration['prod_Version_json']) as file:
            config = json.load(file)
        look_for_rule_helper(config["rules"], configuration)

def process_adv_mdt(xml, configuration):
    """Parse advanced-metadata XML into the configuration's audit dict.

    Args:
        xml: Complete advanced-metadata XML document string.
        configuration: Configuration dict with an 'audit' dict to populate.
    """
    global data
    AdvMdtParsing(xml, configuration["audit"])

def process_behaviors(behaviors, configuration):
    """Collect SR/SS/OHD data from a rule's behaviors.

    'advanced' behavior XML is wrapped with metadata namespaces and parsed;
    enabled sureRoute, siteShield and healthDetection behaviors are appended
    to the 'sr', 'ss' and 'ohd' audit lists respectively.

    Args:
        behaviors: List of behavior dicts from a rule.
        configuration: Configuration dict with an 'audit' dict.
    """
    for behavior in behaviors:
        audit_result = {}
        if behavior["name"] == "advanced":
            header = "<?xml version = \"1.0\" ?><configs xmlns:cache = \"uri:akamai.com/metadata/cache/5.0\" xmlns:edgeservices = \"uri:akamai.com/metadata/edgeservices/5.0\" xmlns:config = \"uri:akamai.com/metadata/config/5.0\" xmlns:network = \"uri:akamai.com/metadata/network/5.0\" xmlns:auth = \"uri:akamai.com/metadata/auth/5.0\" xmlns:match = \"uri:akamai.com/metadata/match/5.0\" xmlns:forward = \"uri:akamai.com/metadata/forward/5.0\" xmlns:comment = \"uri:akamai.com/metadata/comment/5.0\" xmlns:akamai = \"uri:akamai.com/metadata/akamai/5.0\" xmlns:security = \"uri:akamai.com/metadata/security/5.0\" xmlns:reporting = \"uri:akamai.com/metadata/reporting/5.0\" xmlns:edgecomputing = \"uri:akamai.com/metadata/edgecomputing/5.0\" xmlns:assign = \"uri:akamai.com/metadata/assign/5.0\" >"
            xml = header + behavior["options"]['xml'] + "</configs>"
            process_adv_mdt(xml, configuration)
        elif behavior["name"] == "sureRoute" and behavior["options"]["enabled"] == True:
            audit_result["testObjectUrl"] = behavior["options"]["testObjectUrl"]
            if behavior["options"]["type"] == "CUSTOM_MAP":
                audit_result["customMap"] = behavior["options"]["customMap"]
            configuration["audit"]["sr"].append(audit_result)
        elif behavior["name"] == "siteShield":
            audit_result["ssmap"] = behavior["options"]["ssmap"]["value"]
            audit_result["srmap"] = behavior["options"]["ssmap"]["srmap"]
            configuration["audit"]["ss"].append(audit_result)
        elif behavior["name"] == "healthDetection":
            audit_result["retryCount"] = behavior["options"]["retryCount"]
            audit_result["retryInterval"] = behavior["options"]["retryInterval"]
            audit_result["maximumReconnects"] = behavior["options"]["maximumReconnects"]
            configuration["audit"]["ohd"].append(audit_result)

def look_for_rule_helper(rules, configuration):
    """Recursively audit a rule tree, including advancedOverride XML.

    Args:
        rules: Rule (sub)tree dict with 'behaviors', 'children' and an
            optional 'advancedOverride' XML string.
        configuration: Configuration dict with an 'audit' dict.
    """
    process_behaviors(rules["behaviors"], configuration)
    for child in rules['children']:
        look_for_rule_helper(child, configuration)
    if "advancedOverride" in rules:
        header = "<?xml version = \"1.0\" ?><configs xmlns:cache = \"uri:akamai.com/metadata/cache/5.0\" xmlns:edgeservices = \"uri:akamai.com/metadata/edgeservices/5.0\" xmlns:config = \"uri:akamai.com/metadata/config/5.0\" xmlns:network = \"uri:akamai.com/metadata/network/5.0\" xmlns:auth = \"uri:akamai.com/metadata/auth/5.0\" xmlns:match = \"uri:akamai.com/metadata/match/5.0\" xmlns:forward = \"uri:akamai.com/metadata/forward/5.0\" xmlns:comment = \"uri:akamai.com/metadata/comment/5.0\" xmlns:akamai = \"uri:akamai.com/metadata/akamai/5.0\" xmlns:security = \"uri:akamai.com/metadata/security/5.0\" xmlns:reporting = \"uri:akamai.com/metadata/reporting/5.0\" xmlns:edgecomputing = \"uri:akamai.com/metadata/edgecomputing/5.0\" xmlns:assign = \"uri:akamai.com/metadata/assign/5.0\" >"
        xml = header + rules["advancedOverride"]+ "</configs>"
        process_adv_mdt(xml, configuration)


def audit_config():
        """Run look_for_rule over all configurations with a thread pool.

        Uses tqdm to display progress; prints errors with a traceback on
        failure.
        """
        global data
        try:
            if data.configurations is not None:
                # start multithreading execution
                with ThreadPoolExecutor() as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    list(tqdm(executor.map(look_for_rule, data.configurations, timeout=600),
                              total=len(data.configurations),
                              desc="Step 3: Processing adv metadata",
                              unit_scale=True))
            else:
                print("Error - Unable to fetch the groups withtin the account")
        except:
            print("Error occurred while fetching the configurations, please check below for more details.")
            traceback.print_exc()

def create_report():
    """Write SR_SS_OHD_audit.csv with per-configuration audit results."""
    global data
    debugWriter = open("SR_SS_OHD_audit.csv", "w")

    debugWriter.write("Configuration Name, Configuration Version in prod, SR Test Objects, SR Maps, Site Shield Maps, SR SS Maps, Retry Count OHD,Retry Interval OHD, Max Reconnects OHD\n")

    for configuration in data.configurations:
        ss_map = None
        sr_map = None
        test_object_url = None
        custom_map = None
        retry_count = None
        retry_interval = None
        maximum_reconnects = None

        for sr in configuration["audit"]["sr"]:
            if test_object_url is not None and "testObjectUrl" in sr:
                test_object_url = test_object_url + ";\t" + sr["testObjectUrl"]
            elif "testObjectUrl" in sr:
                test_object_url = sr["testObjectUrl"]

            if custom_map is not None and "customMap" in sr:
                custom_map = custom_map + ";\t" + sr["customMap"]
            elif "customMap" in sr:
                custom_map = sr["customMap"]

        if test_object_url is None:
            test_object_url = ""
        if custom_map is None:
            custom_map = ""

        for ss in configuration["audit"]["ss"]:
            if ss_map is not None and "ssmap" in ss:
                ss_map = ss_map + ";\t" + ss["ssmap"]
            elif "ssmap" in ss:
                ss_map = ss["ssmap"]

            if sr_map is not None and "srmap" in ss:
                sr_map = sr_map + ";\t" + ss["srmap"]
            elif "srmap" in ss:
                sr_map = ss["srmap"]

        if ss_map is None:
            ss_map = ""
        if sr_map is None:
            sr_map = ""

        for ohd in configuration["audit"]["ohd"]:
            if retry_count is not None and "retryCount" in ohd:
                retry_count = retry_count + ";\t" + str(ohd["retryCount"])
            elif "retryCount" in ohd:
                retry_count = str(ohd["retryCount"])

            if retry_interval is not None and "retryInterval" in ohd:
                retry_interval = retry_interval + ";\t" + str(ohd["retryInterval"])
            elif "retryInterval" in ohd:
                retry_interval = str(ohd["retryInterval"])

            if maximum_reconnects is not None and "maximumReconnects" in ohd:
                maximum_reconnects = maximum_reconnects + ";\t" + str(ohd["maximumReconnects"])
            elif "maximumReconnects" in ohd:
                maximum_reconnects = str(ohd["maximumReconnects"])

        if type(retry_count) is not str:
            retry_count = str(retry_count)
        if type(retry_interval) is not str:
            retry_interval = str(retry_interval)
        if type(maximum_reconnects) is not str:
            maximum_reconnects = str(maximum_reconnects)

        if retry_count is None:
            retry_count = ""
        if retry_interval is None:
            retry_interval = ""
        if maximum_reconnects is None:
            maximum_reconnects = ""


        line = configuration["propertyName"] + "," + \
               str(configuration["prod_Version"]) + "," + \
               test_object_url + "," + \
               custom_map + "," + \
               ss_map + "," + \
               sr_map + "," + \
               retry_count + "," +\
               retry_interval + "," +\
               maximum_reconnects

        debugWriter.write(line + "\n")
    debugWriter.close()


def main(args):
    """Bulk-download rule trees for all account configurations.

    The audit and report steps are commented out; only the rule download and
    configuration count are executed.

    Args:
        args: Unused.
    """
    global data
    prop = Property("~/.edgerc", "F-AC-4964243:1-2RBL", "STATEFARM")
    activations = []
    #Bulk fetchign configs
    data = Configuration("",prop,activations, True, None, 5)
    data.get_hostnames_in_config_versions()
    data.get_rules(True)
    #audit_config()
   # print(len(data.configurations))
    #print(data.configurations)
    #create_report()


main('')