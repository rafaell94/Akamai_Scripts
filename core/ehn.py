"""Akamai internal Hostname API (HAPI) client wrapper for edge hostnames.

Reads, patches, updates and deletes edge hostname records under
/hapi-internal/v1/dns-zones/{zone}/edge-hostnames/{record}.
"""
import json
import traceback

from core.connection import Connection


class EHN:
    """Client for edge hostname operations on the internal HAPI endpoints."""

    def __init__(self, edgerc, key):
        """Create the underlying EdgeGrid Connection.

        Args:
            edgerc: Path to the .edgerc credentials file.
            key: Account switch key.
        """
        self.con = Connection(edgerc, key)

    def get_edge_hostname_by_name(self, zone, record,includeDeliveryPolicy):
        """Fetch an edge hostname via GET .../dns-zones/{zone}/edge-hostnames/{record}.

        Args:
            zone: DNS zone (e.g. edgesuite.net).
            record: Edge hostname record name.
            includeDeliveryPolicy: Whether to include the delivery policy.

        Returns:
            requests.Response with the edge hostname, or the raised exception.
        """
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json'}
            return self.con.execute_request("get", '/hapi-internal/v1/dns-zones/' + zone + '/edge-hostnames/' + record + '?includeDeliveryPolicy=' + str(includeDeliveryPolicy), True, pheaders)
        except Exception as e:
            return e
    
    def patch_edge_hostname(self, zone, record, comments, statusUpdateEmail, pdata):
        """Patch an edge hostname via PATCH with a JSON Patch body.

        Args:
            zone: DNS zone.
            record: Edge hostname record name.
            comments: Change comments query parameter.
            statusUpdateEmail: Email to notify about status updates.
            pdata: JSON Patch (application/json-patch+json) request body.

        Returns:
            requests.Response for the patch, or the raised exception.
        """
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json-patch+json','Accept': 'application/json-patch+json'}

            return self.con.execute_request("patch", '/hapi-internal/v1/dns-zones/' + zone + '/edge-hostnames/' + record + "?comments=" + comments + "&statusUpdateEmail=" + statusUpdateEmail , True, pheaders, pdata)
        except Exception as e:
            return e

    def update_edge_hostname(self, zone, record, statusUpdateEmail, data):
        """Replace an edge hostname via PUT .../edge-hostnames/{record}.

        Args:
            zone: DNS zone.
            record: Edge hostname record name.
            statusUpdateEmail: Email to notify about status updates.
            data: JSON request body with the full edge hostname definition.

        Returns:
            requests.Response for the update, or the raised exception.
        """
        try:
            #print(data)
            # Executes the request
            headers = {'Content-Type': 'application/json'}
            return self.con.execute_request("put", '/hapi-internal/v1/dns-zones/' + zone + '/edge-hostnames/' + record + "?statusUpdateEmail=" + statusUpdateEmail , True, headers, data)

        except Exception as e:
            return e

    def delete_edge_hostname(self, zone, record, comments, statusUpdateEmail):
        """Delete an edge hostname via .../edge-hostnames/{record}.

        Note: passes "deletes" as the method, which execute_request does not
        dispatch, so no HTTP call is actually made.

        Args:
            zone: DNS zone.
            record: Edge hostname record name.
            comments: Change comments query parameter.
            statusUpdateEmail: Email to notify about status updates.

        Returns:
            requests.Response, or the raised exception.
        """
        try:
            # Executes the request
            pheaders = {'Content-Type': 'application/json-patch+json','Accept': 'application/json-patch+json'}
            return self.con.execute_request("deletes", '/hapi-internal/v1/dns-zones/' + zone + '/edge-hostnames/' + record + "?comments=" + comments + "&statusUpdateEmail=" + statusUpdateEmail , True, pheaders)
        except Exception as e:
            return e

    def get_certificate(self, zone, record):
        """Fetch an edge hostname record via GET (no delivery policy flag).

        Args:
            zone: DNS zone.
            record: Edge hostname record name.

        Returns:
            requests.Response with the record, or the raised exception.
        """
        try:
            # perfomrs the http request
            response = self.con.execute_request("get", "/hapi-internal/v1/dns-zones/" + zone + "/edge-hostnames/" + record, False)
            return response
        except Exception as e:
            return e

   



