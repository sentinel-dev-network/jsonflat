"""jsonflat — flatten JSON to grep-able dot-paths and back.

Round-trip-safe for all JSON-serializable values, including empty
containers. Supports two array notations: 'bracket' (default,
``items[0].name``) and 'dot' (``items.0.name``).
"""
from .core import Config, flatten, unflatten, ParseError

__all__ = ["Config", "flatten", "unflatten", "ParseError"]
__version__ = "0.1.0"
