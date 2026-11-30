from fastapi import FastAPI, Request
from pydantic import BaseModel, Field
from pathlib import Path
import sys
import json
import pandas as pd
from typing import Literal

from fastapi.responses import JSONResponse

import logging
import time
from collections import defaultdict, deque

# --------------------------------------------------
# 1. Set up project paths
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

# Allows Python to import modules from the scripts folder
sys.path.insert(0, str(SCRIPTS_DIR))

# --------------------------------------------------
# 2. Import existing NLP components
# --------------------------------------------------

from query_understanding import QueryUnderstanding
from entity_extractor import EntityExtractor
from listing_summarizer import ListingSummarizer
from compliance_checker import ComplianceChecker
from semantic_search import BM25Searcher, SemanticSearcher
from signal_extraction import SignalExtractor

# --------------------------------------------------
# 3. Initialize FastAPI
# --------------------------------------------------

app = FastAPI(
    title="IDX Exchange NLP API",
    description="REST API for real estate search, query understanding, entity extraction, listing summarization, and compliance checking.",
    version="1.0.0"
)

# --------------------------------------------------
# Logging and rate limiting
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger("idx_api")

request_history = defaultdict(deque)

MAX_REQUESTS = 10
RATE_LIMIT_WINDOW = 1


@app.middleware("http")
async def api_middleware(request: Request, call_next):

    start_time = time.perf_counter()

    client_ip = (
        request.client.host
        if request.client
        else "unknown"
    )

    current_time = time.monotonic()

    timestamps = request_history[client_ip]

    # Remove requests older than one second
    while timestamps and current_time - timestamps[0] >= RATE_LIMIT_WINDOW:
        timestamps.popleft()

    # Reject requests exceeding the limit
    if len(timestamps) >= MAX_REQUESTS:

        logger.warning(
            "Rate limit exceeded for IP %s",
            client_ip
        )

        return JSONResponse(
            status_code=429,
            content={
                "detail": "Rate limit exceeded. Maximum 10 requests per second."
            }
        )

    timestamps.append(current_time)

    try:
        response = await call_next(request)

        elapsed = time.perf_counter() - start_time

        logger.info(
            "%s %s - Status: %s - IP: %s - Time: %.4fs",
            request.method,
            request.url.path,
            response.status_code,
            client_ip,
            elapsed
        )

        return response

    except Exception:
        logger.exception("API request failed")
        raise

# --------------------------------------------------
# 4. Initialize NLP components
# --------------------------------------------------

query_understanding = QueryUnderstanding()
entity_extractor = EntityExtractor()

# Load signal taxonomy
TAXONOMY_PATH = PROJECT_ROOT / "data" / "processed" / "signal_taxonomy.json"

with open(TAXONOMY_PATH, "r", encoding="utf-8") as file:
    taxonomy = json.load(file)

# Initialize listing summarizer
listing_summarizer = ListingSummarizer(taxonomy)

# Initialize compliance checker

compliance_checker = ComplianceChecker()

# Initialize listing search

LISTINGS_PATH = PROJECT_ROOT / "data" / "processed" / "listing_sample.csv"

listings_df = pd.read_csv(LISTINGS_PATH)

# Keep only listings with available remarks
listings_df = listings_df.dropna(subset=["remarks"]).copy()
listings_df["remarks"] = listings_df["remarks"].astype(str)

# Build BM25 search index
bm25_searcher = BM25Searcher()

remarks = listings_df["remarks"].tolist()
bm25_searcher.build_index(remarks)

# Semantic search is loaded only when first requested
semantic_searcher = None


def get_semantic_searcher():
    global semantic_searcher

    if semantic_searcher is None:
        print("Loading semantic search model...")
        semantic_searcher = SemanticSearcher()
        semantic_searcher.build_index(remarks)
        print("Semantic search model ready.")

    return semantic_searcher

print(f"BM25 search index ready: {len(remarks)} listings")

# Initialize signal extractor
signal_extractor = SignalExtractor(taxonomy, entity_extractor)

# --------------------------------------------------
# In-memory response cache
# --------------------------------------------------

RESPONSE_CACHE = {}
CACHE_TTL = 60


def get_cached_response(endpoint, payload):

    cache_key = json.dumps(
        {
            "endpoint": endpoint,
            "payload": payload
        },
        sort_keys=True,
        default=str
    )

    cached = RESPONSE_CACHE.get(cache_key)

    if cached is not None:
        expiration, result = cached

        if time.monotonic() < expiration:
            return True, result

        del RESPONSE_CACHE[cache_key]

    return False, None


