import json
import traceback

from connection import Connection


class CCM:

    def __init__(self, edgerc, key=None, section="default"):
        self.con = Connection(edgerc, key, section)

    # List all hostname bindings
    def list_hostname_bindings(self, contract_id=None):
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
        try:
            pheaders = {'Accept': 'application/json'}
            url = '/ccm/v1/certificates/' + str(certificate_id)
            return self.con.execute_request("get", url, False, pheaders)
        except Exception as e:
            return e

    # Create a certificate
    def create_certificate(self, certificate_data):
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
        try:
            pheaders = {'Accept': 'application/json'}
            url = '/ccm/v1/certificates/' + str(certificate_id)
            return self.con.execute_request("delete", url, False, pheaders)
        except Exception as e:
            return e

    # List a certificate's hostname bindings
    def list_certificate_bindings(self, certificate_id):
        try:
            pheaders = {'Accept': 'application/json'}
            url = '/ccm/v1/certificates/' + str(certificate_id) + '/certificate-bindings'
            return self.con.execute_request("get", url, True, pheaders)
        except Exception as e:
            return e
