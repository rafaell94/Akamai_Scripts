"""EdgeGrid-signed HTTP connection layer for the Akamai {OPEN} API.

Wraps a requests session authenticated with Akamai EdgeGridAuth and provides
retry-aware request execution with optional account switch key support.
"""
import requests
from urllib.parse import urljoin
from akamai.edgegrid import EdgeGridAuth, EdgeRc
import configparser
import traceback


class Connection:
    """EdgeGrid-authenticated session against an Akamai {OPEN} API host."""

    switchKey = None
    openapiObj = ""

    def __init__(self, edgerc, key=None, section="default"):
        """Build the signed session and set the account switch key.

        Args:
            edgerc: Path to the .edgerc file with Akamai API credentials.
            key: Account switch key; used only when section is "default".
            section: Section of the .edgerc file to read credentials from.
        """
        self.create_openapi_request(edgerc, section)  
        if section == "PS":
            self.switchKey = None
        else:
            self.switchKey = key
        


    # create a conection object using edgegrid module
    def create_openapi_request(self, edgercFile, section="default"):
        """Create an http request session and sign it with Akamai EdgeGridAuth.

        Stores the base URL and signed requests.Session in self.openapiObj.
        For non-default sections, also reads the account_key as switch key.

        Args:
            edgercFile: .edgerc file on disk containing Akamai API credentials.
            section: Section in the .edgerc file to use (default is "default").

        Returns:
            None. Populates self.openapiObj with 'baseurl' and 'request' keys;
            prints the error and traceback if the section is missing or the
            connection cannot be created.
        """
        try:
            edgerc = EdgeRc(edgercFile)
            section = section
            baseurl = 'https://{0}'.format(edgerc.get(section, 'host'))
            if self.switchKey is None or self.switchKey == "":
                self.switchKey = edgerc.get(section, 'account_key', fallback=None)
            s = requests.Session()
            s.auth = EdgeGridAuth.from_edgerc(edgerc, section)
            self.openapiObj = {}
            self.openapiObj.setdefault('baseurl', baseurl)
            self.openapiObj.setdefault('request', s)

        except configparser.NoSectionError:
            print("Section Default not found in edgerc file or file does not exists.\n\n")
        except:
            print("Undefined error occurred while creating the connection,please check below\n\n")
            traceback.print_exc()

    # This function does the actual requests.
    def execute_request(self, method, url, qs, pheaders=None, pdata=None):
        """Execute a signed HTTP request against the API, retrying on failure.

        Appends the account switch key to the URL when one is set, then issues
        the request (get/post/put/patch) up to 4 times until a 200/201/202 is
        returned. POST requests are attempted only once.

        Args:
            method: HTTP verb to use: "get", "post", "put" or "patch".
            url: API path (and query string) relative to the base URL.
            qs: Truthy when url already has a query string, so the switch key
                is appended with '&' instead of '?'.
            pheaders: Optional dict of HTTP headers.
            pdata: Optional request body for post/put/patch.

        Returns:
            requests.Response from the last attempt, or None if an exception
            occurred (the traceback is printed).
        """
        try:
            #Defines the final URL if this needs the account switch key added
            if self.switchKey is not None:
                if qs:
                    url = url + '&accountSwitchKey=' + self.switchKey
                else:
                    url = url + '?accountSwitchKey=' + self.switchKey

            # As we are dealing with thousands of request (complete account audit), some requests might fail, therefore we will
            # try more time until we get a 200 or we reach the max_attempt threshold
            # We also can hol between attempts, this might help on account with large number of assets, so we might end up hitting a
            # security controls on amount of requests.
            keepGoing = True
            counter = 0
            max_attempts = 4
            while keepGoing:
                if method == "get":
                    if pheaders is None:
                        result = self.openapiObj['request'].get(urljoin(self.openapiObj['baseurl'], url))
                    else:
                        result = self.openapiObj['request'].get(urljoin(self.openapiObj['baseurl'], url), headers=pheaders)
                elif method == "post":
                    result = self.openapiObj['request'].post(urljoin(self.openapiObj['baseurl'], url), headers=pheaders,
                                                             data=pdata)
                    counter = max_attempts -1
                elif method == "put":
                    result = self.openapiObj['request'].put(urljoin(self.openapiObj['baseurl'], url), headers=pheaders,
                                                            data=pdata)
                elif method == "patch":
                    result = self.openapiObj['request'].patch(urljoin(self.openapiObj['baseurl'], url), headers=pheaders,
                                                                            data=pdata)
                counter += 1
                if result.status_code == 200 or result.status_code == 201 or result.status_code == 202 or counter >= max_attempts:
                    keepGoing = False
            return result
        except:
            print("Error occured executing the http request, please check below for more details.")
            traceback.print_exc()

