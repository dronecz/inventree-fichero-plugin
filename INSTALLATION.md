"""
Installation and deployment guide for Fichero D11 InvenTree Plugin

**Warning:** This older guide has not been updated for the current plugin. Its
installation commands, settings, and deployment claims may be incorrect. Use
the current README instead.
"""

# ===========================================================================
# REQUIREMENTS
# ===========================================================================

# Core requirements for plugin
-r requirements-core.txt

# Optional PDF support (for PDF→Image conversion)
# Uncomment to enable:
# pdf2image>=1.16.0
# python-poppler>=1.0.0 (for PDF rendering on Linux)

# ===========================================================================
# INSTALLATION METHODS
# ===========================================================================

"""
METHOD 1: PyPI Package (Recommended)
=====================================

1. Update pip:
   pip install --upgrade pip

2. Install plugin:
   pip install inventree-fichero-plugin

3. Restart InvenTree:
   docker-compose restart inventree

4. Enable in Admin Center > Plugins


METHOD 2: From Source
=====================

1. Clone repository:
   git clone https://github.com/inventree/inventree-fichero-plugin.git

2. Enter directory:
   cd inventree-fichero-plugin

3. Install in editable mode:
   pip install -e .

4. Restart InvenTree:
   docker-compose restart inventree

5. Enable in Admin Center > Plugins


METHOD 3: Docker Installation
============================

1. Add to docker-compose.yml:
   
   services:
     inventree:
       environment:
         - INVENTREE_PLUGINS_ENABLED=true
       volumes:
         - ./plugins:/data/plugins

2. Create plugins directory:
   mkdir -p plugins

3. Clone plugin:
   git clone https://github.com/inventree/inventree-fichero-plugin.git \
     plugins/inventree_fichero_plugin

4. Create requirements.txt in plugins dir:
   cat > plugins/requirements.txt << EOF
   bleak>=0.21.0
   Pillow>=9.0.0
   EOF

5. Rebuild and restart:
   docker-compose down
   docker-compose up -d

6. Enable in Admin Center > Plugins


METHOD 4: Manual/Development Setup
==================================

1. Copy plugin to InvenTree plugins directory:
   cp -r inventree_fichero_plugin /path/to/inventree/plugins/

2. Install dependencies:
   pip install bleak>=0.21.0 Pillow>=9.0.0

3. Restart InvenTree and enable plugin


TROUBLESHOOTING INSTALLATION
=============================

Issue: "No module named 'bleak'"
Solution:
  pip install bleak>=0.21.0

Issue: "Plugin not loading"
Check:
  - InvenTree version >= 0.18.0
  - Plugin in correct directory
  - Proper Python path
  - Check InvenTree logs: docker-compose logs inventree

Issue: "ImportError: cannot import name 'IntegrationPluginBase'"
Solution:
  - Ensure InvenTree >= 0.18.0
  - Update InvenTree: pip install --upgrade inventree

"""

# ===========================================================================
# DEPENDENCIES
# ===========================================================================

# requirements-core.txt
bleak>=0.21.0           # Bluetooth Low Energy (async cross-platform)
Pillow>=9.0.0           # Image processing

# Optional
pdf2image>=1.16.0       # PDF to image conversion (optional)
python-poppler>=1.0.0   # PDF rendering (required if using pdf2image on Linux)

# Development dependencies
pytest>=7.0.0           # Testing
pytest-asyncio>=0.21.0  # Async test support
black>=23.0.0           # Code formatting
flake8>=6.0.0           # Linting
isort>=5.12.0           # Import sorting

# ===========================================================================
# SYSTEM DEPENDENCIES
# ===========================================================================

"""
LINUX (Debian/Ubuntu)
======================

1. Bluetooth libraries:
   sudo apt-get install \
     python3-dev \
     libatlas-base-dev \
     libjasper-dev \
     libtiff5 \
     libjasper1 \
     libharfbuzz0b \
     libwebp6 \
     libtiff5 \
     libjasper1 \
     libharfbuzz0b \
     libwebp6

2. Bluetooth support:
   sudo apt-get install \
     bluetooth \
     bluez \
     python3-bluez

3. Add user to bluetooth group:
   sudo usermod -a -G bluetooth $USER
   sudo usermod -a -G dialout $USER
   
   # Then log out and log back in

4. For PDF support:
   sudo apt-get install \
     poppler-utils \
     libpoppler-cpp-dev


WINDOWS
=======

1. Install Visual C++ Build Tools (if needed)
2. Install Bluetooth drivers via Windows Update
3. No additional setup required for bleak


macOS
=====

1. Install Xcode Command Line Tools:
   xcode-select --install

2. No additional setup required - native Bluetooth support


DOCKER
======

Add to Dockerfile:

FROM inventree/inventree:latest

RUN apt-get update && apt-get install -y \
    python3-dev \
    libatlas-base-dev \
    && rm -rf /var/lib/apt/lists/*

RUN pip install inventree-fichero-plugin

"""

