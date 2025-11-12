import json
import traceback

from connection import Connection


class EDNS:

    def __init__(self, edgerc, key):
        self.con = Connection(edgerc, key)

    def get_zone_settings(self, zone):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json',"accept": "application/json"}
            return self.con.execute_request("get", '/config-dns/v2/zones/' + zone, False, pheaders)
        except Exception as e:
            return e

    def update_zone_settings(self, zone, data):
        try:
            # Executes the request
            headers = {'Content-Type': 'application/json', "accept": "application/json"}
            return self.con.execute_request("put", '/config-dns/v2/zones/' + zone, False, headers, data)

        except Exception as e:
            return e

    def get_record_sets(self, zone):
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json'}
            return self.con.execute_request("get", '/config-dns/v2/zones/' + zone + '/recordsets', False, pheaders)
        except Exception as e:
            return e


    

    def update_record_sets(self, zone, data):
        try:
            # Executes the request
            headers = {'Content-Type': 'application/json'}
            return self.con.execute_request("put", '/config-dns/v2/zones/' + zone + '/recordsets', False, headers, data)

        except Exception as e:
            return e
