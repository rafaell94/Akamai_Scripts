import warnings

warnings.filterwarnings(
    "ignore",
    message=r"urllib3 v2 only supports OpenSSL.*",
    module=r"urllib3",
)

from property import Property
from dom import DOM
import csv
import time
import urllib3
import logging

urllib3.disable_warnings()


edgerc= "/Users/rlopezso/.edgerc"
key = ""
section ="BNY"
property = Property(edgerc, key, section)
       
def read_onboarding_csv(file_path):
    headers = (
        "group_id",
        "cert_id", "config_name",
        "config_source", "hostname", "origin",
        "sec_conf_name", "sec_pol_name",
    )
    required = (
        "group_id", "cert_id", "hostname",
        "origin", 
    )

    with open(file_path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file, strict=True)
        if reader.fieldnames is None:
            raise ValueError("CSV file is missing a header row")
        reader.fieldnames = [name.strip() for name in reader.fieldnames]
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("CSV file has duplicate column names")
        missing_headers = [name for name in headers if name not in reader.fieldnames]
        if missing_headers:
            raise ValueError(f"CSV file is missing columns: {', '.join(missing_headers)}")

        rows = []
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"CSV row ending on line {reader.line_num} has an incorrect number of fields")
            missing_values = [name for name in required if not row[name].strip()]
            if missing_values:
                raise ValueError(
                    f"CSV row ending on line {reader.line_num} is missing required values: "
                    f"{', '.join(missing_values)}"
                )
            rows.append(row)
        return rows

def deploy():
    property = Property("/Users/rlopezso/.edgerc", "", "TCEAST")
    
    configuration = {
        "propertyName": "Onboarding-Test-00001",
        "productId": "prd_Fresca",
        "contractId": "ctr_1-5C13O2",
        "groupId": "grp_315874",
    }

    certificate = {
        "keySize": "2048",
        "keyType": "RSA",
        "secureNetwork": "ENHANCED_TLS",
        "sans": [
            "test.tceast.rafa.cr"
        ],
        "certificateName": "ccm.tceast.rafa.cr",
        "subject": {
            "commonName": "ccm.tceast.rafa.cr",
            "country": "CR",
            "locality": "Alajulea",
            "organization": "Rafa.cr",
            "state": "Alajuela"
        }
    }


    creation = property.create_property(configuration)

def build_current_onboarded_hostnames():

    hostname_list = []
    hostname_details = {}
    groups = property.get_groups().json()["groups"]["items"]
    for group in groups:
        print(f"Processing properties in group {group['groupId']} -  {group['groupName']}")
        properties = property.get_properties_in_group(group).json()["properties"]["items"]
        for prop in properties:
            version = None
            if prop["productionVersion"] != None:
                version = prop["productionVersion"]
            elif prop["stagingVersion"] != None:
                version = prop["stagingVersion"]
            else:
                version = prop["latestVersion"]
            hostnames = property.get_hostnames_per_version(prop["propertyId"], version, prop["contractId"], prop["groupId"]).json()
            if "hostnames" in hostnames and "items" in hostnames["hostnames"]:
                for hostname in hostnames["hostnames"]["items"]:
                    detail = {
                                "group_id": prop["groupId"],
                                "config_name": prop["propertyName"],
                                "config_id": prop["propertyId"],
                                "contract_id": prop["contractId"],
                                "version": version,
                                "productionVersion": prop["productionVersion"],
                                "stagingVersion": prop["stagingVersion"],
                                "latestVersion": prop["latestVersion"],
                                "hostname": hostname["cnameFrom"],
                                "ehn": hostname["cnameTo"]
                            }
                    hostname_list.append(detail)
                    hostname_details.setdefault(hostname["cnameFrom"], []).append(detail)

    return hostname_list, hostname_details

def validate_onboarding_status(onboarded_hosts, onboarded_host_details, hosts):
    hosts_result = []
    already_onboarded = []
    for host in hosts:
        if host["hostname"] in onboarded_host_details:
            already_onboarded.append(host)
        else:
            hosts_result.append(host)
    return hosts_result, already_onboarded