# ===========================================================================
# UPGRADE
# ===========================================================================

"""
UPGRADING FROM OLDER VERSIONS
==============================

From PyPI:
  pip install --upgrade inventree-fichero-plugin

From source:
  cd inventree-fichero-plugin
  git pull origin main
  pip install -e .

After upgrade:
  1. Restart InvenTree
  2. No database migrations needed
  3. Existing machine configurations preserved
"""

# ===========================================================================
# UNINSTALL
# ===========================================================================

"""
REMOVING THE PLUGIN
===================

Via PyPI:
  pip uninstall inventree-fichero-plugin

Manual:
  rm -rf /path/to/inventree/plugins/inventree_fichero_plugin
  pip uninstall bleak

Note: Machine configurations are preserved in database
"""

# ===========================================================================
# VERIFICATION
# ===========================================================================

"""
VERIFY INSTALLATION
===================

1. Check plugin loads:
   pip show inventree-fichero-plugin

2. In InvenTree Django shell:
   python manage.py shell
   >>> from inventree_fichero_plugin.plugin import FicheroD11Plugin
   >>> print(FicheroD11Plugin.NAME)
   Fichero D11 Bluetooth Printer

3. Check Admin Center > Plugins:
   - Should list "Fichero D11 Bluetooth Printer"
   - Status should be "Enabled"

4. Create test machine:
   - Admin Center > Machines
   - Add new machine
   - Type: "Label Printer"
   - Driver: "Fichero D11 Bluetooth Printer"
   - Should load without errors
"""

# ===========================================================================
# PERFORMANCE TUNING
# ===========================================================================

"""
OPTIONAL: Django Cache Configuration

Add to settings.py for better performance:

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': 'redis://127.0.0.1:6379/1',
    }
}

This caches machine configurations and device info.
"""

# ===========================================================================
# LOGGING
# ===========================================================================

"""
ENABLE DEBUG LOGGING

Add to Django settings.py:

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'file': {
            'level': 'DEBUG',
            'class': 'logging.FileHandler',
            'filename': '/var/log/inventree/fichero.log',
        },
    },
    'loggers': {
        'inventree_fichero': {
            'handlers': ['file'],
            'level': 'DEBUG',
            'propagate': True,
        },
    },
}

Then monitor:
  tail -f /var/log/inventree/fichero.log | grep -i error
"""

# ===========================================================================
# PRODUCTION DEPLOYMENT
# ===========================================================================

"""
PRODUCTION CHECKLIST
====================

Bluetooth Hardware:
  ☐ Dedicated Bluetooth adapter for reliability
  ☐ USB adapter placement (avoid interference)
  ☐ Printer paired and stable

InvenTree Setup:
  ☐ InvenTree >= 0.18.0
  ☐ Plugin installed via pip
  ☐ Proper permissions (Unix: chmod 755)
  ☐ Logging configured for debugging

Configuration:
  ☐ Bluetooth address verified
  ☐ Connection timeout tested
  ☐ Label templates created
  ☐ Machine configured via Admin UI

Testing:
  ☐ Single label printed successfully
  ☐ Batch printing tested (5+ labels)
  ☐ Error states handled (low battery, paper out)
  ☐ Connection recovery tested

Monitoring:
  ☐ Logging enabled
  ☐ Error alerts configured
  ☐ Performance baseline established
  ☐ Backup printer configured (optional)

Maintenance:
  ☐ Scheduled plugin updates
  ☐ Log rotation configured
  ☐ Backup label templates
  ☐ Device firmware up to date
"""

# ===========================================================================
# QUICK START
# ===========================================================================

"""
QUICK START (5 MINUTES)
======================

1. Install:
   pip install inventree-fichero-plugin

2. Restart InvenTree

3. Enable in Admin > Plugins

4. Create machine:
   - Admin > Machines > +
   - Name: "My Printer"
   - Type: Label Printer
   - Driver: Fichero D11
   - Bluetooth Address: AA:BB:CC:DD:EE:FF

5. Create label template:
   - Admin > Label Templates > +
   - Name: "Stock Label"
   - Content: (copy from examples)

6. Print:
   - Stock > Select items
   - Print Labels
   - Choose template + machine
   - Print!

Done! 🎉
"""
