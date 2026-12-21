"""Bulk-onboard hostnames onto Akamai property configurations.

Reads data/input/onboarding.csv, filters out hosts already onboarded in the account,
validates the remainder via DOM (Domain Ownership/Management) checks, and can add
origins, edge hostnames, and hostnames to PAPI configs and activate them in staging.
The configured ``main`` workflow is invoked at module import time as well as when
the file is run directly.
"""
from os import link
from unittest import result
from venv import create
import warnings

from click import group
from flask import config
import traceback


warnings.filterwarnings(
    "ignore",
    message=r"urllib3 v2 only supports OpenSSL.*",
    module=r"urllib3",
)

from core.property import Property
from core.dom import DOM
import csv
import time
import urllib3
import logging

urllib3.disable_warnings()

#Global Variables
edgerc= None
key = None
section = None
property = None
force_stage_base = None
contract_id = None
version_notes=""

def add_hostnames_to_config(property_details, hostnames_details):
    """Reuse or create edge hostnames and assign them to a property version.

    Fetches edge hostnames in the supplied contract and group, reuses an exact
    ``<hostname>.edgekey.net`` match when present, or creates one with the
    ``prd_Fresca``, ``ENHANCED_TLS``, and ``IPV4`` settings and the row's
    ``cert_id``. It then PATCHes the hostname-to-EHN assignments onto
    ``version_created``. The input ``property_details`` dict is mutated by
    adding a ``version`` key for that PATCH request.

    Args:
        property_details: Dict with propertyId, contractId, groupId, and
            version_created of the target property version.
        hostnames_details: Host dicts with "hostname" and "cert_id" keys.

    Side Effects:
        May create edge hostnames and updates hostname assignments on the
        specified property version.
    """
    printlog("\t\tSearching for existing edge hostnames or creating them")
    #get all EHNS in account
    ehns = property.get_ehns_in_account(property_details).json()["edgeHostnames"]["items"]
    ehn_payload = {}
    ehn_payload["add"] = []
    #creates EHNs and assigns the hostnames to the config
    counter = 1
    for host in hostnames_details:
        match = next((ehn for ehn in ehns if ehn.get("edgeHostnameDomain") == f'{host["hostname"]}.edgekey.net'), None)
        if match:
            printlog(f"\t\t\t{counter}) Reusing (!!!validate slot assignment!!!): {host['hostname']} -> {host['hostname']}.edgekey.net")
            ehn_id = match["edgeHostnameId"]
        else:
            #lets create the ehn
            payload = {
                "productId":"prd_Fresca",
                "domainPrefix": f'{host["hostname"]}',
                "domainSuffix":"edgekey.net",
                "secureNetwork":"ENHANCED_TLS",
                "ipVersionBehavior":"IPV4",
                "certEnrollmentId":f'{host["cert_id"]}'
            }
            response = property.create_ehn(property_details, payload)
            ehn_id_link = response.json()["edgeHostnameLink"]
            ehn_id = ehn_id_link.split("?")[0].rstrip("/").split("/")[-1]
           
            if response.status_code == 201:
                printlog(f"\t\t\t{counter}) Created: {host['hostname']} -> {host['hostname']}.edgekey.net")
            else:
                printlog(f"\t\t\t{counter}) Failed to create EHN for host: {host['hostname']}. Response: {response.text}")
        counter += 1
        #Lets add the hostname to the config now
        this_ehn = {
                "cnameFrom": f'{host["hostname"]}',
                "cnameType": "EDGE_HOSTNAME",
                "edgeHostnameId": ehn_id
        }
        ehn_payload["add"].append(this_ehn)

    printlog("\t\tAssigning the hostnames and ehns to the config")
    property_details["version"] = property_details.get("version_created")
    response = property.edit_hostnames_in_config(property_details, ehn_payload)

