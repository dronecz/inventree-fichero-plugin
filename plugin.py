"""
Fichero D11 Printer Plugin for InvenTree.

Main plugin class that registers the Fichero driver with InvenTree.
"""

import logging
from typing import TYPE_CHECKING

from plugin.base.integration.integration import IntegrationPluginBase

from .driver import FicheroD11Driver

if TYPE_CHECKING:
    from .driver import FicheroD11Driver

logger = logging.getLogger('inventree_fichero')


class FicheroD11Plugin(IntegrationPluginBase):
    """
    Main plugin class for Fichero D11 Bluetooth label printer integration.
    
    Registers the FicheroD11Driver with InvenTree's machine system,
    allowing users to create printer machines via the Admin UI.
    """

    NAME = 'Fichero D11 Bluetooth Printer'
    SLUG = 'inventree_fichero_d11'
    TITLE = 'Fichero D11 Bluetooth Label Printer'
    DESCRIPTION = 'Print inventory labels directly to Fichero D11s thermal printer over Bluetooth'
    
    VERSION = '1.0.0'
    AUTHOR = 'InvenTree Community'
    
    # Minimum InvenTree version required
    MIN_VERSION = '0.18.0'  # Requires modern UI with machines support
    
    # Icon (optional - base64 or URL)
    ICON = 'mdi:printer'
    
    # Register the driver
    MACHINE_TYPES = [FicheroD11Driver]

    def setup(self):
        """Setup hook - runs when plugin is loaded."""
        logger.info(f"Fichero D11 Plugin v{self.VERSION} loaded")

    def unload(self):
        """Cleanup hook - runs when plugin is unloaded."""
        logger.info("Fichero D11 Plugin unloaded")
