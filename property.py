import json
from logging import config
import traceback

from connection import Connection


class Property:

    def __init__(self, edgerc, key, section="default"):
        self.con = Connection(edgerc, key, section)

    def get_property_versions(self, config_name):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json','PAPI-Use-Prefixes': 'true'}
            pdata = json.dumps({"propertyName": config_name})
            return self.con.execute_request("post", '/papi/v1/search/find-by-value', False, pheaders, pdata)
        except Exception as e:
            return e

    # this function gets the actual json, executes the http request.
    def get_config_rules(self, version, config, isJSON):
        try:
            # perfomrs the http request
            if isJSON:
                response = self.con.execute_request("get", "/papi/v1/properties/" + config["propertyId"] +
                                                "/versions/" + str(version) + "/rules?contractId=" + config["contractId"]
                                                + "&groupId=" + config["groupId"], True)
            else:
                pheaders = {'Accept': 'text/xml'}
                response = self.con.execute_request("get", "/papi/v1/properties/" + config["propertyId"] +
                                                    "/versions/" + str(version) + "/rules?contractId=" + config[
                                                        "contractId"]
                                                    + "&groupId=" + config["groupId"], True, pheaders)
            return response
        except Exception as e:
            return e

    def create_property_version(self, config):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json', 'PAPI-Use-Prefixes': 'true'}
            if config['base_version'] > 0:
                pdata = json.dumps({"createFromVersion": config['base_version']})
            url = "/papi/v1/properties/" + config['propertyId'] + "/versions?contractId=" + config['contractId'] + "&groupId=" + config['groupId']
            response = self.con.execute_request("post", url, True, pheaders, pdata)

            return response
        except Exception as e:
            return e

    def update_property_version(self, config, filepath):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json', 'PAPI-Use-Prefixes': 'true'}

            with open(filepath) as file:
                config_rules = json.load(file)

            pdata = json.dumps(config_rules)

            url = "/papi/v1/properties/" + config['propertyId'] + "/versions/" + str(
                config['version_created']) + "/rules?contractId=" + config['contractId'] + "&groupId=" + config[
                      'groupId'] + "&validateRules=true"

            return self.con.execute_request("put", url, True, pheaders, pdata)
        except Exception as e:
            return e

    def activateNewConfigVersion(self, config, note, warnings=False, emails=list(['rlopezso@akamai.com'])):
        try:
            pheaders = {'Content-Type': 'application/json', 'PAPI-Use-Prefixes': 'true'}
            payload = {
                "propertyVersion": config['version_created'],
                "network": "STAGING",
                "note": note,
                "notifyEmails": emails
            }

            if warnings:
                payload["acknowledgeAllWarnings"] = True

            url = "/papi/v1/properties/" + config['propertyId'] + "/activations?contractId=" + config['contractId'] \
                  + "&groupId=" + config['groupId']

            response = self.con.execute_request("post", url, True, pheaders, json.dumps(payload))
            print(response.reason)
            print(pheaders)
            print(payload)

            return response
        except Exception as e:
            return e

    def activateNewConfigVersionInNetwork(self, config, note, network, warnings=False, peerReviewer=False, customer=False, emails=list(['rlopezso@akamai.com']), ticket=False):
        try:
            pheaders = {'Content-Type': 'application/json', 'PAPI-Use-Prefixes': 'true'}
            payload = {
                "propertyVersion": config['version_created'],
                "network": network,
                "note": note,
                "notifyEmails": emails,
            }

            if warnings:
                payload["acknowledgeAllWarnings"] = True

            if network == "PRODUCTION":
                payload["complianceRecord"] = {
                    "noncomplianceReason": "NONE",
                    "unitTested": True,
                    "peerReviewedBy": peerReviewer,
                    "customerEmail": customer,
                    "ticketId": ticket
                }

            url = "/papi/v1/properties/" + config['propertyId'] + "/activations?contractId=" + config['contractId'] \
                  + "&groupId=" + config['groupId']

            response = self.con.execute_request("post", url, True, pheaders, json.dumps(payload))
            return response
        except Exception as e:
            return e

    # Fetches all groups in the account
    def get_groups(self):
        try:
            # Executes the request
            return self.con.execute_request("get", '/papi/v1/groups', False)
        except Exception as e:
            return e

    def get_properties_in_group(self, group):
        try:
            # First we need to fetch the configurations in the group.
            url = '/papi/v1/properties?contractId=' + group["contractIds"][0] + '&groupId=' + group["groupId"]
            return self.con.execute_request("get", url, True)
        except Exception as e:
            return e

    def get_group_cpcodes_products(self, config):
        try:
            # perfomrs the http request
            response = self.con.execute_request("get", "/papi/v1/cpcodes?contractId=" + config["contractId"]
                                                + "&groupId=" + config["groupId"], True)
            return response
        except Exception as e:
            return e

    def create_property(self, config):
        try:
            print("1")
            # Executes the request
            pheaders = {'Content-Type': 'application/json', 'PAPI-Use-Prefixes': 'true'}
            pdata = json.dumps({
                "propertyName": config['propertyName'],
                "productId": config['productId'],
                "ruleFormat": "latest",
                "useHostnameBucket": False
                })
            url = "/papi/v1/properties?contractId=" + config['contractId'] + "&groupId=" + config['groupId']
            response = self.con.execute_request("post", url, True, pheaders, pdata)
            print(response.status_code)
            print(response.text)
            return response
        except Exception as e:
            return e
        

    def clone_property(self, config, version, propertyIdSource):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json', 'PAPI-Use-Prefixes': 'true'}
            pdata = json.dumps({
                "propertyName": config['propertyName'],
                "productId": config['productId'],
                "ruleFormat": "latest",
                "useHostnameBucket": False,
                "cloneFrom": {
                    "copyHostnames": False,
                    "version": version,
                    "propertyId": propertyIdSource
                }
                })
            url = "/papi/v1/properties?contractId=" + config['contractId'] + "&groupId=" + config['groupId']
            response = self.con.execute_request("post", url, True, pheaders, pdata)

            return response
        except Exception as e:
            return e