def add_hostnames_to_rules(rules, hostnames_details):
    """Insert per-hostname origin rules under the "Origins" child of a rule tree.

    Appends to the existing "Origins" child if present, otherwise creates one
    and inserts it at the top of the children list.

    Args:
        rules: Rule tree root (dict with a "children" list).
        hostnames_details: Host dicts with "hostname" and "origin" keys.

    Returns:
        The (mutated) rules dict.
    """
    if "children" in rules:
        match = next((child for child in rules["children"] if child.get("name") == "Origins"),None,)
        if match:
            counter =1
            for host in hostnames_details:
                
                printlog(f"\t\t\t{counter}) {host['hostname']} -> {host['origin']}")
                match["children"].append(get_json_origin(host["hostname"], host.get("origin")))
                counter += 1
        else:
            origins = {
                    "name": "Multi Host Origins",
                    "children": [],
                    "behaviors": [],
                    "criteria": [],
                    "criteriaMustSatisfy": "all"
            }
            counter = 1
            for host in hostnames_details:
                printlog(f"\t\t\t{counter}) {host['hostname']} -> {host['origin']}")
                origins["children"].append(get_json_origin(host["hostname"], host.get("origin")))
                counter += 1

            rules["children"].insert(0,origins)
    return rules

def build_configurations_data(hosts):
    """Group host rows by config_name.

    Args:
        hosts: List of host dicts from the onboarding CSV.

    Returns:
        Dict mapping config_name to a list of per-host dicts
        (cert_id, hostname, origin, config_source, group_id).
    """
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

def create_config(config_name, hostnames_details):
    """Create a property from a source config and onboard its hostnames.

    Creates a ``prd_Fresca`` property in the group from the first host row,
    searches for the source property named by that row's ``config_source``,
    and uses its active production version when available and
    ``force_stage_base`` is false; otherwise it selects the active staging
    version. It creates a CP code, adjusts the copied rule tree
    (including replacing its CP code and removing the ``Multi Host Origins``
    child), adds the requested origin rules, and uploads the rules as version 1.
    It then reuses or creates edge hostnames, assigns hostnames to the new
    property, and requests STAGING activation.

    Args:
        config_name: Name for the property and its CP code.
        hostnames_details: Non-empty list of onboarding row dicts. Each row
            supplies ``group_id``, ``config_source``, ``hostname``, ``origin``,
            and ``cert_id`` values.

    Side Effects:
        Creates a property and CP code, may create edge hostnames, updates the
        new property's rules and hostname assignments, and requests STAGING
        activation. These API operations are not transactional; an error can
        leave resources created by earlier steps in place.
    """
    group_id = None
    
    for host in hostnames_details:
        if "group_id" in host:
            group_id = host["group_id"]
            break

    config_details = {
        "propertyName": config_name,
        "contractId": contract_id,  # Replace with actual contract ID
        "groupId": group_id,      # Replace with actual group ID
        "productId": "prd_Fresca"
    }

    link = property.create_property(config_details).json()["propertyLink"]
    property_id = link.split("?")[0].rstrip("/").split("/")[-1]

    source_config_details = property.get_property_versions(hostnames_details[0]["config_source"]).json()["versions"]["items"]

    source_config_id = source_config_details[0]["propertyId"]
    source_config_version = None
    source_config_prod_version = None
    source_config_stg_version = None
    group_id = None
    for version in source_config_details:
        if "groupId" in version:
            group_id = version["groupId"]
        if version["productionStatus"] == "ACTIVE":
            source_config_prod_version = version["propertyVersion"]
            
        if version["stagingStatus"] == "ACTIVE":
            source_config_stg_version = version["propertyVersion"]

        if source_config_stg_version and source_config_prod_version:
            break
    if source_config_prod_version and not force_stage_base:
        source_config_version = source_config_prod_version
    else:
        source_config_version = source_config_stg_version

    source_config_details = {
            "propertyId": source_config_id,
            "contractId": contract_id,  # Replace with actual contract ID
            "groupId": group_id      # Replace with actual group ID
        }


    source_config_rules = property.get_config_rules(source_config_version, source_config_details, True).json()["rules"]

    payload= {
            "cpcodeName": config_name,
            "productId": "prd_Fresca"
    }
    
    cp_code = property.create_cp_code(config_details, payload).json()["cpcodeLink"]
    cp_code_id = cp_code.split("?")[0].rstrip("/").split("/")[-1].split("_")[-1]
    
    for behavior in source_config_rules["behaviors"]:
        if behavior["name"] == "origin":
            if behavior["options"]["hostname"] == "":
                behavior["options"]["hostname"] = "dummy111-origin.bny.com"
            if behavior["options"]["verificationMode"] == "PLATFORM_SETTINGS":
                behavior["options"]["customValidCnValues"] = [
                    "{{Origin Hostname}}",
                    "{{Forward Host Header}}"
                ]
                behavior["options"]["originCertsToHonor"] = "STANDARD_CERTIFICATE_AUTHORITIES"
                behavior["options"]["originSni"] = True
                behavior["options"]["standardCertificateAuthorities"] = [
                    "akamai-permissive"
                ]
                behavior["options"]["trueClientIpHeader"] = "True-Client-IP"
                behavior["options"]["verificationMode"] = "CUSTOM"
        if behavior["name"] == "cpCode":
            behavior["options"]= {
                "value": { "id": int(cp_code_id) },
                "enableDefaultContentProviderCode": False
            }

    

    children = []

    for child in source_config_rules["children"]:
        if child ["name"] != "Multi Host Origins":
            children.append(child)

    source_config_rules["children"] = children



    source_config_rules_new = {
        
        "rules": add_hostnames_to_rules(source_config_rules, hostnames_details),
        "comments": version_notes
    }
    
    config_details["propertyId"] = property_id
    config_details["version_created"] = 1
    update = property.update_property_version(config_details, None, source_config_rules_new)


    #creates EHNs and assigns the hostnames to the config
    add_hostnames_to_config(config_details, hostnames_details)
    printlog(f"\t\tActivating in the staging network")
    activation = property.activateNewConfigVersionInNetwork(config_details,version_notes, "STAGING", True)

    try:
        if activation.status_code in (200, 201):
            printlog(f"\t\tActivation to staging succeeded")
        else:
            print(f"\t\tActivation to staging failed.")
            logging.info(f"\t\tActivation to staging failed. Response: {activation.text}")
    except Exception as e:
        printlog(f"\t\tActivation to staging encountered an error: {str(e)}")

