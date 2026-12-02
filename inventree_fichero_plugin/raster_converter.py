"""
Image to raster conversion for Fichero D11s printer.

Converts PIL images to Fichero-compatible 1-bit raster format.
"""

import logging
from io import BytesIO
from typing import Optional

from PIL import Image

logger = logging.getLogger('inventree_fichero.raster')


class RasterConverter:
    """Convert PIL images to Fichero D11s raster format."""
    
    # Fichero D11s specifications
    PRINTER_WIDTH_PX = 96      # 96 pixels wide
    PRINTER_WIDTH_BYTES = 12   # 12 bytes per row (96 / 8)
    DPI = 203
    
    @staticmethod
    def pdf_to_image(pdf_data: bytes, width_px: int = 96, dpi: int = 203) -> Optional[Image.Image]:
        """
        Convert PDF bytes to PIL Image.
        
        Note: This is a simplified version. In production, use pdf2image or
        WeasyPrint's built-in image rendering.
        
        Args:
            pdf_data: PDF file contents as bytes
            width_px: Desired output width in pixels
            dpi: DPI setting
            
        Returns:
            PIL Image or None if conversion fails
        """
        try:
            # Try using pdf2image if available
            try:
                from pdf2image import convert_from_bytes
                images = convert_from_bytes(pdf_data, dpi=dpi)
                if images:
                    img = images[0]
                    # Resize to desired width
                    aspect = img.height / img.width
                    new_height = int(width_px * aspect)
                    return img.resize((width_px, new_height), Image.Resampling.LANCZOS)
            except ImportError:
                logger.error("PDF conversion requires pdf2image")
                return None

            logger.error("PDF conversion produced no pages")
            return None
            
        except Exception as e:
            logger.error(f"PDF conversion error: {e}")
            return None
    
    @staticmethod
    def image_to_raster(pil_image: Image.Image) -> bytes:
        """
        Convert PIL Image to Fichero D11s raster format.
        
        Process:
        1. Ensure width is 96 pixels
        2. Convert to 1-bit (black and white)
        3. Encode as 1-bit raster (MSB first)
        4. Create GS v 0 header
        
        Args:
            pil_image: PIL Image (any mode)
            
        Returns:
            Raster data with GS v 0 header
        """
        try:
            # Convert to grayscale
            if pil_image.mode != 'L':
                pil_image = pil_image.convert('L')
            
            # Resize to 96px width (maintaining aspect ratio)
            aspect_ratio = pil_image.height / pil_image.width
            new_height = max(1, int(96 * aspect_ratio))
            if new_height > 0xffff:
                raise ValueError("Raster image exceeds the protocol height limit")
            pil_image = pil_image.resize(
                (96, new_height),
                Image.Resampling.LANCZOS
            )
            
            # Threshold to 1-bit (black and white)
            pil_image = pil_image.convert('1', dither=Image.Dither.FLOYDSTEINBERG)
            
            # Get image dimensions
            width_px = pil_image.width
            height_px = pil_image.height
            
            if width_px != 96:
                logger.warning(f"Width mismatch: expected 96, got {width_px}")
                width_px = 96
            
            # Get pixel data as bytes
            pixels = bytes(value ^ 0xff for value in pil_image.tobytes())
            
            # Create GS v 0 raster header
            # Format: 1D 76 30 mm xL xH yL yH [data]
            # mm = 0 (normal mode)
            # xL xH = width in bytes (little-endian), 12 for D11s
            # yL yH = height in rows (little-endian)
            
            header = bytes([
                0x1D, 0x76, 0x30,              # GS v 0
                0x00,                           # Mode: normal (0x00)
                RasterConverter.PRINTER_WIDTH_BYTES, 0x00,  # Width: 12 bytes (96px) - little-endian
                height_px & 0xFF,               # Height low byte
                (height_px >> 8) & 0xFF,        # Height high byte
            ])
            
            logger.debug(f"Generated raster: {width_px}×{height_px}px, header={header.hex()}")
            
            return header + pixels
            
        except Exception as e:
            logger.error(f"Raster conversion error: {e}")
            raise
    
    @staticmethod
    def stream_to_image(stream_data: bytes) -> Optional[Image.Image]:
        """
        Convert image stream (PNG, JPEG, etc.) to PIL Image.
        
        Args:
            stream_data: Image file contents as bytes
            
        Returns:
            PIL Image or None if conversion fails
        """
        try:
            stream = BytesIO(stream_data)
            return Image.open(stream)
        except Exception as e:
            logger.error(f"Stream conversion error: {e}")
            return None
    
    @staticmethod
    def adjust_contrast(pil_image: Image.Image, factor: float = 1.5) -> Image.Image:
        """
        Adjust image contrast for better thermal printing.
        
        Args:
            pil_image: Input image
            factor: Contrast factor (> 1.0 = increase contrast)
            
        Returns:
            Adjusted image
        """
        try:
            from PIL import ImageEnhance
            enhancer = ImageEnhance.Contrast(pil_image)
            return enhancer.enhance(factor)
        except Exception as e:
            logger.warning(f"Contrast adjustment failed: {e}")
            return pil_image
    
    @staticmethod
    def merge_multiple_images(images: list[Image.Image], spacing: int = 10) -> Image.Image:
        """
        Merge multiple images for batch printing.
        
        Args:
            images: List of PIL Images to merge
            spacing: Pixels between images
            
        Returns:
            Single merged image
        """
        if not images:
            raise ValueError("No images to merge")
        
        if len(images) == 1:
            return images[0]
        
        try:
            # Calculate total height
            total_height = sum(img.height for img in images) + spacing * (len(images) - 1)
            width = max(img.width for img in images)
            
            # Create merged image
            merged = Image.new('L', (width, total_height), color=255)
            
            y_offset = 0
            for img in images:
                merged.paste(img, (0, y_offset))
                y_offset += img.height + spacing
            
            logger.info(f"Merged {len(images)} images: {width}×{total_height}px")
            return merged
            
        except Exception as e:
            logger.error(f"Merge error: {e}")
            raise
    
    @staticmethod
    def validate_raster_data(raster_data: bytes) -> bool:
        """
        Validate raster data format.
        
        Args:
            raster_data: Raster data bytes
            
        Returns:
            True if valid, False otherwise
        """
        if len(raster_data) < 8:
            logger.error("Raster data too short")
            return False
        
        # Check header
        if raster_data[0:3] != bytes([0x1D, 0x76, 0x30]):
            logger.error("Invalid raster header (should start with 1D 76 30)")
            return False
        
        # Check mode
        mode = raster_data[3]
        if mode not in (0x00, 0x01, 0x02, 0x03):
            logger.error(f"Invalid raster mode: 0x{mode:02x}")
            return False
        
        # Check width
        width_bytes = raster_data[4] | (raster_data[5] << 8)
        if width_bytes != RasterConverter.PRINTER_WIDTH_BYTES:
            logger.warning(f"Width mismatch: expected {RasterConverter.PRINTER_WIDTH_BYTES}, got {width_bytes}")
        
        # Check height
        height = raster_data[6] | (raster_data[7] << 8)
        expected_data_size = width_bytes * height
        actual_data_size = len(raster_data) - 8  # Minus header
        
        if actual_data_size != expected_data_size:
            logger.error(f"Data size mismatch: expected {expected_data_size}, got {actual_data_size}")
            return False
        
        logger.info(f"Raster data valid: {width_bytes*8}×{height}px")
        return True
