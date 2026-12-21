"""Akamai Certificate Provisioning System (CPS v2) API client wrapper."""
import json
import traceback

from core.connection import Connection


class Cps:
    """Client for the Akamai Certificate Provisioning System API (/cps/v2)."""

    def __init__(self, edgerc, key):
        """Create the underlying EdgeGrid Connection.

        Args:
            edgerc: Path to the .edgerc credentials file.
            key: Account switch key.
        """
        self.con = Connection(edgerc, key)

    def get_active_certificates(self, contract_id):
        """List active certificates via GET /cps/v2/active-certificates.

        Args:
            contract_id: Contract id to list certificates for.

        Returns:
            requests.Response with the active certificates, or the raised
            exception.
        """
        try:
            # Executes the request
            headers = {"accept": "application/vnd.akamai.cps.active-certificates.v2+json"}
            return self.con.execute_request("get", '/cps/v2/active-certificates?contractId=' + contract_id, True, headers)
        except Exception as e:
            return e
