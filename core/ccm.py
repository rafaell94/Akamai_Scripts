"""Akamai Cloud Certificate Manager (CCM v1) API client wrapper.

Provides CRUD operations for certificates and listing of hostname bindings.
"""
import json
import traceback

from core.connection import Connection


class CCM:
    """Client for the Akamai Cloud Certificate Manager API (/ccm/v1)."""

    def __init__(self, edgerc, key=None, section="default"):
        """Create the underlying EdgeGrid Connection.

        Args:
            edgerc: Path to the .edgerc credentials file.
            key: Account switch key.
            section: Section of the .edgerc file to use.
        """
        self.con = Connection(edgerc, key, section)

    # List all hostname bindings
    def list_hostname_bindings(self, contract_id=None):
        """List hostname bindings via GET /ccm/v1/certificate-bindings.

        Args:
            contract_id: Optional contract id to filter by.

        Returns:
            requests.Response with the bindings, or the raised exception.
        """
        try:
            pheaders = {'Accept': 'application/json'}
            url = '/ccm/v1/certificate-bindings'
            if contract_id:
                url += '?contractId=' + contract_id
                return self.con.execute_request("get", url, True, pheaders)
            return self.con.execute_request("get", url, False, pheaders)
        except Exception as e:
            return e

    # List all certificates
    def list_certificates(self, contract_id=None, certificate_status=None, domain=None):
        """List certificates via GET /ccm/v1/certificates.

        Args:
            contract_id: Optional contract id filter.
            certificate_status: Optional certificate status filter.
            domain: Optional domain filter.

        Returns:
            requests.Response with the certificates, or the raised exception.
        """
        try:
            pheaders = {'Accept': 'application/json'}
            url = '/ccm/v1/certificates'
            params = []
            if contract_id:
                params.append('contractId=' + contract_id)
            if certificate_status:
                params.append('certificateStatus=' + certificate_status)
            if domain:
                params.append('domain=' + domain)
            if params:
                url += '?' + '&'.join(params)
                return self.con.execute_request("get", url, True, pheaders)
            return self.con.execute_request("get", url, False, pheaders)
        except Exception as e:
            return e

    # Get a specific certificate
    def get_certificate(self, certificate_id):
        """Fetch one certificate via GET /ccm/v1/certificates/{id}.

        Args:
            certificate_id: Id of the certificate to fetch.

        Returns:
            requests.Response with the certificate, or the raised exception.
        """
        try:
            pheaders = {'Accept': 'application/json'}
            url = '/ccm/v1/certificates/' + str(certificate_id)
            return self.con.execute_request("get", url, False, pheaders)
        except Exception as e:
            return e

    # Create a certificate
    def create_certificate(self, certificate_data):
        """Create a certificate via POST /ccm/v1/certificates.

        Args:
            certificate_data: Certificate creation payload dict.

        Returns:
            requests.Response for the creation, or the raised exception.
        """
        try:
            pheaders = {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            }
            pdata = json.dumps(certificate_data)
            url = '/ccm/v1/certificates'
            return self.con.execute_request("post", url, False, pheaders, pdata)
        except Exception as e:
            return e

    # Update a certificate (full replacement)
    def update_certificate(self, certificate_id, certificate_data):
        """Replace a certificate via PUT /ccm/v1/certificates/{id}.

        Args:
            certificate_id: Id of the certificate to replace.
            certificate_data: Full replacement payload dict.

        Returns:
            requests.Response for the update, or the raised exception.
        """
        try:
            pheaders = {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            }
            pdata = json.dumps(certificate_data)
            url = '/ccm/v1/certificates/' + str(certificate_id)
            return self.con.execute_request("put", url, False, pheaders, pdata)
        except Exception as e:
            return e

    # Patch a certificate (partial update)
    def patch_certificate(self, certificate_id, patch_data):
        """Partially update a certificate via PATCH /ccm/v1/certificates/{id}.

        Args:
            certificate_id: Id of the certificate to patch.
            patch_data: Partial update payload dict.

        Returns:
            requests.Response for the patch, or the raised exception.
        """
        try:
            pheaders = {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            }
            pdata = json.dumps(patch_data)
            url = '/ccm/v1/certificates/' + str(certificate_id)
            return self.con.execute_request("patch", url, False, pheaders, pdata)
        except Exception as e:
            return e

    # Delete a certificate
    def delete_certificate(self, certificate_id):
        """Delete a certificate via /ccm/v1/certificates/{id}.

        Note: execute_request only implements get/post/put/patch, so the
        "delete" method is not actually dispatched.

        Args:
            certificate_id: Id of the certificate to delete.

        Returns:
            requests.Response, or the raised exception.
        """
        try:
            pheaders = {'Accept': 'application/json'}
            url = '/ccm/v1/certificates/' + str(certificate_id)
            return self.con.execute_request("delete", url, False, pheaders)
        except Exception as e:
            return e

    # List a certificate's hostname bindings
    def list_certificate_bindings(self, certificate_id):
        """List a certificate's bindings via GET .../certificates/{id}/certificate-bindings.

        Args:
            certificate_id: Id of the certificate.

        Returns:
            requests.Response with the bindings, or the raised exception.
        """
        try:
            pheaders = {'Accept': 'application/json'}
            url = '/ccm/v1/certificates/' + str(certificate_id) + '/certificate-bindings'
            return self.con.execute_request("get", url, True, pheaders)
        except Exception as e:
            return e
