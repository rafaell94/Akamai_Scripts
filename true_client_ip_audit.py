"""Account-wide audit of True Client IP settings in origin behaviors.

Walks each property's production rule tree collecting True Client IP options
and writes the findings to TCIP_audit.csv.
"""
import json
import traceback
from adv_mdt_parsing import AdvMdtParsing
from property import Property
from configurations import Configuration
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

data = None

def look_for_rule(configuration):
    """Initialize the result list and scan the production rule-tree JSON.

    Args:
        configuration: Configuration dict with a 'prod_Version_json' file
            path; receives a 'trueClientIp' list of findings.
    """
    configuration["trueClientIp"] = []
    if configuration['prod_Version_json'] is not None:
        with open(configuration['prod_Version_json']) as file:
            config = json.load(file)
        look_for_rule_helper(config["rules"], configuration)

def process_behaviors(behaviors, configuration):
    """Collect True Client IP options from each 'origin' behavior.

    Records enableTrueClientIp, trueClientIpHeader and
    trueClientIpClientSetting (defaulting to False when absent) into the
    configuration's 'trueClientIp' list.

    Args:
        behaviors: List of behavior dicts from a rule.
        configuration: Configuration dict with a 'trueClientIp' list.
    """
    for behavior in behaviors:
        audit_result = {}
        if behavior["name"] == "origin":
            if "enableTrueClientIp" in behavior["options"]:
                audit_result["enableTrueClientIp"] = behavior["options"]["enableTrueClientIp"]
            else:
                audit_result["enableTrueClientIp"] = False

            if "trueClientIpHeader" in behavior["options"]:
                audit_result["trueClientIpHeader"] = behavior["options"]["trueClientIpHeader"]
            else:
                audit_result["trueClientIpHeader"] = False

            if "trueClientIpClientSetting" in behavior["options"]:
                audit_result["trueClientIpClientSetting"] = behavior["options"]["trueClientIpClientSetting"]
            else:
                audit_result["trueClientIpClientSetting"] = False

            if len(audit_result) > 0:
                configuration["trueClientIp"].append(audit_result)

def look_for_rule_helper(rules, configuration):
    """Recursively process all rules in the tree.

    Args:
        rules: Rule (sub)tree dict with 'behaviors' and 'children'.
        configuration: Configuration dict passed to process_behaviors.
    """
    process_behaviors(rules["behaviors"], configuration)
    for child in rules['children']:
        look_for_rule_helper(child, configuration)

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
    """Write TCIP_audit.csv with per-configuration True Client IP results."""
    global data
    debugWriter = open("TCIP_audit.csv", "w")

    debugWriter.write("Configuration Name, Configuration Version in prod, True client IP Enabled, True client IP Header, True client IP Setting\n")
    for configuration in data.configurations:
        enable_true_client_ip = None
        true_client_ip_header = None
        true_client_ip_client_setting = None

        for tcip in configuration["trueClientIp"]:
            if enable_true_client_ip is not None and "enableTrueClientIp" in tcip:
                enable_true_client_ip = enable_true_client_ip + ";\t" + str(tcip["enableTrueClientIp"])
            elif "enableTrueClientIp" in tcip:
                enable_true_client_ip = str(tcip["enableTrueClientIp"])

            if true_client_ip_header is not None and "trueClientIpHeader" in tcip:
                true_client_ip_header = true_client_ip_header + ";\t" + str(tcip["trueClientIpHeader"])
            elif "trueClientIpHeader" in tcip:
                true_client_ip_header = str(tcip["trueClientIpHeader"])

            if true_client_ip_client_setting is not None and "trueClientIpClientSetting" in tcip:
                true_client_ip_client_setting = true_client_ip_client_setting + ";\t" + str(tcip["trueClientIpClientSetting"])
            elif "trueClientIpClientSetting" in tcip:
                true_client_ip_client_setting = str(tcip["trueClientIpClientSetting"])

        if type(enable_true_client_ip) is not str:
            enable_true_client_ip = str(enable_true_client_ip)
        if type(true_client_ip_header) is not str:
            true_client_ip_header = str(true_client_ip_header)
        if type(true_client_ip_client_setting) is not str:
            true_client_ip_client_setting = str(true_client_ip_client_setting)

        if enable_true_client_ip is None:
            enable_true_client_ip = ""
        if true_client_ip_header is None:
            true_client_ip_header = ""
        if true_client_ip_client_setting is None:
            true_client_ip_client_setting = ""


        line = configuration["propertyName"] + "," + \
               str(configuration["prod_Version"]) + "," + \
               enable_true_client_ip + "," + \
               true_client_ip_header + "," + \
               true_client_ip_client_setting

        debugWriter.write(line + "\n")
    debugWriter.close()


def main(args):
    """Bulk-fetch account configurations, audit them and write the report.

    Args:
        args: Unused.
    """
    global data
    prop = Property("/Users/rlopezso/.edgerc", "1-KKP3MG")
    #prop = Property("/Users/rlopezso/.edgerc", "1-6JHGX")
    activations = []
    #Bulk fetchign configs
    data = Configuration("",prop,activations, True)
    #List fetching configs
    #data = Configuration("/Users/rlopezso/PycharmProjects/akam/venv/include/list", prop, activations)
    data.get_rules()
    audit_config()
    #print(data.configurations)
    create_report()


main('')