def dom_validation(hosts):
    """Validate hosts against DOM using DOMAIN, then WILDCARD, then HOST scopes.

    Hosts failing one scope are retried with the next; a host is valid if any
    scope validates it.

    Args:
        hosts: List of host dicts with a "hostname" key.

    Returns:
        Tuple of (validated_hosts, invalid_hosts).
    """
    valid_dom_domain, invalid_dom_domain = dom_validation_helper("DOMAIN", hosts)

    valid_dom_wildcard, invalid_dom_wildcard = dom_validation_helper("WILDCARD", invalid_dom_domain)

    valid_dom_host, invalid_dom_host = dom_validation_helper("HOST", invalid_dom_wildcard)

    result_valid = valid_dom_domain + valid_dom_wildcard + valid_dom_host

    return result_valid, invalid_dom_host

def dom_validation_helper(validation, hosts):
    """Query the DOM API for one validation scope and partition the hosts.

    Args:
        validation: Validation scope ("DOMAIN", "WILDCARD", or "HOST").
        hosts: List of host dicts with a "hostname" key.

    Returns:
        Tuple of (valid_dom, invalid_dom) based on which hostnames the DOM
        search response reports as VALIDATED.
    """

    dom = DOM(edgerc, key, section)
    dom_payload = {"domains": []}
    invalid_dom = []
    valid_dom = []
    for host in hosts:
        dom_payload["domains"].append({
            "domainName": host["hostname"],
            "validationScope": validation
        })
    result_jdom = dom.search_domains(dom_payload)
    if result_jdom.status_code != 200:
        raise ValueError("Cannot validate DOM: " + result_jdom.text)
    result_json = dom.search_domains(dom_payload).json()

    if "domains" in result_json:
        validated_names = {
            domain["domainName"].lower()
            for domain in result_json["domains"]
            if domain["domainStatus"] == "VALIDATED"
        }
    else:
        validated_names = set()
    # Partition the input hosts so none are silently dropped when the DOM
    # search response does not echo back a queried domain.
    for host in hosts:
        hostname = host["hostname"].lower()
        if hostname in validated_names:
            valid_dom.append(host)
        else:
            invalid_dom.append(host)

    return valid_dom, invalid_dom

