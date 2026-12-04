"""
EdgeDNS migration client.

Clean wrapper around EDNS for zone migration operations.
Handles zone creation, record changes, and changelist operations.
"""

import logging
import sys
import os
from typing import Dict, List, Any, Optional

# Import parent EDNS module
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from edns import EDNS


class EdgeDNSClient:
    """Client for EdgeDNS migration operations."""
    
    def __init__(self, edgerc: str, section: str = "default"):
        self.edns = EDNS(edgerc, section=section)
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def zone_exists(self, zone: str) -> bool:
        """Check if zone exists."""
        return self.edns.zone_exists(zone)
    
    def is_authoritative(self, zone: str) -> bool:
        """Check if Akamai is authoritative for zone."""
        return self.edns.is_akamai_authoritative(zone)
    
    def get_current_records(self, zone: str) -> List[Dict]:
        """Get current records in zone."""
        return self.edns.get_current_records(zone)
    
    def create_zone(self, zone: str, contract_id: str = "", 
                    group_id: Optional[int] = None) -> bool:
        """Create a new zone."""
        response = self.edns.create_zone(zone, contract_id, group_id)
        
        if not hasattr(response, 'status_code'):
            return False
        
        return response.status_code in (200, 201)
    
    def delete_zone(self, zone: str) -> bool:
        """Delete a zone."""
        response = self.edns.delete_zone(zone)
        
        if not hasattr(response, 'status_code'):
            return False
        
        return response.status_code in (200, 204)
    
    def apply_changes(self, zone: str, changes: Dict, comment: str = "DNS Migration") -> bool:
        """
        Apply all changes to a zone via changelist.

        Args:
            zone: Zone name
            changes: Dict with 'to_add', 'to_update', 'to_delete' lists
            comment: Changelist comment

        Returns:
            True if successful, False otherwise
        """
        try:
            # Create changelist
            self.logger.info(f"Creating changelist for zone '{zone}'...")
            cl_response = self.edns.create_changelist(zone)
            if not self._check_response(cl_response):
                return False

            # Extract changelist ID
            changelist_id = ""
            try:
                data = cl_response.json()
                changelist_id = data.get('id', '')
                if changelist_id:
                    self.logger.debug(f"Changelist ID: {changelist_id}")
            except:
                self.logger.warning("Could not extract changelist ID, will use zone name")

            # Add records
            if changes.get('to_add'):
                add_response = self.edns.add_records_to_changelist(zone, changes['to_add'], changelist_id)
                if not self._check_response(add_response):
                    return False

            # Delete records
            if changes.get('to_delete'):
                del_response = self.edns.delete_records_from_changelist(zone, changes['to_delete'], changelist_id)
                if not self._check_response(del_response):
                    return False

            # Update records (delete old + add new)
            if changes.get('to_update'):
                for change in changes['to_update']:
                    # Delete old
                    del_response = self.edns.delete_records_from_changelist(zone, [change['current']], changelist_id)
                    if not self._check_response(del_response):
                        return False
                    # Add new
                    add_response = self.edns.add_records_to_changelist(zone, [change['new']], changelist_id)
                    if not self._check_response(add_response):
                        return False

            # Submit changelist
            submit_response = self.edns.submit_changelist(zone, changelist_id, comment)
            return self._check_response(submit_response)

        except Exception as e:
            self.logger.error(f"Exception applying changes: {e}")
            return False
    
    @staticmethod
    def _check_response(response: Any) -> bool:
        """Check if response indicates success."""
        if not hasattr(response, 'status_code'):
            return False
        if response.status_code in (200, 201, 204):
            return True
        # 409 noopChangeList means records are already identical — not a failure
        if response.status_code == 409 and "noopChangeList" in getattr(response, 'text', ''):
            return True
        return False
