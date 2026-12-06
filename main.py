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


# --------------------------------------------------
# Structured listing filters for Week 11
# --------------------------------------------------

def normalize_text(value):
    """Normalize text for simple listing comparisons."""

    if value is None:
        return ""

    return str(value).lower().replace("_", " ").strip()



def matches_listing_filters(listing, filters):
    """
    Check whether a listing satisfies the supported
    structured filters returned by QueryUnderstanding.
    """

    remarks_text = normalize_text(listing.get("remarks", ""))

    applied_filters = []
    unsupported_filters = []
    matches = True

    # ----------------------------------------------
    # 1. Numeric filters
    # ----------------------------------------------

    numeric_filters = {
        "beds": ("beds", "exact"),
        "beds_min": ("beds", "min"),
        "beds_max": ("beds", "max"),
        "baths": ("baths", "exact"),
        "baths_min": ("baths", "min"),
        "baths_max": ("baths", "max"),
        "price_min": ("price", "min"),
        "price_max": ("price", "max"),
    }

    for filter_name, (column, comparison) in numeric_filters.items():

        value = filters.get(filter_name)

        if value is None:
            continue

        if column not in listing:
            unsupported_filters.append(filter_name)
            continue

        applied_filters.append(filter_name)

        listing_value = pd.to_numeric(
            pd.Series([listing[column]]),
            errors="coerce"
        ).iloc[0]

        if pd.isna(listing_value):
            matches = False
            continue

        if comparison == "exact" and listing_value != value:
            matches = False

        elif comparison == "min" and listing_value < value:
            matches = False

        elif comparison == "max" and listing_value > value:
            matches = False

    # ----------------------------------------------
    # 2. City filter
    # ----------------------------------------------

    city = filters.get("city")

    if city:

        if "L_City" not in listing:
            unsupported_filters.append("city")

        else:
            applied_filters.append("city")

            listing_city = normalize_text(listing["L_City"])

            if normalize_text(city) != listing_city:
                matches = False

    # ----------------------------------------------
    # 3. Positive and negative amenities
    # ----------------------------------------------

    amenity_aliases = {
        "pool": ["pool", "swimming pool"],
        "garage": ["garage"],
        "garden": ["garden"],
        "fireplace": ["fireplace", "fire place"],
        "basement": ["basement"],
        "balcony": ["balcony"],
        "waterfront": ["waterfront", "water front"],
        "patio": ["patio"],
        "yard": ["yard", "backyard"],
        "air conditioning": [
            "air conditioning",
            "central air",
            "a/c"
        ],
        "gated community": [
            "gated community",
            "gated communities"
        ],
        "tennis court": [
            "tennis court",
            "tennis courts"
        ],
        "fitness center": [
            "fitness center",
            "fitness centres",
            "fitness centre"
        ],
        "dog park": ["dog park"],
        "walking trails": [
            "walking trails",
            "walking trail"
        ],
    }

    def amenity_found(amenity):

        normalized = normalize_text(amenity)

        phrases = amenity_aliases.get(
            normalized,
            [normalized]
        )

        return any(
            phrase in remarks_text
            for phrase in phrases
        )

    # Required amenities
    for amenity in (filters.get("amenities") or []):

        applied_filters.append(f"amenity:{amenity}")

        if not amenity_found(amenity):
            matches = False

    # Excluded amenities
    for amenity in (filters.get("exclude_amenities") or []):

        applied_filters.append(f"exclude:{amenity}")

        if amenity_found(amenity):
            matches = False

    # ----------------------------------------------
    # 4. Additional text-based filters
    # ----------------------------------------------

    text_filter_groups = [
        "nearby_places",
        "features",
        "condition",
        "view"
    ]

    for group in text_filter_groups:

        for value in (filters.get(group) or []):

            phrase = normalize_text(value)

            applied_filters.append(f"{group}:{value}")

            if phrase not in remarks_text:
                matches = False

    # ----------------------------------------------
    # 5. Filters that cannot currently be verified
    # ----------------------------------------------

    unavailable_filters = [
        "property_type",
        "sqft_min",
        "sqft_max",
        "garage_spaces",
        "hoa_max",
        "no_hoa",
        "investment_property",
        "rental_income",
        "price_reduced"
    ]

    for field in unavailable_filters:

        value = filters.get(field)

        if value is not None and value is not False:
            unsupported_filters.append(field)

    # ----------------------------------------------
    # 6. Return results
    # ----------------------------------------------

    return matches, applied_filters, unsupported_filters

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

    cached, result = get_cached_response(
        "search",
        payload
    )

    if cached:
        return result

    # ----------------------------------------------
    # Step 1: Understand the natural-language query
    # ----------------------------------------------

    understanding = query_understanding.understand(
        request.query
    )

    filters = understanding["filters"]

    # ----------------------------------------------
    # Step 2: Select search method
    # ----------------------------------------------

    if request.method == "bm25":
        searcher = bm25_searcher

    else:
        searcher = get_semantic_searcher()

    # ----------------------------------------------
    # Step 3: Retrieve ranked search candidates
    # ----------------------------------------------

    search_results = searcher.search(
        request.query,
        top_k=len(remarks)
    )

    results = []
    applied_filters = []
    unsupported_filters = []

    # Map remarks back to original listing rows
    remark_indices = defaultdict(list)

    for index, remark in enumerate(remarks):
        remark_indices[remark].append(index)

    used_indices = defaultdict(int)

    # ----------------------------------------------
    # Step 4: Apply structured filters
    # ----------------------------------------------

    for remark, score in search_results:

        matching_indices = remark_indices[remark]

        occurrence = used_indices[remark]

        listing_index = matching_indices[occurrence]

        used_indices[remark] += 1

        listing = json.loads(
            listings_df.iloc[listing_index].to_json()
        )

        matches, applied, unsupported = (
            matches_listing_filters(
                listing,
                filters
            )
        )

        for field in applied:
            if field not in applied_filters:
                applied_filters.append(field)

        for field in unsupported:
            if field not in unsupported_filters:
                unsupported_filters.append(field)

        if not matches:
            continue

        results.append({
            "listing": listing,
            "score": score
        })

        # Stop once enough matching results are found
        if len(results) >= request.top_k:
            break

    # ----------------------------------------------
    # Step 5: Build API response
    # ----------------------------------------------

    result = {
        "query": request.query,
        "method": request.method,
        "total_results": len(results),
        "parsed_filters": filters,
        "applied_filters": applied_filters,
        "unsupported_filters": unsupported_filters,
        "intent": understanding["intent"],
        "results": results
    }

    save_cached_response(
        "search",
        payload,
        result
    )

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
