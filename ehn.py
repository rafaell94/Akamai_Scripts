import json
import traceback

from connection import Connection


class EHN:

    def __init__(self, edgerc, key):
        self.con = Connection(edgerc, key)

    def get_edge_hostname_by_name(self, zone, record,includeDeliveryPolicy):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json'}
            return self.con.execute_request("get", '/hapi-internal/v1/dns-zones/' + zone + '/edge-hostnames/' + record + '?includeDeliveryPolicy=' + str(includeDeliveryPolicy), True, pheaders)
        except Exception as e:
            return e
    
    def patch_edge_hostname(self, zone, record, comments, statusUpdateEmail, pdata):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json-patch+json','Accept': 'application/json-patch+json'}

            return self.con.execute_request("patch", '/hapi-internal/v1/dns-zones/' + zone + '/edge-hostnames/' + record + "?comments=" + comments + "&statusUpdateEmail=" + statusUpdateEmail , True, pheaders, pdata)
        except Exception as e:
            return e

    def update_edge_hostname(self, zone, record, statusUpdateEmail, data):
        try:
            #print(data)
            # Executes the request
            headers = {'Content-Type': 'application/json'}
            return self.con.execute_request("put", '/hapi-internal/v1/dns-zones/' + zone + '/edge-hostnames/' + record + "?statusUpdateEmail=" + statusUpdateEmail , True, headers, data)

        except Exception as e:
            return e

    def delete_edge_hostname(self, zone, record, comments, statusUpdateEmail):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json-patch+json','Accept': 'application/json-patch+json'}
            return self.con.execute_request("deletes", '/hapi-internal/v1/dns-zones/' + zone + '/edge-hostnames/' + record + "?comments=" + comments + "&statusUpdateEmail=" + statusUpdateEmail , True, pheaders)
        except Exception as e:
            return e

    def get_certificate(self, zone, record):
        try:
            # perfomrs the http request
            response = self.con.execute_request("get", "/hapi-internal/v1/dns-zones/" + zone + "/edge-hostnames/" + record, False)
            return response
        except Exception as e:
            return e

   