def dom_validation(hosts):
    valid_dom_domain, invalid_dom_domain = dom_validation_helper("DOMAIN", hosts)

    valid_dom_wildcard, invalid_dom_wildcard = dom_validation_helper("WILDCARD", invalid_dom_domain)

    valid_dom_host, invalid_dom_host = dom_validation_helper("HOST", invalid_dom_wildcard)

    result_valid = valid_dom_domain + valid_dom_wildcard + valid_dom_host

    return result_valid, invalid_dom_host

def dom_validation_helper(validation, hosts):

    dom = DOM(edgerc, key, section)
    dom_payload = {"domains": []}
    invalid_dom = []
    valid_dom = []
    for host in hosts:
        dom_payload["domains"].append({
            "domainName": host["hostname"],
            "validationScope": validation
        })

    result_dom = dom.search_domains(dom_payload).json()
    print(result_dom)
    for domain in result_dom["domains"]:
        match = next((host for host in hosts if host.get("hostname") == domain["domainName"]),None,)
        if domain["validationStatus"] == "VALIDATED":       
            valid_dom.append(match)
        else:
            invalid_dom.append(match)

    return valid_dom, invalid_dom

def printlog(message):
    logging.info(message)
    print(message) 

def build_configurations_data(hosts):
    configurations = {}
    for host in hosts:
        if host["config_name"] not in configurations:
            configurations[host["config_name"]] = []
        configurations[host["config_name"]].append({
            "cert_id": host.get("cert_id"),
            "hostname": host.get("hostname"),
            "origin": host.get("origin"),
            "config_source": host.get("config_source"),
            "group_id": host.get("group_id"),
        })
    return configurations

def addhostnamesToConfig(config, version):
    print("##########################################################################")
    print("##########################################################################")
    print(config)
    print(version)
    print("##########################################################################")
    print("##########################################################################")

def get_config_active_version(versions):
    #Find out version to work with
    prod_active= None
    stg_active = None
    version = None
    for version in versions:
        if version["productionStatus"] == "ACTIVE":
            prod_active = version["propertyVersion"]
        if  version["stagingStatus"] == "ACTIVE":
            stg_active = version["propertyVersion"]

    if prod_active is not None:
        version = prod_active
    else:
        version = stg_active
    return version
        
def onboard_hosts(hosts):
    configurations = build_configurations_data(hosts)

    print(configurations)

    for config in configurations:
        printlog(f"Onboarding configuration: {config}")

        # check whether the config exists:
        config_results = property.search_property(config).json()

        if  "versions" in config_results and "items" in config_results["versions"] and config_results["versions"]["items"]:
            # get the config versio to use as based for the new hostnames additions
            version = get_config_active_version(config_results["versions"]["items"])         

            addhostnamesToConfig(config, version)
        else:
            # The config does not exist
            printlog(f"Configuration {config} does not exist.")

def main():
    logging.basicConfig(
        filename="data/logs/onboarding.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    starttime = time.time() 
    
    printlog("Processing bulk onboarding started at " + time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(starttime)))
    
    printlog("Building list details of currently onboarded hosts")
    onboarded_hosts, onboarded_host_details = build_current_onboarded_hostnames()
    
    printlog("Reading onboarding CSV file")
    hosts = read_onboarding_csv("data/input/onboarding.csv")
    
    printlog("Validating onboarding status of newly request onboardings")
    hosts_to_onboard, already_onboarded = validate_onboarding_status(onboarded_hosts, onboarded_host_details, hosts)
    
    printlog("Validating DOM status of newly request onboardings")
    hosts_to_onboard, invalid_hosts = dom_validation(hosts_to_onboard)

    printlog("Starting to onboard elegible hosts")
    onboard_hosts(hosts_to_onboard)


    print("Already onboarded hosts:")
    counter = 1
    for host in already_onboarded:
        print(f"{counter}. {host['hostname']}")
        counter += 1

    print("\n\n")

    print("Invalid hosts after DOM validation:")
    counter = 1
    for host in invalid_hosts:
        print(f"{counter}. {host['hostname']}")
        counter += 1
    
    endtime = time.time()
    printlog("Processing bulk onboarding completed at " + time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(endtime)))
    hours, remainder = divmod(int(endtime - starttime), 3600)
    minutes, seconds = divmod(remainder, 60)
    printlog(f"Execution time: {hours} hours, {minutes} minutes, {seconds} seconds")
    

# deploy()

if __name__ == "__main__":
    main()
