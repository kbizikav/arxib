"""
設定モジュール
"""

import os
from pathlib import Path

# API Keys (環境変数から取得)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# データ保存先
DATA_DIR = Path(os.getenv("PAPERS_DATA_DIR", "data/papers"))

# デフォルト設定
DEFAULT_IMPORTANT_CITATIONS_COUNT = 5
