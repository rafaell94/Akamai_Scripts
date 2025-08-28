import requests
from urllib.parse import urljoin
from akamai.edgegrid import EdgeGridAuth, EdgeRc
import configparser
import traceback


class Connection:

    switchKey = None
    openapiObj = ""

    def __init__(self, edgerc, key):
        self.switchKey = key
        self.create_openapi_request(edgerc)


    # create a conection object using edgegrid module
    def create_openapi_request(self, edgercFile):
        """Create http request object and signs it with Akamai EdgeGridAuth.

        Keyword Arguments:
        edgercFile -- .edgerc file on disk containing Akamai API credentials

        returns dictionary
        """
        try:
            edgerc = EdgeRc(edgercFile)
            section = 'default'
            baseurl = 'https://{0}'.format(edgerc.get(section, 'host'))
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
                    result = self.openapiObj['request'].get(urljoin(self.openapiObj['baseurl'], url))
                elif method == "post":
                    result = self.openapiObj['request'].post(urljoin(self.openapiObj['baseurl'], url), headers=pheaders,
                                                             data=pdata)
                    counter = max_attempts -1
                elif method == "put":
                    result = self.openapiObj['request'].put(urljoin(self.openapiObj['baseurl'], url), headers=pheaders,
                                                            data=pdata)
                counter += 1
                if result.status_code == 200 or result.status_code == 201 or result.status_code == 202 or counter >= max_attempts:
                    keepGoing = False
            return result
        except:
            print("Error occured executing the http request, please check below for more details.")
            traceback.print_exc()

