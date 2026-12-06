import streamlit as st
import requests
import time
import pandas as pd

# --------------------------------------------------
# 1. Configuration
# --------------------------------------------------

API_URL = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="Real Estate Intelligent Search",
    page_icon="🏡",
    layout="wide"
)

# --------------------------------------------------
# 2. Session state
# --------------------------------------------------

if "search_history" not in st.session_state:
    st.session_state.search_history = []

if "feedback" not in st.session_state:
    st.session_state.feedback = []

# --------------------------------------------------
# 3. API helper functions
# --------------------------------------------------

def call_api(endpoint, payload=None):

    url = f"{API_URL}/{endpoint}"

    if payload is None:
        response = requests.get(url, timeout=120)
    else:
        response = requests.post(
            url,
            json=payload,
            timeout=120
        )

    response.raise_for_status()

    return response.json()


def get_listing_summary(listing):

    payload = {
        "beds": listing.get("beds"),
        "baths": listing.get("baths"),
        "price": listing.get("price"),
        "L_Address": listing.get("L_Address"),
        "L_City": listing.get("L_City"),
        "remarks": listing.get("remarks", "")
    }

    try:
        result = call_api("summarize", payload)
        return result.get("summary", "Summary unavailable.")

    except requests.RequestException:
        return "Unable to generate summary."


def display_results(results, label):

    st.subheader(label)

    if not results:
        st.warning(
            "No listings matched all your search criteria."
        )

        st.write(
            "Try adjusting your search. For example:"
        )

        st.markdown("""
        - Increase your maximum price.
        - Try a nearby city.
        - Remove an amenity requirement.
        - Adjust the number of bedrooms or bathrooms.
        """)

        return

    st.write(f"**{len(results)} results returned**")

    for index, item in enumerate(results):

        listing = item.get("listing", {})
        score = item.get("score", 0)

        address = listing.get("L_Address", "Address unavailable")
        city = listing.get("L_City", "")
        price = listing.get("price")

        beds = listing.get("beds")
        baths = listing.get("baths")

        with st.container(border=True):

            st.markdown(f"### {address}")

            if city:
                st.write(city)

            if price is not None:
                st.write(f"**Price:** ${float(price):,.0f}")

            st.write(
                f"**Bedrooms:** {beds if pd.notna(beds) else 'N/A'}"
            )

            st.write(
                f"**Bathrooms:** {baths if pd.notna(baths) else 'N/A'}"
            )

            st.caption(f"Search relevance score: {score:.4f}")

            with st.spinner("Generating listing summary..."):
                summary = get_listing_summary(listing)

            st.write("**AI-Generated Summary**")
            st.write(summary)

            with st.expander("View full listing details"):

                st.json(listing)

            listing_id = listing.get("L_ListingID", index)

            feedback_col1, feedback_col2 = st.columns(2)

            with feedback_col1:

                if st.button(
                    "👍 Helpful",
                    key=f"up_{label}_{listing_id}"
                ):

                    st.session_state.feedback.append(1)
                    st.success("Thanks for your feedback!")

            with feedback_col2:

                if st.button(
                    "👎 Not helpful",
                    key=f"down_{label}_{listing_id}"
                ):

                    st.session_state.feedback.append(0)
                    st.success("Feedback recorded!")

# --------------------------------------------------
# 4. Application header
# --------------------------------------------------

st.title("🏡 Real Estate Intelligent Search")

st.markdown(
    """
    Find properties using natural language.

    Our NLP system understands property descriptions,
    searches listing remarks, and generates concise summaries.
    """
)

st.divider()

# --------------------------------------------------
# 5. Search interface
# --------------------------------------------------

query = st.text_input(
    "What kind of property are you looking for?",
    placeholder="Example: 3 bedroom, 2 bathroom house under $700k in Irvine"
)

top_k = st.slider(
    "Number of listings to return",
    min_value=1,
    max_value=20,
    value=5
)

