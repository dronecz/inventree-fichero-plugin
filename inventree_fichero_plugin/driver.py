"""
Fichero D11 Label Printer Driver for InvenTree.

Main driver class implementing the LabelPrinterBaseDriver interface.
"""

import asyncio
import logging
import re
from typing import Optional, Union

from django.db import models
from django.db.models import QuerySet
from rest_framework import serializers

from machine.machine_types.label_printer import LabelPrinterBaseDriver
from PIL.Image import Image

from .bluetooth_handler import BluetoothHandler
from .raster_converter import RasterConverter

logger = logging.getLogger('inventree_fichero.driver')


class FicheroD11Driver(LabelPrinterBaseDriver):
    """
    Driver for Fichero D11s Bluetooth thermal label printer.
    
    Supports printing 1-bit raster images to 96px wide labels via Bluetooth.
    
    Features:
    - Density settings (light, medium, dark)
    - Multiple copies
    - Batch printing
    - Device status checking
    - Error handling
    """

    SLUG = 'fichero-d11'
    NAME = 'Fichero D11 Bluetooth Printer'
    DESCRIPTION = 'Print labels to Fichero D11s thermal printer over Bluetooth'

    # Run printing in background worker thread
    USE_BACKGROUND_WORKER = True

    # --- Serializers ---

    class PrintingOptionsSerializer(LabelPrinterBaseDriver.PrintingOptionsSerializer):
        """Define custom printing options UI for Fichero printer."""
        
        copies = serializers.IntegerField(
            default=1,
            min_value=1,
            max_value=100,
            help_text="Number of label copies to print"
        )
        density = serializers.ChoiceField(
            choices=[(0, 'Light'), (1, 'Medium'), (2, 'Dark')],
            default=1,
            help_text="Print density / darkness level"
        )

    # --- Machine Settings ---

    MACHINE_SETTINGS = {
        'BLUETOOTH_ADDRESS': {
            'name': 'Bluetooth Device Address',
            'description': 'MAC address of Fichero printer (format: XX:XX:XX:XX:XX:XX)',
            'required': True,
            'default': '',
        },
        'CONNECTION_TIMEOUT': {
            'name': 'Connection Timeout (seconds)',
            'description': 'Maximum time to wait for Bluetooth connection',
            'required': False,
            'default': 10,
            'validator': int,
        },
    }

    # --- Main Printing Methods ---

    def print_label(
        self,
        machine: 'LabelPrinterMachine',
        label: 'LabelTemplate',
        item: models.Model,
        **kwargs,
    ) -> None:
        """
        Print a single label to the Fichero printer.
        
        Args:
            machine: The LabelPrinterMachine instance
            label: LabelTemplate object
            item: Database item to print (e.g., StockItem, StockLocation)
            **kwargs: Additional options (copies, density, etc.)
        """
        
        try:
            logger.info(f"Print job started: {label.name} for {item}")
            
            # Extract printing options
            printing_options = kwargs.get('printing_options', {})
            copies = int(printing_options.get('copies', 1))
            density = int(printing_options.get('density', 1))
            
            # Validate options
            if copies < 1 or copies > 100:
                raise ValueError("Copies must be between 1 and 100")
            if density not in (0, 1, 2):
                raise ValueError("Density must be 0, 1, or 2")
            
            pil_image = self.render_to_png(label, item, dpi=203, **kwargs)
            
            if pil_image is None:
                raise ValueError("Failed to convert label to image")
            
            # Get Bluetooth connection details
            bt_address = machine.get_setting('BLUETOOTH_ADDRESS', 'D')
            timeout = float(machine.get_setting('CONNECTION_TIMEOUT', 'D'))
            if timeout <= 0:
                raise ValueError("Connection timeout must be positive")
            
            if not bt_address:
                raise ValueError("Bluetooth address not configured for this machine")
            
            # Validate Bluetooth address format
            if not self._validate_bt_address(bt_address):
                raise ValueError(f"Invalid Bluetooth address format: {bt_address}")
            
            # Print the label
            self._print_to_device(
                bt_address=bt_address,
                timeout=timeout,
                image=pil_image,
                density=density,
                copies=copies,
                machine=machine,
            )
            
            logger.info(f"Print job completed: {copies} copies")
            
        except Exception as e:
            logger.error(f"Print job failed: {e}", exc_info=True)
            raise

    def print_labels(
        self,
        machine: 'LabelPrinterMachine',
        label: 'LabelTemplate',
        items: 'Union[QuerySet[models.Model], list[models.Model]]',
        **kwargs,
    ) -> Optional['JsonResponse']:
        """
        Print multiple labels (batch printing).
        
        Default implementation calls print_label for each item.
        Can be overridden for optimized batch handling.
        
        Args:
            machine: The LabelPrinterMachine instance
            label: LabelTemplate object
            items: List or queryset of items to print
            **kwargs: Additional options
        """
        
        item_count = len(items)
        logger.info(f"Batch print job started: {item_count} items")
        
        for idx, item in enumerate(items, 1):
            logger.info(f"Printing item {idx}/{item_count}")
            self.print_label(machine, label, item, **kwargs)
        
        logger.info(f"Batch print job completed")

    # --- Helper Methods ---

    def pdf_to_image(self, pdf_response, width: int = 96) -> Optional[Image]:
        """
        Convert PDF response to PIL Image.
        
        Args:
            pdf_response: HttpResponse with PDF content
            width: Desired output width in pixels
            
        Returns:
            PIL Image or None
        """
        try:
            pdf_data = pdf_response.content if hasattr(pdf_response, 'content') else pdf_response
            
            # Use RasterConverter to handle PDF→Image conversion
            image = RasterConverter.pdf_to_image(pdf_data, width_px=width)
            
            if image:
                logger.info(f"PDF converted to image: {image.size}")
            
            return image
            
        except Exception as e:
            logger.error(f"PDF conversion error: {e}")
            return None

    def _validate_bt_address(self, address: str) -> bool:
        """
        Validate Bluetooth address format.
        
        Args:
            address: Bluetooth address string
            
        Returns:
            True if valid, False otherwise
        """
        return bool(address and re.fullmatch(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", address))

    def _print_to_device(
        self,
        bt_address: str,
        timeout: float,
        image: Image,
        density: int,
        copies: int,
        machine: 'LabelPrinterMachine',
    ) -> None:
        """
        Main printing pipeline: Connect → Configure → Print → Disconnect.
        
        Args:
            bt_address: Bluetooth MAC address
            timeout: Connection timeout
            image: PIL Image to print
            density: Print density (0-2)
            copies: Number of copies
            machine: LabelPrinterMachine instance
        """
        
        # Run async print job
        try:
            asyncio.run(self._async_print(
                bt_address=bt_address,
                timeout=timeout,
                image=image,
                density=density,
                copies=copies,
                machine=machine,
            ))
        except Exception as e:
            logger.error(f"Async print failed: {e}")
            raise

    async def _async_print(
        self,
        bt_address: str,
        timeout: float,
        image: Image,
        density: int,
        copies: int,
        machine: 'LabelPrinterMachine',
    ) -> None:
        """
        Async print job implementation.
        
        Handles all Bluetooth communication and printer control.
        """
        
        # Create handler
        handler = BluetoothHandler(bt_address, timeout=timeout)
        
        try:
            # Connect to device
            if not await handler.connect():
                raise RuntimeError(f"Failed to connect to {bt_address}")
            
            # Get device info
            info = await handler.get_device_info()
            logger.info("Printer status: %s", info['status_readable'])
            
            # Check device status
            status = info.get('status_readable', 'unknown')
            if 'low_battery' in status:
                logger.warning(f"Low battery warning: {status}")
            if any(x in status for x in ['out_of_paper', 'cover_open', 'overheated']):
                raise RuntimeError(f"Printer error: {status}")
            
            if not await handler.set_density(density):
                raise RuntimeError("Failed to set printer density")
            await asyncio.sleep(0.1)
            
            # Convert image to raster
            raster_data = RasterConverter.image_to_raster(image)
            
            # Validate raster data
            if not RasterConverter.validate_raster_data(raster_data):
                raise ValueError("Invalid raster data generated")
            
            # Print requested number of copies
            for copy_num in range(copies):
                logger.info(f"Printing copy {copy_num + 1}/{copies}")
                await handler.set_paper_type()
                if not await handler.wakeup():
                    raise RuntimeError("Failed to wake printer")
                if not await handler.enable_printer():
                    raise RuntimeError("Failed to enable printer")
                
                # Send raster data
                if not await handler.send_raster_data(raster_data):
                    raise RuntimeError("Failed to send raster data")
                await asyncio.sleep(0.5)
                
                # Form feed to next label
                if not await handler.form_feed():
                    raise RuntimeError("Failed to advance label")
                await asyncio.sleep(0.3)
                if not await handler.disable_printer():
                    raise RuntimeError("Printer did not confirm completion")
            
            logger.info("Print job completed successfully")
            
        except Exception as e:
            logger.error(f"Print job error: {e}", exc_info=True)
            raise
        
        finally:
            # Always disconnect
            await handler.disconnect()

    def get_printers(self, label: 'LabelTemplate', items, **kwargs) -> list['LabelPrinterMachine']:
        """Get all printers using this driver."""
        return self.get_machines()

    def get_printing_options_serializer(self, request, *args, **kwargs):
        """Return serializer for printing options."""
        return self.PrintingOptionsSerializer(*args, **kwargs)
