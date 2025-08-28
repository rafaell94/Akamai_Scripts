import json
import traceback

from connection import Connection


class Cps:

    def __init__(self, edgerc, key):
        self.con = Connection(edgerc, key)

    def get_active_certificates(self, contract_id):
        try:
            # Executes the request
            headers = {"accept": "application/vnd.akamai.cps.active-certificates.v2+json"}
            return self.con.execute_request("get", '/cps/v2/active-certificates?contractId=' + contract_id, True, headers)
        except Exception as e:
            return e