search_button = st.button(
    "🔍 Search Properties",
    type="primary"
)

# --------------------------------------------------
# 6. Search execution
# --------------------------------------------------

if search_button:

    if not query.strip():

        st.warning("Please enter a search query.")

    else:

        try:

            start_time = time.perf_counter()

            # Parse natural language query
            parsed_query = call_api(
                "parse-query",
                {"query": query}
            )

            # Run semantic search
            semantic_response = call_api(
                "search",
                {
                    "query": query,
                    "top_k": top_k,
                    "method": "semantic"
                }
            )

            # Run keyword-only BM25 search
            bm25_response = call_api(
                "search",
                {
                    "query": query,
                    "top_k": top_k,
                    "method": "bm25"
                }
            )

            elapsed_time = time.perf_counter() - start_time

            # Save search metrics
            st.session_state.search_history.append({
                "query": query,
                "latency": elapsed_time,
                "semantic_results": len(
                    semantic_response.get("results", [])
                ),
                "bm25_results": len(
                    bm25_response.get("results", [])
                )
            })

            st.session_state.last_query = query
            st.session_state.last_semantic = semantic_response
            st.session_state.last_bm25 = bm25_response
            st.session_state.last_parsed = parsed_query

        except requests.RequestException as error:

            st.error(
                f"Could not connect to the API: {error}"
            )

        except Exception as error:

            st.error(
                f"An unexpected error occurred: {error}"
            )

# --------------------------------------------------
# 7. Display search results
# --------------------------------------------------

if "last_query" in st.session_state:

    st.divider()

    st.header("Search Results")

    st.write(
        f"Results for: **{st.session_state.last_query}**"
    )

    # Parsed query
    with st.expander("View NLP Query Understanding", expanded=True):

        st.subheader("Parsed Filters")
        st.json(
            st.session_state.last_semantic.get(
                "parsed_filters", {}
            )
        )

        st.subheader("Applied Filters")
        st.write(
            st.session_state.last_semantic.get(
                "applied_filters", []
            )
        )

        st.subheader("Unsupported Filters")
        unsupported = st.session_state.last_semantic.get(
            "unsupported_filters", []
        )

        if unsupported:
            st.warning(
                f"These filters could not be verified: {unsupported}"
            )
        else:
            st.success("All requested filters were supported.")

        st.caption(
            "These are the parsed query outputs. "
            "The current search endpoint does not yet apply "
            "structured filters to the results."
        )

    # Search metrics
    latest = st.session_state.search_history[-1]

    metric1, metric2, metric3 = st.columns(3)

    metric1.metric(
        "Semantic Results",
        len(st.session_state.last_semantic.get("results", []))
    )

    metric2.metric(
        "BM25 Results",
        len(st.session_state.last_bm25.get("results", []))
    )

    metric3.metric(
        "Response Time",
        f"{latest['latency']:.2f} sec"
    )

    st.divider()

    # Side-by-side comparison
    col1, col2 = st.columns(2)

    with col1:

        display_results(
            st.session_state.last_semantic.get("results", []),
            "🧠 NLP Semantic Search"
        )

    with col2:

        display_results(
            st.session_state.last_bm25.get("results", []),
            "🔎 Keyword Search (BM25)"
        )

# --------------------------------------------------
# 8. Metrics dashboard
# --------------------------------------------------

st.divider()


# ==================================================
# SEARCH ANALYTICS DASHBOARD
# ==================================================

st.header("📊 Search Analytics Dashboard")

history = st.session_state.search_history
feedback = st.session_state.feedback

if not history:
    st.info("Run some searches to start collecting analytics.")