def get_config_version(versions):
    """Pick the base property version to build on.

    Returns the production-active version unless force_stage_base is set or no
    production version is active, in which case the staging-active version is used.

    Args:
        versions: PAPI version items with productionStatus/stagingStatus fields.

    Returns:
        The selected propertyVersion number (or None if none is active).
    """
    #Find out version to work with
    prod_active= None
    stg_active = None
    latest = None
    version = None
    for version in versions:
        if version["productionStatus"] == "ACTIVE":
            prod_active = version["propertyVersion"]
        if  version["stagingStatus"] == "ACTIVE":
            stg_active = version["propertyVersion"]
        if latest is None or version["propertyVersion"] > latest:
            latest = version["propertyVersion"]

    if prod_active is not None and not force_stage_base:
        version = prod_active
    elif stg_active is not None:
        version = stg_active
    else:
        version = latest
    return version

def get_current_onboarded_hostnames(group_id, contract_id):
    """Fetch all hostnames currently onboarded in the account via PAPI.

    Args:
        group_id: Akamai group ID to query.
        contract_id: Akamai contract ID to query.

    Returns:
        Tuple of (hostname_list, hostname_details) where hostname_list is a list of
        detail dicts (group_id, config_name, config_id, contract_id, hostname, ehn)
        and hostname_details maps each cnameFrom hostname to its list of detail dicts.

        There seems to be a delay on the hostnames as recently onboarded hostnames do 
        not show up on the report, therefore we might need to use the slower recursive method
        build_current_onboarded_hostnames_by_group.
    """

    hostname_list = []
    hostname_details = {}
        
    response = property.get_hostnames_for_account(group_id,contract_id)
    hostnames = response.json()["hostnames"]
    for hostname in hostnames["items"]:
        if "productionCnameTo" in hostname:
            ehn = hostname["productionCnameTo"]
        else:
            ehn = hostname["stagingCnameTo"]
        detail = {
            "group_id": hostname["groupId"],
            "config_name": hostname["propertyName"],
            "config_id": hostname["propertyId"],
            "contract_id": hostname["contractId"],
            "hostname": hostname["cnameFrom"],
            "ehn": ehn,
        }
        hostname_list.append(detail)
        hostname_details.setdefault(hostname["cnameFrom"], []).append(detail)

    return hostname_list, hostname_details

def get_current_onboarded_hostnames_by_group_all():
    """Collect every onboarded hostname by walking all groups and properties.

    Iterates every group in the account, lists each property in the group, and
    fetches the hostnames of its active version (production, else staging,
    else latest). Slower but more complete than the account-level hostname
    lookup in build_current_onboarded_hostnames.
    it returns all hostanmes in properites either the config is active or not
    Returns:
        Tuple of (hostname_list, hostname_details):
            hostname_list: List of detail dicts (group/config/contract IDs,
                version info, hostname, and edge hostname).
            hostname_details: Dict mapping each hostname (cnameFrom) to the
                list of its detail dicts.
    """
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

