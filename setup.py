#!/usr/bin/env python3
"""Legacy setup.py shim.

All packaging metadata lives in ``pyproject.toml``. This file exists so that
older toolchains (``python setup.py ...``, ``pip wheel .`` on legacy pip) and
environments without PEP 517 frontend support can still build the package.
Keep it a pure passthrough — do not duplicate metadata here.
"""
from setuptools import setup

setup()
