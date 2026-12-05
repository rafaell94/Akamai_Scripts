"""Akamai Property Manager API (PAPI v1) client wrapper.

Provides methods to search, read, create, clone, update and activate
properties, and to manage hostnames, edge hostnames, CP codes and groups.
"""
import json
from logging import config
import traceback

from connection import Connection


class Property:
    """Client for the Akamai Property Manager API (PAPI v1)."""

    def __init__(self, edgerc, key, section="default"):
        """Create the underlying EdgeGrid Connection.

        Args:
            edgerc: Path to the .edgerc credentials file.
            key: Account switch key.
            section: Section of the .edgerc file to use.
        """
        self.con = Connection(edgerc, key, section)

    def get_property_versions(self, config_name):
        """Search for a property by name via POST /papi/v1/search/find-by-value.

        Args:
            config_name: Property (configuration) name to search for.

        Returns:
            The value returned by ``Connection.execute_request``; this is
            normally a ``requests.Response`` and can be ``None`` if the
            connection handled a request exception. If this method catches an
            exception while preparing the request, it returns that exception.
        """
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json','PAPI-Use-Prefixes': 'true'}
            pdata = json.dumps({"propertyName": config_name})
            return self.con.execute_request("post", '/papi/v1/search/find-by-value', False, pheaders, pdata)
        except Exception as e:
            return e

    # this function gets the actual json, executes the http request.
    def get_config_rules(self, version, config, isJSON):
        """Fetch a property version's rule tree via GET .../versions/{v}/rules.

        Args:
            version: Property version number to fetch.
            config: Dict with 'propertyId', 'contractId' and 'groupId'.
            isJSON: If True request the default JSON rule tree; otherwise
                request the XML representation (Accept: text/xml).

        Returns:
            The value returned by ``Connection.execute_request``; see that
            method for its request-error behavior. Exceptions caught while
            preparing the request are returned as exception objects.
        """
        try:
            # perfomrs the http request
            url = "/papi/v1/properties/" + config["propertyId"] +  "/versions/" + str(version) + "/rules?contractId=" + config["contractId"] + "&groupId=" + config["groupId"]
            if isJSON:
                response = self.con.execute_request("get", url, True)
            else:
                pheaders = {'Accept': 'text/xml'}
                response = self.con.execute_request("get", url, True, pheaders)
            return response
        except Exception as e:
            return e

    def create_property_version(self, config):
        """Create a new property version via POST .../properties/{id}/versions.

        Args:
            config: Dict with 'propertyId', 'contractId', 'groupId' and
                'base_version' (the version to create the new one from).

        Returns:
            requests.Response for the version creation, or the raised
            exception.
        """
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

    def update_property_version(self, config, filepath, rules= None):
        """Upload a rule tree via PUT .../versions/{v}/rules with validation.

        Args:
            config: Dict with 'propertyId', 'version_created', 'contractId'
                and 'groupId'.
            filepath: Path to a JSON rules file to upload; if falsy, the
                `rules` argument is used instead.
            rules: Rule tree dict to upload when no filepath is given.

        Returns:
            The value returned by ``Connection.execute_request``; request
            exceptions handled there may produce ``None``. Exceptions caught
            while preparing the request are returned as exception objects.
        """
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json', 'PAPI-Use-Prefixes': 'true'}

            if filepath:
                with open(filepath) as file:
                    config_rules = json.load(file)
            else:
                config_rules = rules

            pdata = json.dumps(config_rules)

            url = "/papi/v1/properties/" + config['propertyId'] + "/versions/" + str(
                config['version_created']) + "/rules?contractId=" + config['contractId'] + "&groupId=" + config[
                      'groupId'] + "&validateRules=true"

            return self.con.execute_request("put", url, True, pheaders, pdata)
        except Exception as e:
            return e

    def activateNewConfigVersion(self, config, note, warnings=False, emails=list(['rlopezso@akamai.com'])):
        """Activate a property version on STAGING via POST .../activations.

        Args:
            config: Dict with 'propertyId', 'version_created', 'contractId'
                and 'groupId'.
            note: Activation note.
            warnings: If True, acknowledge all activation warnings.
            emails: List of notification email addresses.

        Returns:
            The value returned by ``Connection.execute_request``; request
            exceptions handled there may produce ``None``. Exceptions caught
            while preparing the request are returned as exception objects.
        """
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

            return response
        except Exception as e:
            return e

    def activateNewConfigVersionInNetwork(self, config, note, network, warnings=False, peerReviewer=False, customer=False, emails=list(['rlopezso@akamai.com']), ticket=False):
        """Activate a property version on a given network via POST .../activations.

        For PRODUCTION activations, a complianceRecord (peer reviewer,
        customer email, ticket id) is included in the payload.

        Args:
            config: Dict with 'propertyId', 'version_created', 'contractId'
                and 'groupId'.
            note: Activation note.
            network: Target network, "STAGING" or "PRODUCTION".
            warnings: If True, acknowledge all activation warnings.
            peerReviewer: Peer reviewer email for the compliance record.
            customer: Customer email for the compliance record.
            emails: List of notification email addresses.
            ticket: Ticket id for the compliance record.

        Returns:
            The value returned by ``Connection.execute_request``; request
            exceptions handled there may produce ``None``. Exceptions caught
            while preparing the request are returned as exception objects.
        """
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
        """Fetch all groups in the account via GET /papi/v1/groups.

        Returns:
            The value returned by ``Connection.execute_request``; exceptions
            handled there may produce ``None``. Exceptions caught while
            preparing the request are returned as exception objects.
        """
        try:
            # Executes the request
            return self.con.execute_request("get", '/papi/v1/groups', False)
        except Exception as e:
            return e

    def get_properties_in_group(self, group):
        """List the properties in a group via GET /papi/v1/properties.

        Args:
            group: Group dict with 'groupId' and 'contractIds' (the first
                contract id is used).

        Returns:
            The value returned by ``Connection.execute_request``; exceptions
            handled there may produce ``None``. Exceptions caught while
            preparing the request are returned as exception objects.
        """
        try:
            # First we need to fetch the configurations in the group.
            url = '/papi/v1/properties?contractId=' + group["contractIds"][0] + '&groupId=' + group["groupId"]
            return self.con.execute_request("get", url, True)
        except Exception as e:
            return e

    def get_hostnames_per_version(self, property, version, contract, group):
        """List a property version's hostnames via GET .../versions/{v}/hostnames.

        Args:
            property: Property id.
            version: Property version number.
            contract: Contract id.
            group: Group id.

        Returns:
            The value returned by ``Connection.execute_request``; exceptions
            handled there may produce ``None``. Exceptions caught while
            preparing the request are returned as exception objects.
        """
        try:
            url = '/papi/v1/properties/' + property + '/versions/' + str(version) + '/hostnames?contractId=' + contract + '&groupId=' + group
            return self.con.execute_request("get", url, True)
        except Exception as e:
            return e

    def get_hostnames_for_account(self, group_id, contract_id):
            """List account hostnames via GET /papi/v1/hostnames for a group/contract.

            Args:
                group_id: Group id.
                contract_id: Contract id.

            Returns:
                The value returned by ``Connection.execute_request``; request
                exceptions handled there may produce ``None``. Exceptions
                caught while preparing the request are returned as exception
                objects.
            """
            try:
                pheaders = {'Content-Type': 'application/json', 'PAPI-Use-Prefixes': 'true'}
                url = "/papi/v1/hostnames?contractId=" + contract_id + "&groupId=" + group_id
                return self.con.execute_request("get", url, True, pheaders)
            except Exception as e:
                return e

    def get_group_cpcodes_products(self, config):
        """List a group's CP codes (with products) via GET /papi/v1/cpcodes.

        Args:
            config: Dict with 'contractId' and 'groupId'.

        Returns:
            The value returned by ``Connection.execute_request``; exceptions
            handled there may produce ``None``. Exceptions caught while
            preparing the request are returned as exception objects.
        """
        try:
            # perfomrs the http request
            response = self.con.execute_request("get", "/papi/v1/cpcodes?contractId=" + config["contractId"]
                                                + "&groupId=" + config["groupId"], True)
            return response
        except Exception as e:
            return e

    def search_property(self, payload, group_id, contract_id):
            """Search properties via POST /papi/v1/search/find-by-value.

            Args:
                payload: Search payload dict (e.g. propertyName or hostname).
                group_id: Group id appended to the query string.
                contract_id: Contract id appended to the query string.

            Returns:
                The value returned by ``Connection.execute_request``; request
                exceptions handled there may produce ``None``. Exceptions
                caught while preparing the request are returned as exception
                objects.
            """
            try:
                # Executes the request
                pheaders = {'Content-Type': 'application/json','Accept': 'application/json', 'PAPI-Use-Prefixes': 'true'}
                pdata = json.dumps(payload)
                url = "/papi/v1/search/find-by-value?contractId=" + contract_id + "&groupId=" + group_id
                response = self.con.execute_request("post", url, True, pheaders, pdata)
                return response
            except Exception as e:
                return e

    def create_property(self, config):
        """Create a new property via POST /papi/v1/properties.

        Uses the latest rule format and no hostname bucket.

        Args:
            config: Dict with 'propertyName', 'productId', 'contractId' and
                'groupId'.

        Returns:
            The value returned by ``Connection.execute_request``; request
            exceptions handled there may produce ``None``. Exceptions caught
            while preparing the request are returned as exception objects.
        """
        try:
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

            return response
        except Exception as e:
            traceback.print_exc()
            return e
          
    def clone_property(self, config, version, propertyIdSource):
        """Clone an existing property via POST /papi/v1/properties with cloneFrom.

        Hostnames are not copied to the new property.

        Args:
            config: Dict with 'propertyName', 'productId', 'contractId' and
                'groupId' for the new property.
            version: Source property version to clone from.
            propertyIdSource: Id of the property to clone.

        Returns:
            The value returned by ``Connection.execute_request``; request
            exceptions handled there may produce ``None``. Exceptions caught
            while preparing the request are returned as exception objects.
        """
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

    def get_ehns_in_account(self, config):
        """List edge hostnames via GET /papi/v1/edgehostnames.

        Args:
            config: Dict with 'contractId' and 'groupId'.

        Returns:
            The value returned by ``Connection.execute_request``; exceptions
            handled there may produce ``None``. Exceptions caught while
            preparing the request are returned as exception objects.
        """
        try:
            # First we need to fetch the configurations in the group.
            url = '/papi/v1/edgehostnames?contractId=' + config["contractId"] + '&groupId=' + config["groupId"]
            return self.con.execute_request("get", url, True)
        except Exception as e:
            return e

    def create_ehn(self, config,payload):
            """Create an edge hostname via POST /papi/v1/edgehostnames.

            Args:
                config: Dict with 'contractId' and 'groupId'.
                payload: Edge hostname creation payload dict.

            Returns:
                The value returned by ``Connection.execute_request``; request
                exceptions handled there may produce ``None``. Exceptions
                caught while preparing the request are returned as exception
                objects.
            """
            try:
                # Executes the request
                pheaders = {'Content-Type': 'application/json', 'Accept': 'application/json', 'PAPI-Use-Prefixes': 'true'}

                url = "/papi/v1/edgehostnames?contractId=" + config['contractId'] + "&groupId=" + config['groupId']
                response = self.con.execute_request("post", url, True, pheaders, json.dumps(payload))

                return response
            except Exception as e:
                return e

    def edit_hostnames_in_config(self, config, payload):
        """Patch a property version's hostnames via PATCH .../versions/{v}/hostnames.

        Args:
            config: Dict with 'propertyId', 'version', 'contractId' and
                'groupId'.
            payload: Hostname patch payload dict.

        Returns:
            The value returned by ``Connection.execute_request``; request
            exceptions handled there may produce ``None``. Exceptions caught
            while preparing the request are returned as exception objects.
        """
        try:
            pheaders = {'Content-Type': 'application/json', 'Accept': 'application/json', 'PAPI-Use-Prefixes': 'true'}
            url = "/papi/v1/properties/" + config['propertyId'] + "/versions/" + str(config['version']) + "/hostnames?contractId=" + config['contractId'] + "&groupId=" + config['groupId']
            response = self.con.execute_request("patch", url, True, pheaders, json.dumps(payload))
            return response
        except Exception as e:
            return e    

    def create_cp_code(self, config,payload):
            """Create a CP code via POST /papi/v1/cpcodes.

            Args:
                config: Dict containing ``contractId`` and ``groupId``.
                payload: JSON-serializable CP code creation payload.

            Returns:
                The value returned by ``Connection.execute_request``; request
                exceptions handled there may produce ``None``. Exceptions
                caught while preparing the request are returned as exception
                objects.
            """
            try:
                # Executes the request
                pheaders = {'Content-Type': 'application/json', 'Accept': 'application/json', 'PAPI-Use-Prefixes': 'true'}

                url = "/papi/v1/cpcodes?contractId=" + config['contractId'] + "&groupId=" + config['groupId']
                response = self.con.execute_request("post", url, True, pheaders, json.dumps(payload))

                return response
            except Exception as e:
                return e