def get_current_onboarded_hostnames_by_group_active(contract_id):
    """Collect hostname rows returned by the account endpoint for each group.

    Iterates the account's groups and calls
    :func:`get_current_onboarded_hostnames` for each group. It appends returned
    rows to ``hostname_list``; the current nested-loop check does not actually
    remove duplicates. When the same hostname key occurs in multiple groups,
    the dictionary union replaces its earlier detail list with the later one.

    Args:
        contract_id: Contract ID passed to the account hostname endpoint.

    Returns:
        Tuple of (hostname_list, hostname_details):
            hostname_list: List of hostname detail dicts returned by the
                account endpoint; duplicate hostnames may be present.
            hostname_details: Dict mapping each hostname (cnameFrom) to the
                detail list returned for its last matching group.
    """
    hostname_list = []
    hostname_details = {}
    groups = property.get_groups().json()["groups"]["items"]
    for group in groups:
        print(f"Processing properties in group {group['groupId']} -  {group['groupName']}")

        hostnames, details = get_current_onboarded_hostnames(group["groupId"], contract_id)

        for item_new in hostnames:
            for item_old in hostname_list:
                if item_old["hostname"] == item_new["hostname"]:
                    continue

            hostname_list.append(item_new)
        hostname_details = hostname_details | details

    return hostname_list, hostname_details

def get_json_origin(host, origin):
    """Build a PAPI rule-tree child rule that routes a hostname to its origin.

    Args:
        host: Hostname used as the rule name and hostname match criterion.
        origin: Origin server hostname for the origin behavior.

    Returns:
        Dict representing the rule (origin behavior + hostname criteria).
    """
    return {
    "name": f'{host}',
    "children": [],
    "behaviors": [
        {
            "name": "origin",
            "options": {
                "cacheKeyHostname": "REQUEST_HOST_HEADER",
                "compress": True,
                "customValidCnValues": [
                    "{{Origin Hostname}}",
                    "{{Forward Host Header}}"
                ],
                "enableTrueClientIp": True,
                "forwardHostHeader": "REQUEST_HOST_HEADER",
                "hostname": f'{origin}',
                "httpPort": 80,
                "httpsPort": 443,
                "ipVersion": "IPV4",
                "minTlsVersion": "DYNAMIC",
                "originCertificate": "",
                "originCertsToHonor": "STANDARD_CERTIFICATE_AUTHORITIES",
                "originSni": True,
                "originType": "CUSTOMER",
                "ports": "",
                "standardCertificateAuthorities": [
                    "akamai-permissive"
                ],
                "tlsVersionTitle": "",
                "trueClientIpClientSetting": False,
                "trueClientIpHeader": "True-Client-IP",
                "verificationMode": "CUSTOM"
            }
        }
    ],
    "criteria": [
        {
            "name": "hostname",
            "options": {
                "matchOperator": "IS_ONE_OF",
                "values": [
                    f'{host}'
                ]
            }
        }
    ],
    "criteriaMustSatisfy": "all"
}

def modify_config(config_name, hostnames_details, config_details):
    """Add hostname routes and assignments to an existing property, then activate it.

    Selects a base version using :func:`get_config_version`, fetches its rule
    tree, appends origin rules for the requested hostnames, creates and updates
    a new property version, assigns each hostname to an existing or newly
    created edge hostname, and requests activation on the STAGING network.

    Args:
        config_name: Property configuration name (used for logging context).
        hostnames_details: Host dicts to add to the config.
        config_details: PAPI version items for the property (from search).

    Side Effects:
        Creates a property version, may create edge hostnames, changes the
        version's rule tree and hostname assignments, and requests STAGING
        activation.
    """
    # get the config versio to use as based for the new hostnames additions
    version = get_config_version(config_details)     
    data = {
        "propertyId": config_details[0]["propertyId"],
        "contractId": config_details[0]["contractId"],
        "groupId": config_details[0]["groupId"]
    }

    #get current rule tree
    rules = property.get_config_rules(version, data, True).json()
    add_hostnames_to_rules(rules["rules"], hostnames_details)
    rules["comments"] = version_notes

    #create new version
    data["base_version"] = version
    created_version = property.create_property_version(data).json()["versionLink"]
    
    # versionLink looks like "/papi/v1/properties/prp_X/versions/114?contractId=...&groupId=..."
    # so take the last path segment before the query string
    # update the rule tree in the newly created version
    data["version_created"] = int(created_version.split("?")[0].rstrip("/").split("/")[-1])
    property.update_property_version(data, None, rules)

    #creates EHNs and assigns the hostnames to the config
    add_hostnames_to_config(data, hostnames_details)
    printlog(f"\t\tActivating in the staging network")
    activation = property.activateNewConfigVersionInNetwork(data, version_notes, "STAGING", True)
    if activation.status_code in (200, 201):
        printlog(f"\t\tActivation to staging succeeded")
    else:
        print(f"\t\tActivation to staging failed.")
        logging.info(f"\t\tActivation to staging failed. Response: {activation.text}")