else:
    # ----------------------------------------------
    # 1. Prepare analytics data
    # ----------------------------------------------

    analytics_df = pd.DataFrame(history)

    analytics_df["semantic_count"] = pd.to_numeric(
        analytics_df["semantic_results"]
    )

    analytics_df["bm25_count"] = pd.to_numeric(
        analytics_df["bm25_results"]
    )

    total_searches = len(history)

    avg_latency = analytics_df["latency"].mean()

    total_semantic = analytics_df["semantic_count"].sum()
    total_bm25 = analytics_df["bm25_count"].sum()

    total_feedback = len(feedback)

    if total_feedback > 0:
        satisfaction = (
            sum(feedback) / total_feedback
        ) * 100
    else:
        satisfaction = None

    # ----------------------------------------------
    # 2. Main metric cards
    # ----------------------------------------------

    st.subheader("Overall Performance")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total Searches",
        total_searches
    )

    col2.metric(
        "Average Latency",
        f"{avg_latency:.3f} sec"
    )

    col3.metric(
        "Semantic Results",
        total_semantic
    )

    col4.metric(
        "BM25 Results",
        total_bm25
    )

    if satisfaction is not None:
        st.metric(
            "Positive Feedback",
            f"{satisfaction:.1f}%",
            help="Percentage of submitted feedback marked Helpful."
        )
    else:
        st.metric(
            "Positive Feedback",
            "No feedback yet"
        )

    st.divider()

    # ----------------------------------------------
    # 3. Search method comparison
    # ----------------------------------------------

    st.subheader("Search Method Comparison")

    method_data = pd.DataFrame({
        "Search Method": ["Semantic", "BM25"],
        "Total Results Returned": [
            total_semantic,
            total_bm25
        ],
        "Average Results per Search": [
            analytics_df["semantic_count"].mean(),
            analytics_df["bm25_count"].mean()
        ]
    })

    comparison_col1, comparison_col2 = st.columns(2)

    with comparison_col1:
        st.write("**Total Results Returned**")

        st.bar_chart(
            method_data.set_index("Search Method")[
                ["Total Results Returned"]
            ]
        )

    with comparison_col2:
        st.write("**Average Results per Search**")

        st.bar_chart(
            method_data.set_index("Search Method")[
                ["Average Results per Search"]
            ]
        )

    st.caption(
        "These charts compare the number of listings returned, "
        "not search accuracy or relevance."
    )

    st.divider()

    # ----------------------------------------------
    # 4. Search latency
    # ----------------------------------------------

    st.subheader("Search Response Time")

    latency_df = analytics_df[
        ["query", "latency"]
    ].copy()

    latency_df.columns = [
        "Search Query",
        "Response Time (seconds)"
    ]

    st.bar_chart(
        latency_df.set_index("Search Query")
    )

    st.write(
        f"**Fastest search:** "
        f"{analytics_df['latency'].min():.3f} seconds"
    )

    st.write(
        f"**Slowest search:** "
        f"{analytics_df['latency'].max():.3f} seconds"
    )

    st.divider()

    # ----------------------------------------------
    # 5. User feedback
    # ----------------------------------------------

    st.subheader("User Feedback")

    feedback_col1, feedback_col2, feedback_col3 = st.columns(3)

    helpful_count = sum(feedback)
    unhelpful_count = len(feedback) - helpful_count

    feedback_col1.metric(
        "Helpful",
        helpful_count
    )

    feedback_col2.metric(
        "Not Helpful",
        unhelpful_count
    )

    feedback_col3.metric(
        "Total Feedback",
        len(feedback)
    )

    if total_feedback > 0:
        feedback_chart = pd.DataFrame({
            "Feedback": ["Helpful", "Not Helpful"],
            "Count": [helpful_count, unhelpful_count]
        })

        st.bar_chart(
            feedback_chart.set_index("Feedback")
        )

    st.divider()

    # ----------------------------------------------
    # 6. Search history
    # ----------------------------------------------

    st.subheader("Search History")

    history_display = analytics_df[
        ["query", "latency", "semantic_count", "bm25_count"]
    ].copy()

    history_display.columns = [
        "Query",
        "Latency (seconds)",
        "Semantic Results",
        "BM25 Results"
    ]

    st.dataframe(
        history_display,
        use_container_width=True,
        hide_index=True
    )


