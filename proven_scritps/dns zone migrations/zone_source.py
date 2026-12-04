"""
Abstract base class for DNS zone sources.

Provides a consistent interface for different zone sources
(BIND files, MarkMonitor API, Infoblox, etc.)
"""

from abc import ABC, abstractmethod
import logging
from typing import List

from zone_models import DnsZone


class ZoneSource(ABC):
    """
    Abstract base class for DNS zone data sources.
    
    Implementations should handle:
    - Connecting to source (files, API, database, etc.)
    - Parsing/extracting zone data
    - Converting to canonical DnsZone format
    """
    
    def __init__(self, source_name: str):
        self.source_name = source_name
        self.logger = logging.getLogger(self.__class__.__name__)
    
    @abstractmethod
    def read_zones(self) -> List[DnsZone]:
        """
        Read and parse zones from source.
        
        Returns:
            List of DnsZone objects
            
        Raises:
            Exception if zones cannot be read
        """
        pass
    
    def validate_zones(self, zones: List[DnsZone]) -> bool:
        """
        Validate parsed zones.
        
        Override in subclass if additional validation needed.
        
        Args:
            zones: List of zones to validate
            
        Returns:
            True if valid, False otherwise
        """
        if not zones:
            self.logger.error("No zones parsed")
            return False
        
        for zone in zones:
            if not zone.name:
                self.logger.error("Zone has no name")
                return False
            
            if not zone.records:
                self.logger.warning(f"Zone '{zone.name}' has no records")
        
        return True
