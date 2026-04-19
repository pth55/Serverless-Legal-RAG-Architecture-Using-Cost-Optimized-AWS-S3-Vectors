"""
app.py — LegalMind AI backend.

Exposes:
  GET  /           → serves index.html
  GET  /health     → health check
  GET  /api/config → frontend config
  POST /api/chat   → query the Bedrock Knowledge Base

Runs on EC2 with an IAM role that has bedrock:RetrieveAndGenerate permission.
boto3 picks up credentials automatically from the instance metadata.
"""

import uuid
import logging

import boto3
from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional

import config

# ─── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ─── App ─────────────────────────────────────────────────────────────────────
app = FastAPI(title=config.APP_NAME, docs_url=None, redoc_url=None)

# boto3 client — uses EC2 instance role automatically (no keys needed)
bedrock = boto3.client("bedrock-agent-runtime", region_name=config.AWS_REGION)


# ─── Schemas ─────────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    query: str
    session_id: Optional[str] = None


# ─── Routes ──────────────────────────────────────────────────────────────────
@app.get("/")
async def root():
    return FileResponse("static/index.html")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "app": config.APP_NAME,
        "region": config.AWS_REGION,
        "kb_id": config.KB_ID,
    }


@app.get("/api/config")
async def get_config():
    """Non-sensitive config for the frontend."""
    return {
        "app_name": config.APP_NAME,
        "kb_id": config.KB_ID,
        "region": config.AWS_REGION,
        "model_display": "Claude Opus 4.5",
    }


@app.post("/api/chat")
async def chat(req: ChatRequest):
    query = req.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    params = {
        "input": {"text": query},
        "retrieveAndGenerateConfiguration": {
            "type": "KNOWLEDGE_BASE",
            "knowledgeBaseConfiguration": {
                "knowledgeBaseId": config.KB_ID,
                "modelArn": config.MODEL_ARN,
                "retrievalConfiguration": {
                    "vectorSearchConfiguration": {
                        "numberOfResults": config.NUM_RESULTS,
                    }
                },
            },
        },
    }

    # Attach session ID for multi-turn conversation continuity
    if req.session_id:
        params["sessionId"] = req.session_id

    logger.info("Query [%s] %.80s...", config.KB_ID, query)

    try:
        resp = bedrock.retrieve_and_generate(**params)

    except ClientError as e:
        code = e.response["Error"]["Code"]
        msg = e.response["Error"]["Message"]
        logger.error("Bedrock ClientError [%s]: %s", code, msg)

        if code == "ValidationException":
            raise HTTPException(400, f"Invalid request — check MODEL_ARN and KB_ID. Detail: {msg}")
        if code in ("AccessDeniedException",):
            raise HTTPException(403, "Access denied. Ensure the EC2 IAM role has bedrock:RetrieveAndGenerate permission.")
        if code in ("ThrottlingException", "ServiceQuotaExceededException"):
            raise HTTPException(429, "Bedrock rate limit reached. Please wait a moment and retry.")
        if code == "ResourceNotFoundException":
            raise HTTPException(404, f"KB or model not found — check KB_ID / MODEL_ARN in config. Detail: {msg}")
        raise HTTPException(500, f"Bedrock error ({code}): {msg}")

    except Exception as e:
        logger.error("Unexpected error: %s", e, exc_info=True)
        raise HTTPException(500, "An unexpected error occurred. Check server logs.")

    # ─── Parse response ───────────────────────────────────────────────────────
    answer = resp.get("output", {}).get("text", "No response generated.")
    session_id = resp.get("sessionId", str(uuid.uuid4()))

    # Collect citations, deduplicated by S3 URI
    citations = []
    seen_uris: set = set()

    for citation in resp.get("citations", []):
        for ref in citation.get("retrievedReferences", []):
            loc = ref.get("location", {})
            s3_uri = ""

            if loc.get("type") == "S3":
                s3_uri = loc.get("s3Location", {}).get("uri", "")

            # Deduplicate by URI so the same document isn't listed twice
            if s3_uri and s3_uri in seen_uris:
                continue
            if s3_uri:
                seen_uris.add(s3_uri)

            # Human-readable source name from S3 path
            raw_filename = s3_uri.split("/")[-1] if s3_uri else ""
            source_name = raw_filename.replace("-", " ").replace("_", " ")
            if "." in source_name:
                source_name = source_name.rsplit(".", 1)[0]
            source_name = source_name.strip() or "Legal Document"

            citations.append({
                "source_name": source_name,
                "source_file": raw_filename,
                "source_uri": s3_uri,
                "excerpt": ref.get("content", {}).get("text", ""),
                "metadata": ref.get("metadata", {}),
            })

    logger.info("Response: %d chars, %d citations", len(answer), len(citations))

    return {
        "answer": answer,
        "citations": citations,
        "session_id": session_id,
        "total_citations": len(citations),
    }