def onboard_hosts(hosts):
    """Onboard hosts grouped by configuration name.

    For each config, searches PAPI for the property; if it exists, modifies it via
    modify_config, otherwise logs that the configuration does not exist.

    Args:
        hosts: Validated host dicts to onboard.
    """
    configurations = build_configurations_data(hosts)
    host_counter =1
    for config in configurations:
        printlog(f"\t{host_counter}) {config}")
        printlog(f"\t\tAdding Origins")
        # check whether the config exists:
        payload = {
            "propertyName": config
        }
        config_results = property.search_property(payload, configurations[config][0]["group_id"], contract_id).json()
   
        if  "versions" in config_results and "items" in config_results["versions"] and config_results["versions"]["items"]:
            # if config exists
            modify_config(config, configurations[config], config_results["versions"]["items"])
        else:
            # The config does not exist
            create_config(config, configurations[config])
        host_counter += 1

def printlog(message):
    """Log a message at INFO level and echo it to stdout."""
    logging.info(message)
    print(message) 

def read_onboarding_csv(file_path):
    """Read and validate the onboarding CSV file.

    Expects columns: group_id, cert_id, config_name, config_source, hostname,
    origin, sec_conf_name, sec_pol_name. group_id, cert_id, hostname, and origin
    must be non-empty on every row.

    Args:
        file_path: Path to the onboarding CSV (e.g., data/input/onboarding.csv).

    Returns:
        List of row dicts keyed by column name.

    Raises:
        ValueError: If the header row is missing/duplicated/incomplete, a row has
            the wrong number of fields, or a required value is empty.
    """
    headers = (
        "group_id",
        "cert_id", "config_name",
        "config_source", "hostname", "origin",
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

def validate_onboarding_status(onboarded_hosts, onboarded_host_details, hosts):
    """Split CSV hosts into not-yet-onboarded and already-onboarded lists.

    Args:
        onboarded_hosts: Unused list of currently onboarded host details.
        onboarded_host_details: Dict keyed by onboarded hostname.
        hosts: CSV rows to check.

    Returns:
        Tuple of (hosts_to_onboard, already_onboarded).
    """
    hosts_result = []
    already_onboarded = []
    for host in hosts:
        if host["hostname"] in onboarded_host_details:
            already_onboarded.append(host)
        else:
            hosts_result.append(host)
    return hosts_result, already_onboarded

def main(edgerc_value, key_value, section_value, force_stage_base_value, contract_id_value, csv_input, performe_recursive_active_hostanme_check, dry_run, versionNotes):
    """Run the bulk-onboarding workflow.

    Configures the global API client and account settings, reads and validates
    the onboarding CSV, checks for already-onboarded hostnames, and validates
    remaining hostnames through DOM scopes. If ``dry_run`` is false, it then
    creates or updates properties and requests STAGING activations. It logs to
    ``data/logs/onboarding.log`` and prints a summary and elapsed time.

    ``performe_recursive_active_hostanme_check`` controls the inventory lookup:
    true uses the hostname endpoint for the hard-coded group ``grp_135659``;
    false walks all groups and their properties using
    :func:`get_current_onboarded_hostnames_by_group_all`. Despite the parameter
    name, the true branch does not call the recursive active-property helper.

    Args:
        edgerc_value: Path to the EdgeGrid credentials file.
        key_value: Account switch key (if applicable to the selected section).
        section_value: Credentials section name in the EdgeGrid file.
        force_stage_base_value: When true, prefer staging as the source base
            version instead of production where the workflow supports it.
        contract_id_value: Contract ID used for PAPI operations.
        csv_input: Path to the onboarding CSV.
        performe_recursive_active_hostanme_check: Selects the hostname inventory
            lookup described above.
        dry_run: If true, perform reads and validation but skip property
            creation, updates, hostname assignment, and activation.

    Side Effects:
        Sets module globals used by helper functions, configures file logging,
        and performs Akamai API calls. When ``dry_run`` is false, calls that
        create or update resources and request activations.
    """

    global edgerc
    edgerc = edgerc_value
    global key
    key = key_value
    global section
    section = section_value
    global property
    property = Property(edgerc, key, section)
    global force_stage_base
    force_stage_base = force_stage_base_value
    global contract_id
    contract_id = contract_id_value
    global version_notes
    version_notes = versionNotes


    logging.basicConfig(
        filename="data/logs/onboarding.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    starttime = time.time() 
    
    printlog("Processing bulk onboarding started at " + time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(starttime)) + "\n")

    printlog("Reading onboarding CSV file")
    hosts = read_onboarding_csv(csv_input)
    
    printlog("Building list details of currently onboarded hosts")
    if performe_recursive_active_hostanme_check:
        #onboarded_hosts, onboarded_host_details = get_current_onboarded_hostnames("grp_135659", contract_id_value )
        onboarded_hosts, onboarded_host_details = get_current_onboarded_hostnames_by_group_active(contract_id_value)
    else:
        onboarded_hosts, onboarded_host_details = get_current_onboarded_hostnames_by_group_all()
    
    printlog("Validating onboarding status of newly request onboardings")
    hosts_to_onboard, already_onboarded = validate_onboarding_status(onboarded_hosts, onboarded_host_details, hosts)
    printlog(f"\tCSV hosts: {len(hosts)} | already onboarded: {len(already_onboarded)} | pending DOM validation: {len(hosts_to_onboard)}")
    
    printlog("Validating DOM status of newly request onboardings")
    hosts_to_onboard, invalid_hosts = dom_validation(hosts_to_onboard)
    printlog(f"\tDOM validated: {len(hosts_to_onboard)} | invalid DOM: {len(invalid_hosts)}")

    if not dry_run:
        printlog("Starting to onboard elegible hosts")
        onboard_hosts(hosts_to_onboard)


    if already_onboarded or invalid_hosts:
        printlog("\n\nSummary of onboarding results:")
    
    if already_onboarded:
        printlog("\n\tAlready onboarded hosts:")
        counter = 1
        for host in already_onboarded:
            print(f"\t\t{counter}. {host['hostname']}")
            counter += 1
    if invalid_hosts:
        printlog("\n\tInvalid hosts after DOM validation:")
        counter = 1
        for host in invalid_hosts:
            print(f"\t\t{counter}. {host['hostname']}")
            counter += 1
    
    endtime = time.time()
    printlog("\nProcessing bulk onboarding completed at " + time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(endtime)))
    hours, remainder = divmod(int(endtime - starttime), 3600)
    minutes, seconds = divmod(remainder, 60)
    printlog(f"Execution time: {hours} hours, {minutes} minutes, {seconds} seconds")
    # except Exception as e:
    #     printlog(f"An error occurred during bulk onboarding: \n\n\n{str(e)}\n\n")
    #     traceback.print_exc()
 
#main("/Users/rlopezso/.edgerc", "", "BNY", False, "ctr_F-1TSNB7", "data/input/onboarding 12-4-2026.csv", True, True, "Bulk onboard via script")
main("/Users/rlopezso/.edgerc", "", "BNY", False, "ctr_F-1TSNB7", "onboarding 12-4-2026.csv", True, True, "Bulk onboard via script")
#edgerc, key, section, force_stage_base, contract_id , csv_input, performe_recursive_active_hostanme_check, dry_run , version notes



#performe_recursive_active_hostanme_check
# true = check hostnames ton configs active 
#false = check hostnames in all configs regardless of active status