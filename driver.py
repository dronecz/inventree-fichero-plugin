"""
Fichero D11 Label Printer Driver for InvenTree.

Main driver class implementing the LabelPrinterBaseDriver interface.
"""

import asyncio
import logging
from typing import Optional

from django.db import models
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

    class PrintingOptionsSerializer(serializers.Serializer):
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
            'default': '10',
        },
        'LABEL_WIDTH_MM': {
            'name': 'Label Width (mm)',
            'description': 'Physical label width (usually 12mm)',
            'required': False,
            'default': '12',
        },
        'LABEL_HEIGHT_MM': {
            'name': 'Label Height (mm)',
            'description': 'Physical label height (usually 30mm)',
            'required': False,
            'default': '30',
        },
        'AUTO_DISCONNECT': {
            'name': 'Auto-disconnect after printing',
            'description': 'Disconnect from printer after each print job',
            'required': False,
            'default': 'true',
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
                copies = 1
            if density not in (0, 1, 2):
                density = 1
            
            # Render label to PDF
            pdf_response = self.render_to_pdf(label, item, **kwargs)
            
            # Convert PDF to PIL Image
            pil_image = self.pdf_to_image(pdf_response, width=96)
            
            if pil_image is None:
                raise ValueError("Failed to convert label to image")
            
            # Get Bluetooth connection details
            bt_address = machine.get_setting('BLUETOOTH_ADDRESS')
            timeout = float(machine.get_setting('CONNECTION_TIMEOUT', 10))
            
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
        items: 'QuerySet[models.Model]',
        **kwargs,
    ) -> Optional['JsonResponse']:
        """
        Print multiple labels (batch printing).
        
        Default implementation calls print_label for each item.
        Can be overridden for optimized batch handling.
        
        Args:
            machine: The LabelPrinterMachine instance
            label: LabelTemplate object
            items: QuerySet of items to print
            **kwargs: Additional options
        """
        
        item_count = items.count()
        logger.info(f"Batch print job started: {item_count} items")
        
        for idx, item in enumerate(items, 1):
            try:
                logger.info(f"Printing item {idx}/{item_count}")
                self.print_label(machine, label, item, **kwargs)
            except Exception as e:
                logger.error(f"Failed to print item {idx}: {e}")
                # Continue with next item instead of stopping
        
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
        # Check format: XX:XX:XX:XX:XX:XX
        if not address:
            return False
        
        parts = address.split(':')
        if len(parts) != 6:
            return False
        
        for part in parts:
            if len(part) != 2:
                return False
            try:
                int(part, 16)
            except ValueError:
                return False
        
        return True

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
            logger.info(f"Device: {info.get('model')} (FW: {info.get('firmware')})")
            logger.info(f"Battery: {info.get('battery_percent')}%")
            
            # Check device status
            status = info.get('status_readable', 'unknown')
            if 'low_battery' in status:
                logger.warning(f"Low battery warning: {status}")
            if any(x in status for x in ['out_of_paper', 'cover_open', 'overheated']):
                raise RuntimeError(f"Printer error: {status}")
            
            # Wakeup printer
            await handler.wakeup()
            
            # Set density
            await handler.set_density(density)
            
            # Enable printer
            if not await handler.enable_printer():
                raise RuntimeError("Failed to enable printer")
            
            # Convert image to raster
            raster_data = RasterConverter.image_to_raster(image)
            
            # Validate raster data
            if not RasterConverter.validate_raster_data(raster_data):
                raise ValueError("Invalid raster data generated")
            
            # Print requested number of copies
            for copy_num in range(copies):
                logger.info(f"Printing copy {copy_num + 1}/{copies}")
                
                # Send raster data
                if not await handler.send_raster_data(raster_data):
                    raise RuntimeError("Failed to send raster data")
                
                # Form feed to next label
                await handler.form_feed()
                
                # Wait for print to complete
                await asyncio.sleep(1.5)
            
            # Disable printer
            if not await handler.disable_printer():
                logger.warning("Failed to disable printer gracefully")
            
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
