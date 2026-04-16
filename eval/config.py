"""
Configuration for the RTK vs Caveman evaluation harness.
Uses Google Vertex AI to access Claude models.
"""

import os
from pathlib import Path

# Paths
PROJECT_ROOT = Path(__file__).parent.parent
PROMPTS_DIR = PROJECT_ROOT / "prompts"
FIXTURES_DIR = PROMPTS_DIR / "fixtures"
PROMPTS_FILE = PROMPTS_DIR / "prompts.json"
RESULTS_DIR = PROJECT_ROOT / "results"
RAW_DIR = RESULTS_DIR / "raw"
PROCESSED_DIR = RESULTS_DIR / "processed"
CAVEMAN_SKILL = PROJECT_ROOT / "caveman" / "skills" / "caveman" / "SKILL.md"

# Vertex AI
VERTEX_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "cmp-opal-dev-tbon")
VERTEX_REGION = os.environ.get("GOOGLE_CLOUD_REGION", "us-east5")

# Model — Vertex AI uses the same model IDs
MODEL = os.environ.get("EVAL_MODEL", "claude-sonnet-4-6")
TEMPERATURE = 0
MAX_TOKENS = 4096

# Experiment
REPETITIONS = int(os.environ.get("EVAL_REPS", "3"))
SEED = 42

# Pricing (USD per million tokens, as of April 2026)
PRICING = {
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-haiku-4-5": {"input": 0.80, "output": 4.00},
    "claude-opus-4-6": {"input": 15.00, "output": 75.00},
}

# Rate limiting
RATE_LIMIT_DELAY = 1.0  # seconds between API calls