def save_cached_response(endpoint, payload, result):

    cache_key = json.dumps(
        {
            "endpoint": endpoint,
            "payload": payload
        },
        sort_keys=True,
        default=str
    )

    RESPONSE_CACHE[cache_key] = (
        time.monotonic() + CACHE_TTL,
        result
    )

# --------------------------------------------------
# 5. Define request models
# --------------------------------------------------

class QueryRequest(BaseModel):
    query: str = Field(
        min_length=1,
        description="A real estate search query"
    )


class EntityRequest(BaseModel):
    text: str = Field(
        min_length=1,
        description="Real estate listing text"
    )

class SummaryRequest(BaseModel):
    beds: float | None = None
    baths: float | None = None
    price: float | None = None
    L_Address: str | None = None
    L_City: str | None = None
    remarks: str = Field(
        default="",
        description="Property listing remarks"
    )

class ComplianceRequest(BaseModel):
    text: str = Field(
        min_length=1,
        description="Real estate listing description to check"
    )

class SearchRequest(BaseModel):
    query: str = Field(
        min_length=1,
        description="Natural language real estate search query"
    )

    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of search results to return"
    )

    method: Literal["bm25", "semantic"] = Field(
        default="bm25",
        description="Search method"
    )

class SignalRequest(BaseModel):
    listing_id: int | str | None = None

    text: str = Field(
        min_length=1,
        description="Real estate listing remarks to extract signals from"
    )

# --------------------------------------------------
# 6. Basic endpoints
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to the IDX Exchange NLP API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }

# --------------------------------------------------
# 7. Query understanding endpoint
# --------------------------------------------------

@app.post("/parse-query")
def parse_query(request: QueryRequest):

    payload = request.model_dump()

    cached, result = get_cached_response(
        "parse-query", payload
    )

    if cached:
        return result

    result = query_understanding.understand(request.query)

    save_cached_response("parse-query", payload, result)

    return result

# --------------------------------------------------
# 8. Entity extraction endpoint
# --------------------------------------------------

@app.post("/extract-entities")
def extract_entities(request: EntityRequest):

    payload = request.model_dump()

    cached, result = get_cached_response(
        "extract-entities", payload
    )

    if cached:
        return result

    result = entity_extractor.extract_all(request.text)

    save_cached_response("extract-entities", payload, result)

    return result

# --------------------------------------------------
# 9. Listing summarization endpoint
# --------------------------------------------------

@app.post("/summarize")
def summarize_listing(request: SummaryRequest):

    payload = request.model_dump()

    cached, result = get_cached_response("summarize", payload)

    if cached:
        return result

    listing = request.model_dump()

    summary = listing_summarizer.generate_listing_summary(listing)

    result = {
        "summary": summary
    }

    save_cached_response("summarize", payload, result)

    return result

# --------------------------------------------------
# 10. Fair Housing compliance endpoint
# --------------------------------------------------

@app.post("/check-compliance")
def check_compliance(request: ComplianceRequest):

    payload = request.model_dump()

    cached, result = get_cached_response("check-compliance", payload)

    if cached:
        return result

    result = compliance_checker.check_listing(request.text)

    save_cached_response("check-compliance", payload, result)

    return result

# --------------------------------------------------
# Listing search endpoint
# --------------------------------------------------

@app.post("/search")
def search_listings(request: SearchRequest):

    payload = request.model_dump()

    cached, result = get_cached_response("search", payload)

    if cached:
        return result

    if request.method == "bm25":
        searcher = bm25_searcher
    else:
        searcher = get_semantic_searcher()

    search_results = searcher.search(
        request.query,
        top_k=request.top_k
    )

    results = []

    # Match remarks to their original listing rows
    remark_indices = defaultdict(list)

    for index, remark in enumerate(remarks):
        remark_indices[remark].append(index)

    used_indices = defaultdict(int)

    for remark, score in search_results:

        matching_indices = remark_indices[remark]
        occurrence = used_indices[remark]

        listing_index = matching_indices[occurrence]
        used_indices[remark] += 1

        listing = json.loads(
            listings_df.iloc[listing_index].to_json()
        )

        results.append({
            "listing": listing,
            "score": score
        })

    result = {
        "query": request.query,
        "method": request.method,
        "total_results": len(results),
        "results": results
    }

    save_cached_response("search", payload, result)

    return result

# --------------------------------------------------
# Listing signal extraction endpoint
# --------------------------------------------------

@app.post("/extract-signals")
def extract_signals(request: SignalRequest):

    payload = request.model_dump()

    cached, result = get_cached_response("extract-signals", payload)

    if cached:
        return result

    listing_record = {
        "L_ListingID": request.listing_id,
        "L_Remarks": request.text
    }

    result = signal_extractor.extract_signals(listing_record)

    save_cached_response("extract-signals", payload, result)

    return result
