"""Client wrapper for the Akamai EdgeDNS (config-dns v2) API.

Provides zone, recordset, and changelist operations (create/read/update/delete)
over an authenticated EdgeGrid connection.
"""
import json
import traceback
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Any

from core.connection import Connection


@dataclass(frozen=True)
class Change:
    """A single recordset change to apply: an action plus the target recordset."""
    action: str  # add | replace | delete
    recordset: Dict

    
class EDNS:
    """Thin client for Akamai EdgeDNS zone, recordset, and changelist endpoints.

    All methods return the HTTP response object on success or the caught
    exception on failure, logging errors instead of raising.
    """

    def __init__(self, edgerc, key=None, section="default"):
        """Set up the EdgeGrid connection and logger.

        Args:
            edgerc: Path to the .edgerc credentials file.
            key: Optional account switch key.
            section: .edgerc section name to use.
        """
        self.con = Connection(edgerc, key, section)
        self.logger = logging.getLogger(self.__class__.__name__)

    # ────────────────────────────────────────────────────────────────
    # Zone Operations
    # ────────────────────────────────────────────────────────────────

    def create_zone(self, zone: str, contract_id: str = "", group_id: Optional[int] = None) -> Any:
        """
        Create a new primary DNS zone in EdgeDNS.
        
        Args:
            zone: Zone name (e.g., "example.com")
            contract_id: Optional contract ID
            group_id: Optional group ID
            
        Returns:
            Response object
        """
        try:
            headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
            
            data = {
                'zone': zone,
                'type': 'PRIMARY',
            }

            # Build query string params required by the API
            params = []
            if contract_id:
                params.append(f'contractId={contract_id}')
            if group_id is not None:
                params.append(f'gid={group_id}')
            
            url = '/config-dns/v2/zones'
            if params:
                url += '?' + '&'.join(params)

            pdata = json.dumps(data)
            self.logger.debug(f"create_zone request body: {pdata}")
            response = self.con.execute_request("post", url, bool(params), headers, pdata)
            
            if response.status_code in (200, 201):
                self.logger.info(f"Zone '{zone}' created successfully")
            else:
                self.logger.error(f"Failed to create zone '{zone}': {response.status_code} - {response.text}")
            
            return response
        except Exception as e:
            self.logger.error(f"Exception creating zone '{zone}': {e}", exc_info=True)
            return e

    def get_zone_settings(self, zone: str) -> Any:
        """Get zone metadata/settings (GET /config-dns/v2/zones/{zone}).

        Args:
            zone: Zone name.

        Returns:
            Response object, or the exception on failure.
        """
        try:
            pheaders = {'Accept': 'application/json'}
            return self.con.execute_request("get", f'/config-dns/v2/zones/{zone}', False, pheaders)
        except Exception as e:
            self.logger.error(f"Exception getting zone settings for '{zone}': {e}", exc_info=True)
            return e

    def zone_exists(self, zone: str) -> bool:
        """
        Check if a zone exists in EdgeDNS.
        
        Args:
            zone: Zone name
            
        Returns:
            True if zone exists, False otherwise
        """
        try:
            response = self.get_zone_settings(zone)
            if hasattr(response, 'status_code'):
                self.logger.debug(f"zone_exists '{zone}': HTTP {response.status_code}")
                return response.status_code in (200, 201)
            return False
        except Exception:
            return False

    def is_akamai_authoritative(self, zone: str) -> bool:
        """
        Check if Akamai is the authoritative nameserver for the zone.
        
        Args:
            zone: Zone name
            
        Returns:
            True if Akamai nameservers are set, False otherwise
        """
        try:
            response = self.get_zone_settings(zone)
            if hasattr(response, 'status_code') and response.status_code == 200:
                data = response.json()
                # Check if nameServer field exists and has Akamai nameservers
                ns_data = data.get('nameServer', {})
                return bool(ns_data)
            return False
        except Exception as e:
            self.logger.warning(f"Exception checking if Akamai is authoritative for '{zone}': {e}")
            return False

    def get_current_records(self, zone: str) -> List[Dict]:
        """
        Get all current records for a zone.
        
        Args:
            zone: Zone name
            
        Returns:
            List of recordset dictionaries
        """
        try:
            response = self.get_record_sets(zone)
            if hasattr(response, 'status_code') and response.status_code == 200:
                data = response.json()
                recordsets = data.get('recordsets', [])
                return recordsets
            return []
        except Exception as e:
            self.logger.warning(f"Exception getting current records for '{zone}': {e}")
            return []

    def update_zone_settings(self, zone: str, data: Dict) -> Any:
        """Update zone settings/metadata (PUT /config-dns/v2/zones/{zone}).

        Args:
            zone: Zone name.
            data: Zone settings object to submit (JSON-serialized before sending).

        Returns:
            Response object, or the exception on failure.
        """
        try:
            headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
            pdata = json.dumps(data)
            return self.con.execute_request("put", f'/config-dns/v2/zones/{zone}', False, headers, pdata)
        except Exception as e:
            self.logger.error(f"Exception updating zone settings for '{zone}': {e}", exc_info=True)
            return e

    # ────────────────────────────────────────────────────────────────
    # Record Operations
    # ────────────────────────────────────────────────────────────────

    def get_record_sets(self, zone: str) -> Any:
        """Get all recordsets for a zone (up to pageSize=5000).

        Args:
            zone: Zone name.

        Returns:
            Response object, or the exception on failure.
        """
        try:
            pheaders = {'Content-Type': 'application/json'}
            return self.con.execute_request("get", f'/config-dns/v2/zones/{zone}/recordsets?pageSize=5000', True, pheaders)
        except Exception as e:
            self.logger.error(f"Exception getting recordsets for '{zone}': {e}", exc_info=True)
            return e

    def update_record_sets(self, zone: str, data: Dict) -> Any:
        """
        Update recordsets for a zone.
        
        Args:
            zone: Zone name
            data: Recordsets data (list of record objects)
            
        Returns:
            Response object
        """
        try:
            headers = {'Content-Type': 'application/json'}
            pdata = json.dumps(data)
            response = self.con.execute_request("put", f'/config-dns/v2/zones/{zone}/recordsets', False, headers, pdata)
            
            if response.status_code in (200, 201, 204):
                self.logger.info(f"Recordsets for '{zone}' updated successfully")
            else:
                self.logger.error(f"Failed to update recordsets for '{zone}': {response.status_code} - {response.text}")
            
            return response
        except Exception as e:
            self.logger.error(f"Exception updating recordsets for '{zone}': {e}", exc_info=True)
            return e

    def create_records(self, zone: str, records: List[Dict]) -> Any:
        """
        Create multiple DNS records in a zone.
        
        Args:
            zone: Zone name
            records: List of record dictionaries with structure:
                {
                    'name': 'example.com',
                    'type': 'A',
                    'ttl': 3600,
                    'rdata': ['192.0.2.1', '192.0.2.2']  # List of rdata values
                }
        
        Returns:
            Response object
        """
        try:
            headers = {'Content-Type': 'application/json'}
            pdata = json.dumps(records)
            response = self.con.execute_request("post", f'/config-dns/v2/zones/{zone}/recordsets', False, headers, pdata)
            
            if response.status_code in (200, 201, 204):
                self.logger.info(f"Created {len(records)} record(s) in zone '{zone}'")
            else:
                self.logger.error(f"Failed to create records in '{zone}': {response.status_code} - {response.text}")
            
            return response
        except Exception as e:
            self.logger.error(f"Exception creating records in zone '{zone}': {e}", exc_info=True)
            return e

    def delete_zone(self, zone: str) -> Any:
        """Delete a zone from EdgeDNS (DELETE /config-dns/v2/zones/{zone}).

        Args:
            zone: Zone name.

        Returns:
            Response object, or the exception on failure.
        """
        try:
            headers = {'Accept': 'application/json'}
            response = self.con.execute_request("delete", f'/config-dns/v2/zones/{zone}', False, headers)
            
            if response.status_code in (200, 204):
                self.logger.info(f"Zone '{zone}' deleted successfully")
            else:
                self.logger.error(f"Failed to delete zone '{zone}': {response.status_code}")
            
            return response
        except Exception as e:
            self.logger.error(f"Exception deleting zone '{zone}': {e}", exc_info=True)
            return e

    # ────────────────────────────────────────────────────────────────
    # Changelist Operations (Batch Record Changes)
    # ────────────────────────────────────────────────────────────────

    def create_changelist(self, zone: str) -> Any:
        """
        Create a new changelist for a zone.

        A changelist is used to batch multiple record changes (add/update/delete)
        and submit them atomically.

        Args:
            zone: Zone name

        Returns:
            Response object with changelist ID in response.json()['id']
        """
        try:
            headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
            url = f'/config-dns/v2/changelists?zone={zone}&overwrite=any'
            response = self.con.execute_request("post", url, True, headers, json.dumps({}))

            if response.status_code in (200, 201):
                try:
                    data = response.json()
                    changelist_id = data.get('id')
                    self.logger.info(f"Changelist created for zone '{zone}', ID: {changelist_id}")
                except:
                    self.logger.warning(f"Could not extract changelist ID from response")
            else:
                self.logger.error(f"Failed to create changelist for '{zone}': {response.status_code} - {response.text}")

            return response
        except Exception as e:
            self.logger.error(f"Exception creating changelist for zone '{zone}': {e}", exc_info=True)
            return e

    def add_records_to_changelist(self, zone: str, records: List[Dict], changelist_id: str = "") -> Any:
        """
        Add records to a changelist for a zone.

        Args:
            zone: Zone name
            records: List of record dictionaries
            changelist_id: Changelist ID from create_changelist response

        Returns:
            Response object
        """
        try:
            headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
            url = f'/config-dns/v2/changelists/{changelist_id or zone}/recordsets/add-change'

            for record in records:
                body = {
                    'op': 'ADD',
                    'name': record['name'],
                    'type': record['type'],
                    'ttl': record['ttl'],
                    'rdata': record['rdata']
                }
                self.logger.debug(f"ADD changelist record: {body}")
                response = self.con.execute_request("post", url, False, headers, json.dumps(body))
                # Fall back to EDIT if record already exists
                if response.status_code == 422:
                    body['op'] = 'EDIT'
                    self.logger.debug(f"Record exists, retrying with EDIT: {record['name']} {record['type']}")
                    response = self.con.execute_request("post", url, False, headers, json.dumps(body))
                if response.status_code not in (200, 201, 204):
                    self.logger.error(f"Failed to add {record['type']} '{record['name']}' to changelist: {response.status_code} - {response.text}")
                    return response

            self.logger.info(f"Added {len(records)} record(s) to changelist for '{zone}'")
            return response
        except Exception as e:
            self.logger.error(f"Exception adding records to changelist for zone '{zone}': {e}", exc_info=True)
            return e

    def delete_records_from_changelist(self, zone: str, records: List[Dict], changelist_id: str = "") -> Any:
        """
        Delete records from a changelist for a zone.

        Args:
            zone: Zone name
            records: List of record dictionaries to delete
            changelist_id: Changelist ID from create_changelist response

        Returns:
            Response object
        """
        try:
            headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
            url = f'/config-dns/v2/changelists/{changelist_id or zone}/recordsets/add-change'

            for record in records:
                body = {'op': 'DELETE', 'name': record['name'], 'type': record['type']}
                response = self.con.execute_request("post", url, False, headers, json.dumps(body))
                if response.status_code != 204:
                    self.logger.error(f"Failed to delete {record['type']} '{record['name']}' from changelist: {response.status_code} - {response.text}")
                    return response

            self.logger.info(f"Deleted {len(records)} record(s) from changelist for '{zone}'")
            return response
        except Exception as e:
            self.logger.error(f"Exception deleting records from changelist for zone '{zone}': {e}", exc_info=True)
            return e

    def submit_changelist(self, zone: str, changelist_id: str = "", comment: str = "Migrated from GoDaddy") -> Any:
        """
        Submit (apply) a changelist for a zone.

        This applies all the changes (add/update/delete operations) in the changelist
        atomically. A 409 "noopChangeList" response (no net change) is treated as
        success.

        Args:
            zone: Zone name
            changelist_id: Changelist ID from create_changelist response (unused;
                the submit URL is keyed by zone name)
            comment: Optional comment describing the changelist (currently not
                sent in the request body)

        Returns:
            Response object
        """
        try:
            headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
            body = {'comment': comment}
            pdata = json.dumps(body)

            url = f'/config-dns/v2/changelists/{zone}/submit'
            response = self.con.execute_request("post", url, False, headers, None)
            if response.status_code in (200, 201, 204):
                self.logger.info(f"Changelist submitted for zone '{zone}'")
            elif response.status_code == 409 and "noopChangeList" in response.text:
                # No net change — records already match; treat as success
                self.logger.info(f"Changelist for '{zone}' is a no-op (records already up to date)")
            else:
                self.logger.error(f"Failed to submit changelist for '{zone}': {response.status_code} - {response.text}")

            return response
        except Exception as e:
            self.logger.error(f"Exception submitting changelist for zone '{zone}': {e}", exc_info=True)
            return e