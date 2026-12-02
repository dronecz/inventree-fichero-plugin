"""
Setup configuration for Fichero D11 InvenTree Plugin.

Install via: pip install -e .
Or: pip install inventree-fichero-plugin
"""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="inventree-fichero-plugin",
    version="1.0.0",
    author="Miroslav Zuzelka",
    author_email='info@czechmaker.com',
    description="Fichero D11 Bluetooth label printer plugin for InvenTree",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/inventree/inventree-fichero-plugin",
    project_urls={
        "Bug Tracker": "https://github.com/inventree/inventree-fichero-plugin/issues",
        "Source Code": "https://github.com/inventree/inventree-fichero-plugin",
        "Documentation": "https://github.com/inventree/inventree-fichero-plugin#readme",
    },
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[
        "bleak>=0.21.0",  # Bluetooth communication
        "Pillow>=9.0.0",  # Image processing
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-asyncio>=0.21.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "isort>=5.12.0",
        ],
        "pdf": [
            "pdf2image>=1.16.0",  # Optional: for PDF→Image conversion
        ],
    },
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "Intended Audience :: Manufacturing",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: OS Independent",
        "Topic :: Office/Business",
        "Topic :: System :: Hardware :: Printers",
    ],
    keywords="inventree label printer thermal bluetooth fichero d11",
    license="MIT",
    zip_safe=False,
)
