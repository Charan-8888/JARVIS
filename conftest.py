"""
conftest.py – Pytest shared fixtures and path setup.
Ensures the project root is on sys.path for all tests.
"""

import sys
import os

# Add project root to path so imports work without install
sys.path.insert(0, os.path.dirname(__file__))
