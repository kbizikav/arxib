"""
Configuration module
"""

import os
from pathlib import Path

# API Keys (from environment variables)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Data storage directory
DATA_DIR = Path(os.getenv("PAPERS_DATA_DIR", "data/papers"))

# Default settings
DEFAULT_IMPORTANT_CITATIONS_COUNT = 5
