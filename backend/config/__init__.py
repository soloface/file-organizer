"""Bundled rule configuration for file-organizer.

This package exists so the default rule file (``default.yaml``) ships as a
sibling of :mod:`core` when the project is installed from a wheel — that keeps
``core.default_config_path()`` (which resolves ``config/default.yaml`` relative
to the ``core`` package) working in both source and installed layouts.

It is intentionally not imported at runtime; ``load_config`` reads the YAML by
path. See ``pyproject.toml`` ([tool.setuptools.package-data] config = ["*.yaml"]).
"""
