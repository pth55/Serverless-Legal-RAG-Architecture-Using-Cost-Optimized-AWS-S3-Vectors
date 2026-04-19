"""
config.py — All configurable settings for LegalMind AI.

To add a new RAG model for a new project:
  1. Copy .env.example to .env
  2. Update KB_ID, KB_DATA_SOURCE_ID, and MODEL_ARN
  3. Restart the server
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ─── AWS ─────────────────────────────────────────────────────────────────────
AWS_REGION: str = os.getenv("AWS_REGION", "us-east-1")

# ─── Knowledge Base ───────────────────────────────────────────────────────────
KB_ID: str = os.getenv("KB_ID", "GAZQASBIDP")
KB_DATA_SOURCE_ID: str = os.getenv("KB_DATA_SOURCE_ID", "R3EFMN1I2M")

# ─── Model ───────────────────────────────────────────────────────────────────
# Full ARN for the foundation model used in retrieve-and-generate.
# Claude Opus 4.5: anthropic.claude-opus-4-5-20251101-v1:0
MODEL_ARN: str = os.getenv(
    "MODEL_ARN",
    f"arn:aws:bedrock:{os.getenv('AWS_REGION', 'us-east-1')}::foundation-model/anthropic.claude-opus-4-5-20251101-v1:0",
)

# Number of source documents to retrieve (higher = more context, slower)
NUM_RESULTS: int = int(os.getenv("NUM_RESULTS", "5"))

# ─── Server ──────────────────────────────────────────────────────────────────
HOST: str = os.getenv("HOST", "0.0.0.0")
PORT: int = int(os.getenv("PORT", "8000"))

# ─── App ─────────────────────────────────────────────────────────────────────
APP_NAME: str = os.getenv("APP_NAME", "LegalMind AI")
