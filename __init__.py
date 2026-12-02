"""
Fichero D11 Bluetooth Label Printer Plugin for InvenTree

A production-ready plugin for printing labels directly to Fichero D11s
thermal printers over Bluetooth from InvenTree inventory management system.
"""

from .plugin import FicheroD11Plugin

__version__ = '1.0.0'
__author__ = 'InvenTree Community'

PLUGINS = [FicheroD11Plugin]

__all__ = ['FicheroD11Plugin']
