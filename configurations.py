import copy
import json
from logging import config
import traceback
import logging
from os import path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm
import os
import pickle
from xml.dom import minidom

class Configuration:

    def __init__(self, filepath, prop, activations, bulk=False, behavior_name=None, max_threads=7, loadfromfile=False, behavior_unique=False, ticket=False, description=""):
        # create list containing all data we will need
        try:
            self.prop = prop
            
            if not loadfromfile:
                self.configurations = []
                self.activations = activations
                self.notes = ""
                self.warnings = False
                self.peerReviewer = False
                self.customer = False
                self.emails = False
                self.ticket = ticket
                self.bulk = bulk
                self.behavior_name = behavior_name
                self.description = description
                self.behavior_unique = behavior_unique
                self.groups = None
                self.debug = False
                self.max = 20
                self.retries = 4
                self.max_threads = max_threads
                self.config_json_folder = "data/logs/" + str(datetime.now().timestamp())
                self.config_files_folder = self.config_json_folder + "/config_json"
                self.obj_destination = self.config_json_folder + "/" + 'configurations_data.pkl'
                self.searched_behaviors = ""
                

                if not os.path.exists(self.config_json_folder):
                    os.makedirs(self.config_json_folder)
                if not os.path.exists(self.config_files_folder):
                    os.makedirs(self.config_files_folder)

                self.log_file_name = self.config_json_folder + "/script"
                logging.basicConfig(filename=self.log_file_name + ".log", level=logging.DEBUG)
                self.logfile = open(self.log_file_name + ".txt", "a+")
                if bulk:
                    self.get_groups()
                    self.get_configurations_from_account()
                else:
                    self.get_configuration_list(filepath)
                    self.get_properties()

                self.totalConfigs = len(self.configurations)
                self.totalActiveConfigs = 0
            else:
                self.load_object(loadfromfile)
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + "  An error occurred initializing the base object. ----- " + ex + "\n")

    def get_configurations_from_account(self):
        try:
            print("\n\n")
            if self.groups is not None:
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_properties_in_group is iterated by the groups list
                    list(tqdm(executor.map(self.get_properties_in_group, self.groups, timeout=600), total=len(self.groups),
                              desc="Fetching all configurations in account within the " + str(len(self.groups)) + " groups",
                              unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": " + "  There are no groups to fetch configs from.\n")
        except Exception as e:
            self.logfile.write(str(datetime.now()) + ": " + "  An error occurred while attempting to fetch the configurations withtin the groups. ----- " + ex + "\n")

    def get_groups(self):
        try:
            counter = 0
            while counter < self.retries:
                self.logfile.write(str(datetime.now()) + ":  Fetching groups in account. Attempt #" + str(counter + 1) + " of " + str(self.retries) + " \n")
                counter += 1
                response = self.prop.get_groups()

                if not isinstance(response, Exception):
                    json_result = response.json()
                    if response.status_code == 200:
                        counter = 4
                        if "groups" in json_result and "items" in json_result["groups"]:
                            self.groups = json_result["groups"]["items"]
                        self.logfile.write(str(datetime.now()) + ": Groups Fetched ----- " + str(response.status_code) + " - " + response.reason + "\n")
                    else:
                        self.logfile.write(str(datetime.now()) + ": Error occured fetching the groups in the account ----- " +  json.dumps(json_result) + "\n")
                else:
                    ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                    self.logfile.write(str(datetime.now()) + ":  Fetching groups API CALL Failed -1 ----- " + ex + "\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ":  Fetching groups API CALL Failed. ----- " + ex +"\n")

    def get_properties_in_group(self, group):
        try:
            counter = 0
            while counter < self.retries:
                self.logfile.write(str(datetime.now()) + ":  Fetching properties in group " + group[
                    "groupName"] + ". Attempt #" + str(counter + 1) + " of " + str(self.retries) + " \n")
                counter += 1
                response = None
                # if self.debug:
                # if group["groupName"] == "Rafa Lab Testing":
                # response = self.prop.get_properties_in_group(group)
                # else:
                #   counter = 4
                # else:
                response = self.prop.get_properties_in_group(group)

                if not isinstance(response, Exception) and response is not None:
                    json_result = response.json()
                    if response.status_code == 200:
                        counter = 4
                        if "properties" in json_result and "items" in json_result["properties"]:
                            properties = json_result["properties"]["items"]
                            if properties is not None:
                                for config in properties:
                                    if self.debug:
                                        if self.max > 0 and config["productionVersion"] is not None:
                                            self.prepare_conf(config["propertyName"], config["accountId"],
                                                              config["contractId"],
                                                              config["groupId"], config["propertyId"],
                                                              config["latestVersion"],
                                                              config["productionVersion"], config["stagingVersion"])
                                            self.max = self.max - 1;
                                    else:
                                        self.prepare_conf(config["propertyName"], config["accountId"],
                                                          config["contractId"],
                                                          config["groupId"], config["propertyId"],
                                                          config["latestVersion"],
                                                          config["productionVersion"], config["stagingVersion"])
                            else:
                                self.logfile.write(str(datetime.now()) + ": No properties found in group " + group[
                                    "groupName"] + "\n")
                        else:
                            self.logfile.write(str(datetime.now()) + ": No properties found in group. -1 " + group[
                                "groupName"] + "\n")
                    else:
                        self.logfile.write(
                            str(datetime.now()) + ": Error occurred fetching the properties in the group " + group[
                                "groupName"] + "\n")
                elif response is None:
                    self.logfile.write(str(datetime.now()) + ":  Debug mode activated \n")
                else:
                    ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(
                str(datetime.now()) + ":  Fetching properties in group API CALL Failed. ----- " + ex + "\n")

    def get_configuration_list(self, filepath):
        try:
            if (path.exists(filepath)):
                # Let's read the input file which contains the configuration names to be affected.
                with open(filepath) as file:
                    for line in file:
                        # strip new line characters
                        line = line.rstrip()
                        if line:
                            self.prepare_conf(line)
            else:
                self.logfile.write(str(datetime.now()) + ": Error opening file " + filepath + ". It does not exists\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ":  Unrecognized Error occured, check details below. ----- " + ex + "\n")

    def prepare_conf(self, conf_name, account_id=None, contract_id=None, group_id=None, property_id=None, latest_ver=0,
                     prod_ver=0, stg_ver=0):
        conf = {"propertyName": conf_name}
        conf['accountId'] = account_id
        conf['productId'] = {}
        conf['cpCode'] = 0
        conf['json_data'] = None
        conf['contractId'] = contract_id
        conf['groupId'] = group_id
        conf['propertyId'] = property_id
        conf['latest_Version'] = latest_ver
        conf['prod_Version'] = prod_ver
        conf['stg_Version'] = stg_ver
        conf['latest_Version_json'] = None
        conf['prod_Version_json'] = None
        conf['stg_Version_json'] = None
        conf['version_created'] = 0
        conf['version_created_updated'] = False
        conf["STAGING_activated"] = False
        conf["PRODUCTION_activated"] = False
        conf['base_version'] = 0
        conf['base_version_type'] = "prod_Version" if prod_ver != 0 and prod_ver is not None else ("stg_Version" if stg_ver != 0 and stg_ver is not None else "latest_Version")
        conf['behavior_present'] = False
        conf['is_secure'] = None
        conf["behaviors"] = {} 
        self.configurations.append(conf)

    def get_properties(self):
        try:
            if self.configurations is not None:
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    list(tqdm(executor.map(self.get_properties_helper, self.configurations, timeout=600),
                              total=len(self.configurations),
                              desc="Fetching basic configurations data for " + str(len(self.configurations)) + " configurations",
                              unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": There are no configurations to fetch the info for\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ":  Error occurred while fetching the configurations info, please check below for more details. ----- " + ex + "\n")

    def get_properties_helper(self, config):
        try:
            counter = 0
            response = None

            while counter < self.retries:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting configuration versions. Attempt #" + str(counter + 1) + " of " + str(self.retries) + " \n")
                counter += 1
                response = self.prop.get_property_versions(config["propertyName"])

                if not isinstance(response, Exception):
                    json_result = response.json()
                    if response.status_code == 200:
                        counter = 4
                        if "versions" in json_result and "items" in json_result["versions"]:
                            versions = json_result["versions"]["items"]
                            # Execute only if result is not empty
                            if bool(versions):
                                config['accountId'] = versions[0]['accountId']
                                config['contractId'] = versions[0]['contractId']
                                config['groupId'] = versions[0]['groupId']
                                config['propertyId'] = versions[0]['propertyId']
                                # Lets iterate to fetch the config details we care and need
                                for version in versions:
                                    if version['propertyVersion'] > config['latest_Version']:
                                        config['latest_Version'] = version['propertyVersion']

                                    if version['productionStatus'] == 'ACTIVE':
                                        config['prod_Version'] = version['propertyVersion']

                                    if version['stagingStatus'] == 'ACTIVE':
                                        config['stg_Version'] = version['propertyVersion']
                            else:
                                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " No version info for the property\n")
                            
                            config['base_version_type'] = "prod_Version" if config['prod_Version'] != 0 and config['prod_Version'] is not None else ("stg_Version" if config['stg_Version'] != 0 and config['stg_Version'] is not None else "latest_Version")

                        else:
                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " No version info for the property. -1\n")
                    else:
                        self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Error Fetching configuration versions.\n")
                else:
                    ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                    self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Create API CALL Failed ----- " + ex + "\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": Error fetching property versions for configuration." + config["propertyName"] + " ----- " + ex + "\n")

    def get_rules(self,isJSON=True):
        try:
            if self.configurations is not None:
                new_conf = []
                for config in self.configurations:
                    if config[config["base_version_type"]] is not None and config[config["base_version_type"]] != 0:
                        new_conf.append(config)
                self.totalActiveConfigs = len(new_conf)
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    if isJSON:
                        list(tqdm(executor.map(self.get_rules_helper, new_conf, timeout=2000),
                              total=len(new_conf),
                              desc="Fetching configuration rules for " + str(len(new_conf)) + " configurations",
                              unit_scale=True))
                    else:
                        list(tqdm(executor.map(self.get_rules_helper_xml, new_conf, timeout=2000),
                                  total=len(new_conf),
                                  desc="Fetching configuration rules for " + str(len(new_conf)) + " configurations",
                                  unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": There are no configurations to fetch the json\n")
        except:
            self.logfile.write(str( datetime.now()) + ": Error occurred while fetching the configurations, please check below for more details. ----- " + traceback.format_exc() + "\n")

    def get_rules_helper(self, config):
        try:
            # Lets get the configuration rules for the prod version

            if config[config["base_version_type"]] is not None and config[config["base_version_type"]] != 0:
                counter = 0
                complete_conf_rules = None
                
                while counter < self.retries:
                    self.logfile.write(str(datetime.now()) + ": " + config["propertyName"]  + " Getting configuration rules for v" + str(config[config["base_version_type"]] ) + ". Attempt #" + str(counter+1) + " of " + str(self.retries) + " \n")
                    counter += 1
                    response = self.prop.get_config_rules(config[config["base_version_type"]] , config, True)

                    if not isinstance(response, Exception):
                        json_result = response.json()
                        if response.status_code == 200:
                            counter = 4

                        rules = {}
                        if response is not None and response.status_code == 200:
                            config["is_secure"] = json_result["rules"]["options"]["is_secure"]
                            filepath = self._get_config_files_folder() + "/" + config["propertyName"] + "_" + str(config[config["base_version_type"]])
                            config[config["base_version_type"] + '_json'] = filepath + ".json"
                            rules=json_result
                            with open(filepath + ".json", 'w') as json_file:
                                json.dump(rules,
                                            json_file,
                                            indent=2,        # controls spacing
                                            sort_keys=True   # optional: sorts keys alphabetically
                                        )
                            
                            if self.behavior_unique:
                                config['json_data'] = rules
                                self.search_behavior(config)
                                if not config["behavior_present"]:
                                    config["base_version"] = config[config["base_version_type"]]
                                    self.logfile.write(
                                        str(datetime.now()) + ": " + config["propertyName"] + " Base version set to " + str(
                                            config["base_version"])  + "\n")
                                config['json_data'] = None
                            else:
                                config["base_version"] = config[config["base_version_type"]]
                                self.logfile.write(
                                    str(datetime.now()) + ": " + config["propertyName"] + " Base version set to " + str(
                                        config["base_version"]) + "\n")

                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting ----- " + str(response.status_code) + " - " + response.reason + "\n")
                        else:
                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting ----- " + json.dumps(json_result) + "\n")
                        
                    else:
                        ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                        self.logfile.write(str(datetime.now()) + ": " + config[
                            "propertyName"] + " Getting API CALL Failed ----- " + ex + "\n")
            else:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting . There is no version to be fetched\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting . An error occurred while fetchign the config json. ----- " + ex+ "\n")

    def get_rules_helper_xml(self, config):
        try:
            # Lets get the configuration rules for the prod version

            if config[config["base_version_type"]] != 0:
                counter = 0
                complete_conf_rules = None
                while counter < self.retries:
                    self.logfile.write(str(datetime.now()) + ": " + config["propertyName"]  + " Getting configuration rules for v" + str(config[config["base_version_type"]] ) + ". Attempt #" + str(counter+1) + " of " + str(self.retries) + " \n")
                    counter += 1
                    response = self.prop.get_config_rules(config[config["base_version_type"]], config, False)


                    if not isinstance(response, Exception):
                        result = response.text
                        if response.status_code == 200:
                            counter = self.retries

                        rules = {}
                        if response is not None and response.status_code == 200:
                            xml_str = response.text or ""
                            try:
                                pretty_xml = minidom.parseString(xml_str).toprettyxml(indent="  ")
                            except Exception as e:
                                # Log why parsing failed + small snippet of content
                                self.logfile.write(
                                    f"{datetime.now()}: WARN pretty print failed: {e}. "
                                    f"First 300 chars: {xml_str[:300]!r}\n"
                                )
                                pretty_xml = xml_str  # fallback to raw text
                            filepath = self._get_config_files_folder() + "/" + config["propertyName"] + "_" + str(config[config["base_version_type"]])
                            with open(filepath + ".xml", "w") as xml_file:
                                xml_file.write(pretty_xml)

                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting ----- " + str(response.status_code) + " - " + response.reason + "\n")
                        else:
                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting ----- " + response.text + "\n")
                    else:
                        ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                        self.logfile.write(str(datetime.now()) + ": " + config[
                            "propertyName"] + " Getting API CALL Failed ----- " + ex + "\n")
            else:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting . There is no version to be fetched\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting . An error occurred while fetchign the config xml. ----- " + ex+ "\n")

    def read_modify_config(self):
        try:
            if self.configurations is not None:
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    list(tqdm(executor.map(self.read_modify_config_helper, self.configurations, timeout=600),
                              total=len(self.configurations),
                              desc="Searching through and/or modifying the configuration rules",
                              unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": There are no configurations to read/parse json rules\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": Error occurred while reading/parsing original files the configurations, please check below for more details. ----- " + ex + "\n")

    def read_modify_config_helper(self, config):
        try:
            if config["base_version"] != 0:
                self.load_config_file(config)

                if config["json_data"]  is not None:
                    self.select_action(config)

                config["json_data"] = None
            else:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Reading/Modifying . There is no base version to read/modify a new config\n")

        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config[
                "propertyName"] + " . An error occurred while trying to read the file from disk. ----- " + ex + "\n")

    def load_config_file(self, config):
        try:
            filename = self._get_config_files_folder() + "/" + config["propertyName"] + "_" + str(config[config['base_version_type']]) + ".json"
            with open(filename) as file:
                json_data = json.load(file)
            if 'errors' in config:
                del json_data["errors"]
            if 'warnings' in config:
                del json_data["warnings"]
            config["json_data"] = json_data
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config[
                    "propertyName"] + " . An error occurred while trying to read the file from disk - helper. ----- " + ex + "\n")

    def select_action(self, config, description = ""):
        try:
            if self.behavior_name.lower() == "datastream":
                self.datastream(config)
            if self.behavior_name.lower() == "report":
                self.lds(config)
            if self.behavior_name.lower() == "advanced":
                self.remove_adv(config)
            else:
                self.logfile.write(str(datetime.now()) + ": " + config[
                    "propertyName"] + " .The requested behavior ir not predefined, or non was instructed\n")
        except Exception as e:
             ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
             self.logfile.write(str(datetime.now()) + ": " + config[
                    "propertyName"] + " . An error occurred while trying to select am action. ----- " + ex + "\n")

    def datastream(self, config):
        try:
            new_rule = '{"name":"DataStream","children":[],"behaviors":[{"name":"datastream","options":{"streamType":"BEACON","enabled":true,"beaconStreamTitle":"","datastreamIds":""}}],"criteria":[],"criteriaMustSatisfy":"all"}'
            if not config["behavior_present"] and config["productId"] not in ["EdgeConnect"] and not isinstance(config['productId'], dict):
                if len(config["json_data"]['rules']['children']) > 0:
                    last_rule = config["json_data"]['rules']['children'][-1]
                    if last_rule["name"] == "Conditional Origin Group" or last_rule["name"] == "Cloudlets Origin Group":
                        config["json_data"]['rules']['children'][-1] = json.loads(new_rule)
                        config["json_data"]['rules']['children'].append(last_rule)
                    else:
                        config["json_data"]['rules']['children'].append(json.loads(new_rule))
                else:
                    config["json_data"]['rules']['children'].append(json.loads(new_rule))

                config["json_data"]['comments'] = "Adding " + self.behavior_name + " behavior"

                with open(config[config['base_version_type'] + "_json"] + ".new", 'w') as json_file:
                    json.dump(
                            config["json_data"], 
                            json_file,
                            indent=2,        # controls spacing
                            sort_keys=True   # optional: sorts keys alphabetically
                        )
            else:
                config['latest_Version_json'] = None
                config['prod_Version_json'] = None
                config['stg_Version_json'] = None
                config["base_version"] = 0
                self.logfile.write(str(datetime.now()) + ": " + config[
                    "propertyName"] + " . Either the behavior is already present, or the product is not supported.\n")

        except:
            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " . An error occurred while trying to insert the Datastream behavior in the rule set. ----- " + traceback.format_exc() +"\n")

    def lds(self, config):
        try:
            if config["productId"] not in ["EdgeConnect"] and not isinstance(config['productId'], dict):

                rule_tree = copy.deepcopy(config["json_data"]['rules'])
                self.look_for_rule(rule_tree)

                if rule_tree == config["json_data"]['rules']:
                    self.logfile.write(
                        str(datetime.now()) + ": " + config["propertyName"] + " No behavior found to be modified. ----- \n")
                    config["base_version"] = 0
                else:
                    config["json_data"]['rules'] = rule_tree
                    # correct the comment for the new version
                    config["json_data"]['comments'] = "Modifying LDS behavior"

                    with open(config[config['base_version_type'] + "_json"] + ".new", 'w') as json_file:
                        json.dump(config["json_data"], json_file)


            else:
                config['latest_Version_json'] = None
                config['prod_Version_json'] = None
                config['stg_Version_json'] = None
                config["base_version"] = 0
                self.logfile.write(str(datetime.now()) + ": " + config[
                    "propertyName"] + " . Either the behavior is not present, or the product is not supported.\n")

        except:
            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " . An error occurred while trying to modify the LDS behavior in the rule set. ----- " + traceback.format_exc() +"\n")

    def look_for_rule(self, rules):

        for behavior in rules["behaviors"]:
            if behavior["name"] == "report" and not behavior["options"]["logReferer"]:
                behavior["options"]["logReferer"] = True
        for child in rules['children']:
            self.look_for_rule(child)

    def create_new_configuration_versions(self):
        try:
            if self.configurations is not None:
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    list(tqdm(executor.map(self.create_new_configuration_versions_helper, self.configurations, timeout=2000),
                              total=len(self.configurations),
                              desc="Creating new config version",
                              unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": There are no configurations to create newer versions\n")
        except:
            self.logfile.write(str(datetime.now()) + ": Error occurred while creating the configurations, please check below for more details. ----- " + traceback.format_exc() + "\n")

    def create_new_configuration_versions_helper(self, config):
        try:
            # Lets get the configuration rules for the prod version
            if config["base_version"] != 0:
                counter = 0
                new_version_created = None
                while counter < self.retries:
                    self.logfile.write(str(datetime.now()) + ": " + config[
                        "propertyName"] + " Creating new configuration version based on v" + str(
                        config["base_version"]) + ". Attempt #" + str(counter+1) + " of " + str(self.retries) + " \n")
                    counter += 1
                    response  = self.prop.create_property_version(config)

                    if not isinstance(response, Exception):
                        json_result = response.json()
                        if response.status_code == 201:
                            counter = 4

                        if response is not None and response.status_code == 201:
                            version_link = response.json()
                            filename = os.path.basename(version_link["versionLink"])
                            filename_components = filename.split("?")
                            filename = filename_components[0]
                            config["version_created"] = int(filename)
                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Creating ----- " + str(response.status_code) + " - " + response.reason + "\n")
                        else:
                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Creating ----- " + json.dumps(json_result) + "\n")
                    else:
                        ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                        self.logfile.write(str(datetime.now()) + ": " + config[
                            "propertyName"] + " Create API CALL Failed ----- " + ex + "\n")
            else:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Creating . There is no base version to create a new config\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Creating . An error occurred. ----- " + ex + "\n")

    def update_new_configuration_versions(self):
        try:
            if self.configurations is not None:
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    list(tqdm(executor.map(self.update_new_configuration_versions_helper, self.configurations, timeout=2000),
                              total=len(self.configurations),
                              desc="Updating configuration rules",
                              unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": There are no configurations to update\n")
        except:
            self.logfile.write(str(datetime.now()) + ": Error occurred while updating the configurations, please check below for more details. ----- " + traceback.format_exc() + "\n")

    def update_new_configuration_versions_helper(self, config):
        try:
            # Lets get the configuration rules for the prod version
            if config["version_created"] != 0:
                counter = 0
                filepath = self._get_config_files_folder() + "/" + config["propertyName"] + "_" +  str(config["base_version"]) + ".json.new"
                while counter < self.retries:
                    self.logfile.write(str(datetime.now()) + ": " + config["propertyName"]  +" Updating configuration v" + str(config["version_created"]) + ". Attempt #" + str(counter+1) + " of " + str(self.retries) + " \n")
                    counter += 1
                    response  = self.prop.update_property_version(config, filepath)

                    if not isinstance(response, Exception):
                        json_result = response.json()

                        if response.status_code == 200:
                            counter = 4
                        if response is not None and response.status_code == 200:
                            config["version_created_updated"] = True
                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Update ----- " + str(response.status_code) + " - " + response.reason + "\n")
                        else:
                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Update ----- " +  json.dumps(json_result) + "\n")
                    else:
                        ex=''.join(traceback.format_exception(None,response, response.__traceback__))
                        self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Update API CALL Failed ----- " + ex + "\n")
            else:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Update  There is no version created to be updated\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Update . An error occurred. ----- " + ex + "\n")

    def activate_configuration_versions(self, note="", warnings=False, peerReviewer=False, customer=False, emails=list(['rlopezso@akamai.com'])):
        try:
            self.notes = note
            self.warnings = True
            self.peerReviewer = peerReviewer
            self.customer = customer
            self.emails = emails
            if self.configurations is not None:
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    list(tqdm(executor.map(self.activate_configuration_versions_helper, self.configurations, timeout=2000),
                              total=len(self.configurations),
                              desc="Activating configurations",
                              unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": There are no configurations to activate\n")
        except:
            self.logfile.write(str(
                datetime.now()) + ": Error occurred while activating the configurations, please check below for more details. ----- " + traceback.format_exc() + "\n")

    def activate_configuration_versions_helper(self, config):
        try:
            # Lets get the configuration rules for the prod version
            if config["version_created_updated"]:
                for activation in self.activations:
                    if not config[activation +"_activated"]:
                        counter = 0
                        while counter < self.retries:
                            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Activating configuration v" + str(config["version_created"]) + " in " + activation + ". Attempt #" + str(counter+1) + " of " + str(self.retries) + " \n")
                            counter += 1
                            if activation == "STAGING":
                                response = self.prop.activateNewConfigVersionInNetwork(config, self.notes, activation, self.warnings )
                            else:
                                response = self.prop.activateNewConfigVersionInNetwork(config, self.notes, activation, self.warnings ,self.peerReviewer, self.customer, self.emails, self.ticket)

                            if not isinstance(response, Exception):
                                json_result = response.json()
                                if response.status_code == 201:
                                    counter = 4
                                if response is not None and response.status_code == 201:
                                    config[activation +"_activated"] = True
                                    self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Activate (" + activation + ") ----- " + str(response.status_code) + " - " + response.reason + "\n")
                                else:
                                    self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Activate (" + activation + ") ----- " +  json.dumps(json_result) + "\n")
                            else:
                                ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Activate API CALL Failed ----- " + ex + "\n")
                    else:
                        self.logfile.write(str(datetime.now()) + ": " + config[
                            "propertyName"] + " Activation has already taken place\n")
            else:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Activate . There is no version with an updated rule tree to activate\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Activate . An error occurred. ----- " + ex +"\n")

    def save_object(self):
        try:
            obj_to_save = {"configurations": self.configurations}
            obj_to_save["activations"] = self.activations
            obj_to_save["notes"] = self.notes
            obj_to_save["warnings"] = self.warnings
            obj_to_save["peerReviewer"] = self.peerReviewer
            obj_to_save["customer"] = self.customer
            obj_to_save["emails"] = self.emails
            obj_to_save["ticket"] = self.ticket
            obj_to_save["bulk"] = self.bulk
            obj_to_save["behavior_name"] = self.behavior_name
            obj_to_save["behavior_unique"] = self.behavior_unique
            obj_to_save["groups"] = self.groups
            obj_to_save["debug"] = self.debug
            obj_to_save["max"] = self.max
            obj_to_save["retries"] = self.retries
            obj_to_save["max_threads"] = self.max_threads
            obj_to_save["config_json_folder"] = self.config_json_folder
            obj_to_save["config_files_folder"] = self._get_config_files_folder()
            obj_to_save["obj_destination"] = self.obj_destination
            obj_to_save["log_file_name"] = self.log_file_name
            obj_to_save["searched_behaviors"] = self.searched_behaviors
            obj_to_save["totalConfigs"] = self.totalConfigs
            obj_to_save["totalActiveConfigs"] = self.totalActiveConfigs

            with open(self.obj_destination, 'wb') as output:
                pickle.dump(obj_to_save, output, pickle.HIGHEST_PROTOCOL)

            print("\n\nObject with its current status has been saved to " + self.obj_destination)
            self.logfile.write(str(datetime.now()) + ": Object with its current status has been saved to " + self.obj_destination + "\n")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": An error occurred while trying to save the object. ----- " + ex + "\n")

    def load_object(self, file):
        try:
            with open(file, 'rb') as input:
                loadfromfile = pickle.load(input)

            self.configurations = loadfromfile["configurations"]
            self.activations = loadfromfile["activations"]
            self.notes = loadfromfile["notes"]
            self.warnings = loadfromfile["warnings"]
            self.peerReviewer = loadfromfile["peerReviewer"]
            self.customer = loadfromfile["customer"]
            self.emails = loadfromfile["emails"]
            self.ticket = loadfromfile["ticket"]
            self.bulk = loadfromfile["bulk"]
            self.behavior_name = loadfromfile["behavior_name"]
            self.behavior_unique = loadfromfile["behavior_unique"]
            self.groups = loadfromfile["groups"]
            self.debug = loadfromfile["debug"]
            self.max = loadfromfile["max"]
            self.retries = loadfromfile["retries"]
            self.max_threads = loadfromfile["max_threads"]
            self.config_json_folder = loadfromfile["config_json_folder"]
            self.config_files_folder = loadfromfile.get("config_files_folder", self.config_json_folder + "/config_json")
            self.obj_destination = self.config_json_folder + "/" + 'configurations_data.pkl'
            self.log_file_name = loadfromfile["log_file_name"]
            self.searched_behaviors = loadfromfile["searched_behaviors"]
            self.totalConfigs = loadfromfile["totalConfigs"]
            self.totalActiveConfigs = loadfromfile["totalActiveConfigs"]

            self.log_file_name = loadfromfile["log_file_name"]
            logging.basicConfig(filename=self.log_file_name + ".log", level=logging.DEBUG)
            self.logfile = open(self.log_file_name + ".txt", "a+")

            if not os.path.exists(self.config_json_folder):
                os.makedirs(self.config_json_folder)
            if not os.path.exists(self.config_files_folder):
                os.makedirs(self.config_files_folder)

            new_filename = self.obj_destination + str(datetime.now()) + ".old"
            os.rename(self.obj_destination, new_filename)

            self.log_file_name = self.config_json_folder + "/script"
            logging.basicConfig(filename=self.log_file_name + ".log", level=logging.DEBUG)
            self.logfile = open(self.log_file_name + ".txt", "a+")
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + "  An error occurred loading object from file. ----- " + ex + "\n")

    def _get_config_files_folder(self):
        folder = getattr(self, "config_files_folder", self.config_json_folder + "/config_json")
        if not os.path.exists(folder):
            os.makedirs(folder)
        return folder

    def search_behavior(self, config, tree=None):
        if tree is None:
            tree = config['json_data']["rules"]
        self.process_behaviors(tree["behaviors"], config)
        for child in tree['children']:
            self.search_behavior(config, child)

    def process_behaviors(self, behaviors, config):
        for beha in behaviors:
            if beha["name"] == self.behavior_name:
                config["behavior_present"] = True

    def get_products(self):
        try:
            if self.configurations is not None:
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    list(tqdm(executor.map(self.get_product_helper_1, self.configurations, timeout=2000),
                              total=len(self.configurations),
                              desc="Getting product infor for the configurations",
                              unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": There are no configurations to fetch the product\n")
        except:
            self.logfile.write(str(datetime.now()) + ": Error occurred while fetching the configurations product, please check below for more details. ----- " + traceback.format_exc() + "\n")

    def get_product_helper_1(self, config,  root=True, rule_tree=None):
        try:
            if config["base_version"] != 0:
                if root:
                    self.logfile.write(str(datetime.now()) + ": " + config[
                        "propertyName"] + " Getting Product\n")
                    self.load_config_file(config)
                    rule_tree = config["json_data"]["rules"]

                if config["cpCode"] == 0:
                    self.get_product_helper_2(rule_tree["behaviors"], config)
                    for child in rule_tree['children']:
                        self.get_product_helper_1(config, False, child)

                if root and isinstance(config['productId'], dict) and len(config['productId']) > 0:
                    result = {"products": config['productId'][0]["products"],
                              "cpcode": config['productId'][0]["id"]}
                    counter=0
                    temp = []
                    while counter < len(config['productId']):
                        cpcode = config['productId'][counter]
                        counter = counter +1
                        for value in result["products"]:
                            if value in cpcode["products"]:
                                temp.append(value)

                    if len(temp) == 0:
                        result["cpcode"] = 0
                    else:
                        config['productId'] = temp[0]
                        config["cpCode"] = result["cpcode"]

                config["json_data"] = None
            else:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting Product . There is no base version to get product for\n")

        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config[
                "propertyName"] + " Get Products . An error occurred. ----- " + ex + "\n")

    def get_product_helper_2(self, behaviors, config):
        for beha in behaviors:
            if beha["name"] == "cpCode":
                beha["propertyName"] = config["propertyName"]
                if "products" not in beha["options"]["value"]:
                    prod = self.get_products_helper_3(config, beha["options"]["value"]["id"])
                    if prod is not None:
                        beha["options"]["value"]["products"] = prod
                else:
                    if len(beha["options"]["value"]["products"]) == 1:
                        config['productId'] = beha["options"]["value"]["products"][0]
                        config["cpCode"] = beha["options"]["value"]["id"]
                        break;
                    else:
                        config['productId'][len(config['productId'])] = beha["options"]["value"]

    def get_products_helper_3(self,config, cp_code):
        try:
            counter = 0
            while counter < self.retries:
                self.logfile.write(str(datetime.now()) + ": " + config[
                    "propertyName"] + " Getting groups cpcodes and products. Attempt #" + str(counter+1) + " of " + str(self.retries) + " \n")
                counter += 1
                response  = self.prop.get_group_cpcodes_products(config)

                if not isinstance(response, Exception):
                    json_result = response.json()
                    if response.status_code == 200:
                        counter = 4

                    if response.status_code == 200:
                        if "cpcodes" in json_result and "items" in json_result["cpcodes"] and len(json_result["cpcodes"]["items"]) > 0:
                            for cpcode in json_result["cpcodes"]["items"]:
                                if cpcode["cpcodeId"] == "cpc_"+str(cp_code):
                                    self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Get Product  ----- " + str(response.status_code) + " - " + response.reason + "\n")
                                    return cpcode["productIds"]
                        else:
                            self.logfile.write(str(datetime.now()) + ": No cp codes/products found in group " + config["groupId"] + "\n")
                    else:
                        self.logfile.write(str(datetime.now()) + ":  Error fetching cpcodes/products from group -" + config["groupId"] + "\n")
                else:
                    ex = ''.join(traceback.format_exception(None, response, response.__traceback__))
                    self.logfile.write(str(datetime.now()) + ":  Fetch cp codes/products from group " + config["groupId"] + " API CALL Failed -1 ----- " + ex + "\n")
            self.logfile.write(
                str(datetime.now()) + ": No cp codes/products found in group -1 " + config["groupId"] + "\n")
            return None
        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": Fetch cp codes/products from group " + config["groupId"] + " API CALL Failed ----- " + ex + "\n")

    def remove_adv(self, config):
        try:
            rule_tree = copy.deepcopy(config["json_data"]['rules'])
            self.remove_adv_helper(rule_tree)

            if rule_tree == config["json_data"]['rules']:
                self.logfile.write(
                    str(datetime.now()) + ": " + config["propertyName"] + " No behavior found to be modified. ----- \n")
                config["base_version"] = 0
            else:
                config["json_data"]['rules'] = rule_tree
                # correct the comment for the new version
                config["json_data"]['comments'] = "Remove advanced behavior with description " + self.description

                with open(config[config['base_version_type'] + "_json"] + ".new", 'w') as json_file:
                    json.dump(
                            config["json_data"], 
                            json_file,
                            indent=2,        # controls spacing
                            sort_keys=True   # optional: sorts keys alphabetically
                        )
        except:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " . An error occurred while trying to modify the LDS behavior in the rule set. ----- " + traceback.format_exc() +"\n")

    def remove_adv_helper(self, rules):
        rules["behaviors"] = [
            behavior for behavior in rules["behaviors"]
            if not (
                behavior["name"] == "advanced" and
                behavior["options"]["description"] == self.description
            )
        ]

        for child in rules['children']:
            self.remove_adv_helper(child)

    def get_behaviors(self, behavior_list):
        try:
            if self.configurations is not None:
                self.searched_behaviors = behavior_list
                
                new_conf = []
                for config in self.configurations:
                    if config[config["base_version_type"]] is not None and config[config["base_version_type"]] != 0:
                        new_conf.append(config)
                # start multithreading execution
                with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
                    # tqdm helps printing the progress bar
                    # the function get_property is iterated by the groups list
                    list(tqdm(executor.map(self.get_behaviors_helper, new_conf, timeout=2000),
                              total=len(new_conf),
                              desc="Getting behaviors (" + ", ".join(behavior_list) + ") in the configurations",
                              unit_scale=True))
            else:
                self.logfile.write(str(datetime.now()) + ": There are no configurations to get behaviors for\n")
        except:
            self.logfile.write(str(datetime.now()) + ": Error occurred while getting the behaviors for the configurations, please check below for more details. ----- " + traceback.format_exc() + "\n")

    def get_behaviors_helper(self, config):
        try:
            
            if config[config["base_version_type"]] is not None:
                self.load_config_file(config) 
                self.fetch_behavior(config)

                config["json_data"] = None
            else:
                self.logfile.write(str(datetime.now()) + ": " + config["propertyName"] + " Getting behaviors. There is no base version to get behaviors for\n")

        except Exception as e:
            ex = ''.join(traceback.format_exception(None, e, e.__traceback__))
            self.logfile.write(str(datetime.now()) + ": " + config[
                "propertyName"] + " Get behaviors . An error occurred. ----- " + ex + "\n")

    def fetch_behavior(self, config, tree=None):
        if tree is None:
            tree = config['json_data']["rules"]
        self.fetch_behavior_helper(tree["behaviors"], config)
        for child in tree['children']:
            self.fetch_behavior(config, child)

    def fetch_behavior_helper(self, behaviors, config):
        for beha in behaviors:
            if beha["name"] in self.searched_behaviors:
                if "behaviors" not in config:
                    config["behaviors"] = {}
                if beha["name"] not in config["behaviors"]:
                    config["behaviors"][beha["name"]] = []   
                config["behaviors"][beha["name"]].append(beha["options"])