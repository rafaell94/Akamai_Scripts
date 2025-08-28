import json
import traceback

from connection import Connection


class Contracts:

    def __init__(self, edgerc, key):
        self.con = Connection(edgerc, key)

    def get_contracts(self):
        try:
            # Executes the request
            headers = {"accept": "application/json"}
            return self.con.execute_request("get", '/contract-api/v1/contracts/identifiers?depth=TOP', True, headers)
        except Exception as e:
            return e
