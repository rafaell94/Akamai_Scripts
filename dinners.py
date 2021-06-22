import json
import traceback
from dinners_migration import DinnersMigration
from property import Property
from configurations import Configuration
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

data = None
#jons origins -> <forward:populate-cname-chain.host>%(PMUSER_GTM)</forward:populate-cname-chain.host>
#GTM choicde chilkd rules creation.
#SAN from default origin rule

def look_for_rule(configuration):
    if configuration['prod_Version_json'] is not None:
        with open(configuration['prod_Version_json']) as file:
            config = json.load(file)
        look_for_rule_helper(config["rules"], configuration)

def process_adv_mdt(xml, configuration):
    global data
    dinners = DinnersMigration(xml)
    configuration["environments"] = dinners.environments


def process_behaviors(behaviors, configuration):
    origin = {}
    counter_origin = 0
    datacenter = {}
    counter_dc = 0
    for behavior in behaviors:
        if behavior["name"] == "edgeLoadBalancingAdvanced":
            header = "<?xml version = \"1.0\" ?><configs xmlns:cache = \"uri:akamai.com/metadata/cache/5.0\" xmlns:edgeservices = \"uri:akamai.com/metadata/edgeservices/5.0\" xmlns:config = \"uri:akamai.com/metadata/config/5.0\" xmlns:network = \"uri:akamai.com/metadata/network/5.0\" xmlns:auth = \"uri:akamai.com/metadata/auth/5.0\" xmlns:match = \"uri:akamai.com/metadata/match/5.0\" xmlns:forward = \"uri:akamai.com/metadata/forward/5.0\" xmlns:comment = \"uri:akamai.com/metadata/comment/5.0\" xmlns:akamai = \"uri:akamai.com/metadata/akamai/5.0\" xmlns:security = \"uri:akamai.com/metadata/security/5.0\" xmlns:reporting = \"uri:akamai.com/metadata/reporting/5.0\" xmlns:edgecomputing = \"uri:akamai.com/metadata/edgecomputing/5.0\" xmlns:assign = \"uri:akamai.com/metadata/assign/5.0\" >"
            xml = header + behavior["options"]['xml'] + "</configs>"
            process_adv_mdt(xml, configuration)
        elif behavior["name"] == "edgeLoadBalancingOrigin":
            origin[counter_origin] = {}
            origin[counter_origin]["id"] = behavior["options"]["id"]
            origin[counter_origin]["description"] = behavior["options"]["description"]
            origin[counter_origin]["hostname"] = behavior["options"]["hostname"]
            origin[counter_origin]["sessionPersistenceTitle"] = behavior["options"]["sessionPersistenceTitle"]
            origin[counter_origin]["enableSessionPersistence"] = behavior["options"]["enableSessionPersistence"]
            origin[counter_origin]["cookieName"] = behavior["options"]["cookieName"]
            counter_origin = counter_origin + 1
        elif behavior["name"] == "edgeLoadBalancingDataCenter":
            datacenter[counter_dc] = {}
            datacenter[counter_dc]["originId"] = behavior["options"]["originId"]
            datacenter[counter_dc]["description"] = behavior["options"]["description"]
            datacenter[counter_dc]["hostname"] = behavior["options"]["hostname"]
            datacenter[counter_dc]["cookieName"] = behavior["options"]["cookieName"]
            datacenter[counter_dc]["failoverTitle"] = behavior["options"]["failoverTitle"]
            datacenter[counter_dc]["enableFailover"] = behavior["options"]["enableFailover"]
            counter_dc = counter_dc + 1

    configuration["origins"] = origin
    configuration["datacenters"] = datacenter


def look_for_rule_helper(rules, configuration):
    if rules["name"].lower() == "edge load balancing":
        process_behaviors(rules["behaviors"], configuration)
    else:
        for child in rules['children']:
            look_for_rule_helper(child, configuration)

def modify_config():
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

def main(args):
    global data
    prop = Property("/Users/rlopezso/.edgerc", "1-14300Z9")
    file="/Users/rlopezso/PycharmProjects/akam/venv/include/list"
    activations = []
    data = Configuration(file,prop,activations)
    data.get_rules()
    modify_config()
    print(data.configurations)



main('')

