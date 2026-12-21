"""Akamai Contract API (v1) client wrapper for listing account contracts."""
import json
import traceback

from core.connection import Connection


class Contracts:
    """Client for the Akamai Contract API (/contract-api/v1)."""

    def __init__(self, edgerc, key):
        """Create the underlying EdgeGrid Connection.

        Args:
            edgerc: Path to the .edgerc credentials file.
            key: Account switch key.
        """
        self.con = Connection(edgerc, key)

    def get_contracts(self):
        """List top-level contract ids via GET /contract-api/v1/contracts/identifiers.

        Returns:
            requests.Response with the contract identifiers, or the raised
            exception.
        """
        try:
            # Executes the request
            headers = {"accept": "application/json"}
            return self.con.execute_request("get", '/contract-api/v1/contracts/identifiers?depth=TOP', True, headers)
        except Exception as e:
            return e
