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

# arXiv API rate limit (3 seconds recommended)
ARXIV_API_DELAY = 3.0

# Markdown validation: minimum text content length
MIN_TEXT_LENGTH = 1000
