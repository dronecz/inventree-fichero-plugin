"""
Fichero D11 Printer Plugin for InvenTree.

Main plugin class that registers the Fichero driver with InvenTree.
"""

import logging
import re
from typing import TYPE_CHECKING

from plugin import InvenTreePlugin
from plugin.mixins import MachineDriverMixin, UserInterfaceMixin

from .driver import FicheroD11Driver

if TYPE_CHECKING:
    from .driver import FicheroD11Driver

logger = logging.getLogger('inventree_fichero')


class FicheroD11Plugin(MachineDriverMixin, UserInterfaceMixin, InvenTreePlugin):
    """
    Main plugin class for Fichero D11 Bluetooth label printer integration.
    
    Registers the FicheroD11Driver with InvenTree's machine system,
    allowing users to create printer machines via the Admin UI.
    """

    NAME = 'Fichero D11 Bluetooth Printer'
    SLUG = 'inventree_fichero_d11'
    TITLE = 'Fichero D11 Bluetooth Label Printer'
    DESCRIPTION = 'Print inventory labels directly to Fichero D11s thermal printer over Bluetooth'
    
    VERSION = '1.0.5'
    AUTHOR = 'InvenTree Community'
    
    # Minimum InvenTree version required
    MIN_VERSION = '1.7.2'
    
    # Icon (optional - base64 or URL)
    ICON = 'mdi:printer'
    
    # Register the driver
    def get_machine_drivers(self):
        return [FicheroD11Driver]

    def get_ui_primary_actions(self, request, context, **kwargs):
        """Offer browser printing on supported detail pages."""
        model = (context or {}).get('target_model')
        item_id = (context or {}).get('target_id')
        if model not in ('part', 'stockitem') or not re.fullmatch(r'[1-9][0-9]{0,18}', str(item_id)):
            return []
        return [{
            'key': 'fichero-browser-print',
            'title': 'Print with browser',
            'icon': 'mdi:printer',
            'source': (
                '/__fichero__/action.js:openPrinter'
                if request.headers.get('X-Fichero-Companion') == '1'
                else self.plugin_static_file('browser-action.js:openPrinter')
            ),
            'context': {'model': model, 'item_id': int(item_id)},
        }]

    def setup(self):
        """Setup hook - runs when plugin is loaded."""
        logger.info(f"Fichero D11 Plugin v{self.VERSION} loaded")

    def unload(self):
        """Cleanup hook - runs when plugin is unloaded."""
        logger.info("Fichero D11 Plugin unloaded")
