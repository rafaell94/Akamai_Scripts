"""Akamai Domain Validation API (v1) client wrapper for searching domains."""
import json
from logging import config
import traceback

from core.connection import Connection


class DOM:
    """Client for the Akamai Domain Validation API (/domain-validation/v1)."""

    def __init__(self, edgerc, key, section="default"):
        """Create the underlying EdgeGrid Connection.

        Args:
            edgerc: Path to the .edgerc credentials file.
            key: Account switch key.
            section: Section of the .edgerc file to use.
        """
        self.con = Connection(edgerc, key, section)


    def search_domains(self, payload, includeALL = False):
        """Search domains via POST /domain-validation/v1/domains/search.

        Args:
            payload: Search payload dict (serialized to JSON).
            includeALL: Value of the includeAll query parameter.

        Returns:
            The value returned by ``Connection.execute_request``; request
            exceptions handled there may produce ``None``. Exceptions caught
            while preparing the request are returned as exception objects.
        """
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json', 'accept': 'application/json'}
            url = "/domain-validation/v1/domains/search?includeAll=" + str(includeALL)
            pdata = json.dumps(payload)
            response = self.con.execute_request("post", url, True, pheaders, pdata)

            return response
        except Exception as e:
            return e

   