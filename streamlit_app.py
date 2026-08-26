import hashlib
import html
import json
from pathlib import Path

import altair as alt
import pandas as pd
import plotly.graph_objects as go
import streamlit as st


BASE_DIR = Path(__file__).parent
ITINERARY_DIR = BASE_DIR / "fit_itineraries_with_metadata_all"
SUMMARY_FILE = BASE_DIR / "itinerary_analysis_summary.json"

CITY_NAME_ALIASES = {
    "BYRON BAY": "Byron Bay",
    "Bunderberg": "Bundaberg",
    "Franz Joseph": "Franz Josef",
    "Franz josef": "Franz Josef",
    "Harvey Bay": "Hervey Bay",
    "Me;bourne": "Melbourne",
    "Mount cook": "Mount Cook",
    "Paihia, Northland": "Paihia",
    "Port douglas": "Port Douglas",
    "Quesnstown": "Queenstown",
    "SydneyPoint": "Sydney",
    "Tanglooma": "Tangalooma Island",
    "WANAKA": "Wanaka",
    "Whitsunday": "Whitsundays",
    "airlie": "Airlie Beach",
    "hamilton": "Hamilton",
    "kangaroo Island": "Kangaroo Island",
    "picton": "Picton",
    "te anau": "Te Anau",
    "Tekapo": "Lake Tekapo",
    "tekapo": "Lake Tekapo",
    "twizel": "Twizel",
}

st.set_page_config(
    page_title="Itinerary portfolio dashboard",
    page_icon="🧭",
    layout="wide",
)


def normalize_city(value):
    """Return the canonical dashboard label for a source city value."""
    city = str(value or "Unknown").strip() or "Unknown"
    return CITY_NAME_ALIASES.get(city, city)


def to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clear_filter_state():
    """Reset every sidebar filter to the full-portfolio defaults."""
    st.session_state["filter_states"] = []
    st.session_state["filter_cities"] = []
    st.session_state["filter_days"] = (0, st.session_state["maximum_days"])


def colored_badges(value):
    """Render each location name as a compact colored badge."""
    palette = [
        ("#E7F3EC", "#246B45"),
        ("#E8F0FA", "#285B8F"),
        ("#FFF1D6", "#8A5A00"),
        ("#F9E5E5", "#9B3434"),
        ("#EEE8F8", "#65448C"),
    ]
    names = [name.strip() for name in str(value or "Unknown").split(" + ")]
    badges = []
    for name in names:
        if not name:
            continue
        palette_index = int(
            hashlib.sha256(name.encode("utf-8")).hexdigest(),
            16,
        ) % len(palette)
        background, foreground = palette[palette_index]
        badges.append(
            f'<span style="display:inline-block;margin:1px 3px 1px 0;'
            f'padding:3px 8px;border-radius:999px;background:{background};'
            f'color:{foreground};font-size:0.82rem;font-weight:600;">'
            f'{html.escape(name)}</span>'
        )
    return " ".join(badges) or "-"


def style_location_columns(frame):
    """Apply consistent colors to every city or state column in a table."""
    styled = frame.style
    palette = ["#E7F3EC", "#E8F0FA", "#FFF1D6", "#F9E5E5", "#EEE8F8"]

    def cell_color(value):
        name = str(value or "Unknown")
        palette_index = int(
            hashlib.sha256(name.encode("utf-8")).hexdigest(),
            16,
        ) % len(palette)
        return f"background-color: {palette[palette_index]}; font-weight: 600;"

    for column in frame.columns:
        if str(column).strip().lower() in {
            "city",
            "cities",
            "state",
            "states",
        }:
            styled = styled.map(cell_color, subset=[column])
    return styled


def location_table(frame):
    """Render a compact table with one badge per city or state value."""
    table = frame.copy()
    for column in table.columns:
        if str(column).strip().lower() in {
            "city",
            "cities",
            "state",
            "states",
        }:
            table[column] = table[column].map(colored_badges)
    st.markdown(
        table.to_html(index=False, escape=False, classes="location-table"),
        unsafe_allow_html=True,
    )


def paginated_location_table(frame, key, page_size=10):
    """Render a location table with a compact page selector."""
    page_count = max(1, (len(frame) + page_size - 1) // page_size)
    page = st.selectbox(
        f"Page ({len(frame)} records)",
        range(1, page_count + 1),
        key=f"{key}_page",
    )
    start = (page - 1) * page_size
    location_table(frame.iloc[start:start + page_size])


def colorful_bar_chart(frame, category_column, value_column, x_label, y_label, key):
    """Render a bar chart with a distinct, consistent color per bar."""
    palette = [
        "#315C75",
        "#D18B38",
        "#C8663D",
        "#6B8E5E",
        "#7A6291",
        "#3D8B8B",
        "#B85C72",
    ]
    chart = go.Figure(
        data=[
            go.Bar(
                x=frame[category_column],
                y=frame[value_column],
                marker_color=[palette[index % len(palette)] for index in range(len(frame))],
                hovertemplate=(
                    f"<b>%{{x}}</b><br>{y_label}: %{{y}}<extra></extra>"
                ),
            )
        ]
    )
    chart.update_layout(
        xaxis_title=x_label,
        yaxis_title=y_label,
        height=400,
        showlegend=False,
        hovermode="closest",
        margin=dict(t=20, r=20, b=80),
    )
    st.plotly_chart(chart, key=key, use_container_width=True)


@st.cache_data(show_spinner="Loading itinerary portfolio…")
def load_data(data_dir: str, summary_path: str, source_version: int):
    """Normalize itinerary JSON files into dashboard-ready tables."""
    del source_version  # Included in the cache key to refresh after source updates.

    data_path = Path(data_dir)
    summary_file = Path(summary_path)
    if not data_path.is_dir():
        raise FileNotFoundError(f"Itinerary directory not found: {data_path}")
    if not summary_file.is_file():
        raise FileNotFoundError(f"Summary file not found: {summary_file}")

    with summary_file.open(encoding="utf-8") as file:
        summary = json.load(file)

    quotes, cities, states, products, hotels = [], [], [], [], []
    invalid_files = 0

    for path in sorted(data_path.glob("*.json")):
        try:
            with path.open(encoding="utf-8") as file:
                record = json.load(file)
        except (OSError, json.JSONDecodeError):
            invalid_files += 1
            continue

        quote_no = str(record.get("quote_no") or path.stem)
        city_names, state_names = [], []

        for item in record.get("citys") or []:
            if not isinstance(item, dict):
                continue
            for city, days in item.items():
                city = normalize_city(city)
                city_names.append(city)
                cities.append({
                    "quote_no": quote_no,
                    "city": city,
                    "city_days": to_int(days),
                })

        for item in record.get("states") or []:
            if not isinstance(item, dict):
                continue
            for state, days in item.items():
                state = str(state).strip() or "Unknown"
                state_names.append(state)
                states.append({
                    "quote_no": quote_no,
                    "state": state,
                    "state_days": to_int(days),
                })

        product_rows = [
            item for item in (record.get("products") or [])
            if isinstance(item, dict)
        ]
        hotel_rows = [
            item for item in (record.get("hotels") or [])
            if isinstance(item, dict)
        ]
        declared_days = to_int(record.get("days"))
        max_product_day = max(
            (to_int(item.get("day")) for item in product_rows),
            default=0,
        )

        quotes.append({
            "quote_no": quote_no,
            "days": declared_days,
            "cities": " + ".join(sorted(set(city_names))) or "—",
            "states": " + ".join(sorted(set(state_names))) or "—",
            "city_count": len(set(city_names)),
            "product_count": len(product_rows),
            "hotel_count": len(hotel_rows),
            "duration_flag": declared_days > 0 and max_product_day > declared_days,
        })

        for item in product_rows:
            products.append({
                "quote_no": quote_no,
                "day": to_int(item.get("day")),
                "category": str(item.get("category") or "Unknown").strip(),
                "product": str(item.get("productname") or "Unknown").strip(),
                "city": normalize_city(item.get("city")),
            })

        for item in hotel_rows:
            checkin = pd.to_datetime(item.get("checkin"), errors="coerce")
            checkout = pd.to_datetime(item.get("checkout"), errors="coerce")
            hotels.append({
                "quote_no": quote_no,
                "hotel": str(item.get("productname") or "Unknown").strip(),
                "city": normalize_city(item.get("city")),
                "checkin": checkin,
                "checkout": checkout,
                "nights": (
                    (checkout - checkin).days
                    if pd.notna(checkin) and pd.notna(checkout)
                    else None
                ),
            })

    quotes_frame = pd.DataFrame(quotes)
    cities_frame = pd.DataFrame(cities)
    states_frame = pd.DataFrame(states)
    products_frame = pd.DataFrame(products)
    hotels_frame = pd.DataFrame(hotels)

    # Product and hotel rows contain city but not state. Infer one canonical state
    # per city from the most frequent city-state co-occurrence in quote metadata.
    city_state_pairs = (
        cities_frame[["quote_no", "city"]]
        .drop_duplicates()
        .merge(
            states_frame[["quote_no", "state"]].drop_duplicates(),
            on="quote_no",
        )
        .groupby(["city", "state"], as_index=False)["quote_no"]
        .nunique()
        .rename(columns={"quote_no": "quotes"})
        .sort_values(
            ["city", "quotes", "state"],
            ascending=[True, False, True],
        )
        .drop_duplicates("city")
    )
    city_to_state = city_state_pairs.set_index("city")["state"].to_dict()
    cities_frame["state"] = (
        cities_frame["city"].map(city_to_state).fillna("Unmapped")
    )
    products_frame["state"] = (
        products_frame["city"].map(city_to_state).fillna("Unmapped")
    )
    hotels_frame["state"] = (
        hotels_frame["city"].map(city_to_state).fillna("Unmapped")
    )

    return (
        summary,
        quotes_frame,
        cities_frame,
        states_frame,
        products_frame,
        hotels_frame,
        invalid_files,
    )


def penetration(frame, dimension, quote_total, limit=10):
    """Return quote-level penetration without inflating repeated rows."""
    if frame.empty or not quote_total:
        return pd.DataFrame(columns=[dimension, "quotes", "share_pct"])

    result = (
        frame.groupby(dimension, as_index=False)["quote_no"]
        .nunique()
        .rename(columns={"quote_no": "quotes"})
        .sort_values(["quotes", dimension], ascending=[False, True])
        .head(limit)
    )
    result["share_pct"] = (
        result["quotes"].div(quote_total).mul(100).round(1)
    )
    return result


def entity_rank(frame, entity, quote_total, limit=15):
    """Rank products or hotels while retaining city and inferred state."""
    if frame.empty or not quote_total:
        return pd.DataFrame(
            columns=[entity, "city", "state", "quotes", "share_pct"]
        )

    result = (
        frame.groupby([entity, "city", "state"], as_index=False)["quote_no"]
        .nunique()
        .rename(columns={"quote_no": "quotes"})
        .sort_values(["quotes", entity], ascending=[False, True])
        .head(limit)
    )
    result["share_pct"] = (
        result["quotes"].div(quote_total).mul(100).round(1)
    )
    return result


def rank_table(frame, dimension):
    display = frame.copy()
    display.insert(0, "Rank", range(1, len(display) + 1))
    display = display.rename(columns={
        dimension: "Name",
        "city": "City",
        "state": "State",
        "quotes": "Quotes",
        "share_pct": "Quote share",
    })
    display["Quote share"] = display["Quote share"].map(
        lambda value: f"{value:.1f}%"
    )
    return display


try:
    (
        summary,
        quotes_df,
        cities_df,
        states_df,
        products_df,
        hotels_df,
        invalid_files,
    ) = load_data(
        str(ITINERARY_DIR),
        str(SUMMARY_FILE),
        SUMMARY_FILE.stat().st_mtime_ns,
    )
except (FileNotFoundError, OSError, json.JSONDecodeError) as error:
    st.error(f"The dashboard could not load its data. {error}")
    st.stop()

if quotes_df.empty:
    st.warning("No valid itinerary records were found.")
    st.stop()


st.title("🧭 Itinerary portfolio dashboard")
st.caption(
    "Demand, itinerary composition, and data quality across "
    f"{len(quotes_df):,} quotes. City and product shares are non-exclusive."
)

with st.sidebar:
    st.header("Portfolio filters")
    maximum_days = max(int(quotes_df["days"].max()), 1)
    st.session_state["maximum_days"] = maximum_days
    with st.form("portfolio_filters"):
        selected_states = st.multiselect(
            "Contains state or region",
            sorted(states_df["state"].dropna().unique()),
            placeholder="All states and regions",
            key="filter_states",
        )
        selected_cities = st.multiselect(
            "Contains city",
            sorted(cities_df["city"].dropna().unique()),
            placeholder="All cities",
            key="filter_cities",
        )
        day_range = st.slider(
            "Declared itinerary days",
            min_value=0,
            max_value=maximum_days,
            value=(0, maximum_days),
            key="filter_days",
        )
        st.form_submit_button("Apply filters", type="primary", use_container_width=True)
    st.button(
        "Clear all filters",
        on_click=clear_filter_state,
        use_container_width=True,
    )
    st.divider()
    st.caption("Sources")
    st.caption("fit_itineraries_with_metadata_all/*.json")
    st.caption("itinerary_analysis_summary.json")


filtered_quotes = quotes_df[quotes_df["days"].between(*day_range)]

if selected_states:
    state_quote_ids = states_df[
        states_df["state"].isin(selected_states)
    ]["quote_no"].unique()
    filtered_quotes = filtered_quotes[
        filtered_quotes["quote_no"].isin(state_quote_ids)
    ]

if selected_cities:
    city_quote_ids = cities_df[
        cities_df["city"].isin(selected_cities)
    ]["quote_no"].unique()
    filtered_quotes = filtered_quotes[
        filtered_quotes["quote_no"].isin(city_quote_ids)
    ]

if filtered_quotes.empty:
    st.warning(
        "No itineraries match the current filters. Broaden a filter to continue."
    )
    st.stop()

quote_ids = set(filtered_quotes["quote_no"])
filtered_cities = cities_df[cities_df["quote_no"].isin(quote_ids)]
filtered_states = states_df[states_df["quote_no"].isin(quote_ids)]
filtered_products = products_df[products_df["quote_no"].isin(quote_ids)]
filtered_hotels = hotels_df[hotels_df["quote_no"].isin(quote_ids)]

# Scope product and hotel rows to the selected state and city.
if selected_states:
    filtered_products = filtered_products[
        filtered_products["state"].isin(selected_states)
    ]
    filtered_hotels = filtered_hotels[
        filtered_hotels["state"].isin(selected_states)
    ]

if selected_cities:
    filtered_products = filtered_products[
        filtered_products["city"].isin(selected_cities)
    ]
    filtered_hotels = filtered_hotels[
        filtered_hotels["city"].isin(selected_cities)
    ]

quote_count = len(filtered_quotes)
cards = st.columns(5)
metrics = [
    (
        "Quotes",
        f"{quote_count:,}",
        f"{quote_count / len(quotes_df):.1%} of portfolio",
    ),
    (
        "Median days",
        f"{filtered_quotes['days'].median():.0f}",
        "Declared duration",
    ),
    (
        "Avg. cities",
        f"{filtered_quotes['city_count'].mean():.1f}",
        "Unique cities per quote",
    ),
    (
        "Avg. products",
        f"{filtered_quotes['product_count'].mean():.1f}",
        "Rows per quote",
    ),
    (
        "Avg. hotels",
        f"{filtered_quotes['hotel_count'].mean():.1f}",
        "Rows per quote",
    ),
]
for card, (label, value, help_text) in zip(cards, metrics):
    card.metric(label, value, help=help_text)


dashboard_tabs = st.tabs([
    "Overview",
    "Destination demand",
    "Products",
    "Hotels",
    "Quality & records",
])

with dashboard_tabs[0]:
    left, right = st.columns(2)

    with left:
        st.subheader("Products per itinerary")
        product_counts = (
            filtered_quotes.groupby("product_count", as_index=False)["quote_no"]
            .count()
            .rename(columns={"product_count": "product_count", "quote_no": "quotes"})
            .sort_values("product_count")
        )

        fig_products = go.Figure(
            data=[
                go.Bar(
                    x=product_counts["product_count"],
                    y=product_counts["quotes"],
                    marker=dict(color="#315C75"),
                    hovertemplate="<b>%{x} products</b><br>%{y} quotes<extra></extra>",
                )
            ]
        )
        fig_products.update_layout(
            xaxis_title="Products per itinerary",
            yaxis_title="Number of quotes",
            height=400,
            showlegend=False,
            hovermode="closest",
        )
        
        click_data = st.plotly_chart(
            fig_products, 
            key="product_chart",
            on_select="rerun",
            use_container_width=True
        )
        st.caption("Distribution of product rows included in each quote. Click a bar to see details.")

        selected_product_count = None
        if click_data and "selection" in click_data and "points" in click_data["selection"]:
            points = click_data["selection"]["points"]
            if points and len(points) > 0:
                selected_product_count = int(points[0]["x"])

        if selected_product_count is not None:
            st.markdown(f"### Quotes with {selected_product_count} products")
            detail_quotes = filtered_quotes[
                filtered_quotes["product_count"] == selected_product_count
            ].copy()
            detail_quotes = detail_quotes.sort_values("quote_no")

            page_size = 10
            page_count = max(1, (len(detail_quotes) + page_size - 1) // page_size)
            page = st.selectbox(
                f"Page ({len(detail_quotes)} quotes)",
                range(1, page_count + 1),
                key="product_quote_page",
            )
            page_start = (page - 1) * page_size
            page_quotes = detail_quotes.iloc[page_start:page_start + page_size]
            
            # Keep the action control in the same row as its quote details.
            with st.container(border=True):
                header = st.columns([1.2, 0.5, 0.8, 2, 2, 0.9])
                for column, label in zip(
                    header,
                    ["Quote", "Days", "Products", "Cities", "States", "Action"],
                ):
                    column.markdown(f"**{label}**")
                for _, row in page_quotes.iterrows():
                    quote_id = row["quote_no"]
                    cells = st.columns([1.2, 0.5, 0.8, 2, 2, 0.9])
                    cells[0].write(quote_id)
                    cells[1].write(row["days"])
                    cells[2].write(row["product_count"])
                    cells[3].markdown(colored_badges(row["cities"]), unsafe_allow_html=True)
                    cells[4].markdown(colored_badges(row["states"]), unsafe_allow_html=True)
                    if cells[5].button(
                        "Preview",
                        key=f"product_preview_{quote_id}",
                        help=f"View details for {quote_id}",
                    ):
                        st.session_state.selected_quote_detail = quote_id
                        st.session_state.selected_quote_dialog_source = "product"
            
            # Display details in a modal popup
            if (
                "selected_quote_detail" in st.session_state
                and st.session_state.get("selected_quote_dialog_source") == "product"
            ):
                selected_detail_quote = st.session_state.selected_quote_detail
                
                @st.dialog("Product Quote Details", width="large")
                def show_quote_details():
                    quote_products = filtered_products[
                        filtered_products["quote_no"] == selected_detail_quote
                    ][["day", "category", "product", "city", "state"]].sort_values("day")
                    quote_hotels = filtered_hotels[
                        filtered_hotels["quote_no"] == selected_detail_quote
                    ][["hotel", "city", "state", "checkin", "checkout", "nights"]]
                    
                    st.markdown(f"### {selected_detail_quote}")
                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown(f"**Products ({len(quote_products)} items)**")
                        st.dataframe(style_location_columns(quote_products), hide_index=True, use_container_width=True)
                    with col2:
                        st.markdown(f"**Hotels ({len(quote_hotels)} items)**")
                        st.dataframe(style_location_columns(quote_hotels), hide_index=True, use_container_width=True)
                
                show_quote_details()
                st.session_state.pop("selected_quote_detail", None)
                st.session_state.pop("selected_quote_dialog_source", None)

    with right:
        st.subheader("Itinerary length")
        durations = (
            filtered_quotes.groupby("days", as_index=False)["quote_no"]
            .count()
            .rename(columns={"days": "days", "quote_no": "quotes"})
            .sort_values("days")
        )

        fig_duration = go.Figure(
            data=[
                go.Bar(
                    x=durations["days"],
                    y=durations["quotes"],
                    marker=dict(color="#D18B38"),
                    hovertemplate="<b>%{x} days</b><br>%{y} quotes<extra></extra>",
                )
            ]
        )
        fig_duration.update_layout(
            xaxis_title="Itinerary days",
            yaxis_title="Number of quotes",
            height=400,
            showlegend=False,
            hovermode="closest",
        )
        
        click_data_duration = st.plotly_chart(
            fig_duration, 
            key="duration_chart",
            on_select="rerun",
            use_container_width=True
        )
        st.caption("Quotes by declared itinerary duration. Click a bar to see details.")

        selected_days = None
        if click_data_duration and "selection" in click_data_duration and "points" in click_data_duration["selection"]:
            points = click_data_duration["selection"]["points"]
            if points and len(points) > 0:
                selected_days = int(points[0]["x"])

        if selected_days is not None:
            st.markdown(f"### Quotes with {selected_days} days")
            detail_quotes = filtered_quotes[
                filtered_quotes["days"] == selected_days
            ].copy().sort_values("quote_no")

            page_size = 10
            page_count = max(1, (len(detail_quotes) + page_size - 1) // page_size)
            page = st.selectbox(
                f"Page ({len(detail_quotes)} quotes)",
                range(1, page_count + 1),
                key="duration_quote_page",
            )
            page_start = (page - 1) * page_size
            page_quotes = detail_quotes.iloc[page_start:page_start + page_size]

            # Keep the action control in the same row as its quote details.
            with st.container(border=True):
                header = st.columns([1.2, 0.5, 0.8, 2, 2, 0.9])
                for column, label in zip(
                    header,
                    ["Quote", "Days", "Products", "Cities", "States", "Action"],
                ):
                    column.markdown(f"**{label}**")
                for _, row in page_quotes.iterrows():
                    quote_id = row["quote_no"]
                    cells = st.columns([1.2, 0.5, 0.8, 2, 2, 0.9])
                    cells[0].write(quote_id)
                    cells[1].write(row["days"])
                    cells[2].write(row["product_count"])
                    cells[3].markdown(colored_badges(row["cities"]), unsafe_allow_html=True)
                    cells[4].markdown(colored_badges(row["states"]), unsafe_allow_html=True)
                    if cells[5].button(
                        "Preview",
                        key=f"duration_preview_{quote_id}",
                        help=f"View details for {quote_id}",
                    ):
                        st.session_state.selected_quote_detail = quote_id
                        st.session_state.selected_quote_dialog_source = "duration"
            
            # Display details in a modal popup
            if (
                "selected_quote_detail" in st.session_state
                and st.session_state.get("selected_quote_dialog_source") == "duration"
            ):
                selected_detail_quote = st.session_state.selected_quote_detail
                
                @st.dialog("Duration Quote Details", width="large")
                def show_quote_details():
                    quote_products = filtered_products[
                        filtered_products["quote_no"] == selected_detail_quote
                    ][["day", "category", "product", "city", "state"]].sort_values("day")
                    quote_hotels = filtered_hotels[
                        filtered_hotels["quote_no"] == selected_detail_quote
                    ][["hotel", "city", "state", "checkin", "checkout", "nights"]]
                    
                    st.markdown(f"### {selected_detail_quote}")
                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown(f"**Products ({len(quote_products)} items)**")
                        st.dataframe(style_location_columns(quote_products), hide_index=True, use_container_width=True)
                    with col2:
                        st.markdown(f"**Hotels ({len(quote_hotels)} items)**")
                        st.dataframe(style_location_columns(quote_hotels), hide_index=True, use_container_width=True)
                
                show_quote_details()
                st.session_state.pop("selected_quote_detail", None)
                st.session_state.pop("selected_quote_dialog_source", None)

    if selected_product_count is not None and selected_days is not None:
        matching_quotes = filtered_quotes[
            (filtered_quotes["product_count"] == selected_product_count)
            & (filtered_quotes["days"] == selected_days)
        ].sort_values("quote_no")

        st.markdown(
            f"### Quotes with {selected_product_count} products and {selected_days} days"
        )
        if matching_quotes.empty:
            st.info("No quotes match both selected criteria.")
        else:
            with st.container(border=True):
                header = st.columns([1.2, 0.5, 0.8, 2, 2, 0.9])
                for column, label in zip(
                    header,
                    ["Quote", "Days", "Products", "Cities", "States", "Action"],
                ):
                    column.markdown(f"**{label}**")
                for _, row in matching_quotes.iterrows():
                    quote_id = row["quote_no"]
                    cells = st.columns([1.2, 0.5, 0.8, 2, 2, 0.9])
                    cells[0].write(quote_id)
                    cells[1].write(row["days"])
                    cells[2].write(row["product_count"])
                    cells[3].markdown(colored_badges(row["cities"]), unsafe_allow_html=True)
                    cells[4].markdown(colored_badges(row["states"]), unsafe_allow_html=True)
                    if cells[5].button(
                        "Preview",
                        key=f"combined_preview_{quote_id}",
                        help=f"View details for {quote_id}",
                    ):
                        st.session_state.selected_quote_detail = quote_id
                        st.session_state.selected_quote_dialog_source = "combined"

            if (
                "selected_quote_detail" in st.session_state
                and st.session_state.get("selected_quote_dialog_source") == "combined"
            ):
                selected_detail_quote = st.session_state.selected_quote_detail

                @st.dialog("Combined Quote Details", width="large")
                def show_combined_quote_details():
                    quote_products = filtered_products[
                        filtered_products["quote_no"] == selected_detail_quote
                    ][["day", "category", "product", "city", "state"]].sort_values("day")
                    quote_hotels = filtered_hotels[
                        filtered_hotels["quote_no"] == selected_detail_quote
                    ][["hotel", "city", "state", "checkin", "checkout", "nights"]]

                    st.markdown(f"### {selected_detail_quote}")
                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown(f"**Products ({len(quote_products)} items)**")
                        st.dataframe(style_location_columns(quote_products), hide_index=True, use_container_width=True)
                    with col2:
                        st.markdown(f"**Hotels ({len(quote_hotels)} items)**")
                        st.dataframe(style_location_columns(quote_hotels), hide_index=True, use_container_width=True)

                show_combined_quote_details()
                st.session_state.pop("selected_quote_detail", None)
                st.session_state.pop("selected_quote_dialog_source", None)


with dashboard_tabs[1]:
    top_cities = penetration(filtered_cities, "city", quote_count, 12)
    top_states = penetration(filtered_states, "state", quote_count, 12)
    all_cities = penetration(
        filtered_cities,
        "city",
        quote_count,
        filtered_cities["city"].nunique(),
    )
    all_states = penetration(
        filtered_states,
        "state",
        quote_count,
        filtered_states["state"].nunique(),
    )
    left, right = st.columns(2)

    with left:
        st.subheader("Top cities")
        colorful_bar_chart(top_cities, "city", "quotes", "City", "Number of quotes", "destination_cities_chart")
        paginated_location_table(rank_table(all_cities, "city"), "destination_cities")

    with right:
        st.subheader("Top states and regions")
        colorful_bar_chart(top_states, "state", "quotes", "State or region", "Number of quotes", "destination_states_chart")
        paginated_location_table(rank_table(all_states, "state"), "destination_states")

    st.subheader("Most common city combinations")
    routes = (
        filtered_quotes.groupby("cities", as_index=False)["quote_no"]
        .count()
        .rename(columns={"cities": "Route", "quote_no": "Quotes"})
        .sort_values("Quotes", ascending=False)
    )
    paginated_location_table(routes, "destination_routes")


with dashboard_tabs[2]:
    scope_parts = selected_states + selected_cities
    product_scope = ", ".join(scope_parts) if scope_parts else "All locations"
    product_quote_count = filtered_products["quote_no"].nunique()
    products_by_state = penetration(
        filtered_products, "state", quote_count, 12
    )
    products_by_city = penetration(
        filtered_products, "city", quote_count, 15
    )
    all_products_by_state = penetration(
        filtered_products,
        "state",
        quote_count,
        filtered_products["state"].nunique(),
    )
    all_products_by_city = penetration(
        filtered_products,
        "city",
        quote_count,
        filtered_products["city"].nunique(),
    )
    all_categories = penetration(
        filtered_products,
        "category",
        quote_count,
        filtered_products["category"].nunique(),
    )
    all_products = entity_rank(
        filtered_products,
        "product",
        quote_count,
        len(filtered_products[["product", "city", "state"]].drop_duplicates()),
    )

    st.subheader(f"Product analysis — {product_scope}")
    product_cards = st.columns(3)
    product_cards[0].metric("Product rows", f"{len(filtered_products):,}")
    product_cards[1].metric(
        "Unique products",
        f"{filtered_products['product'].nunique():,}",
    )
    product_cards[2].metric(
        "Quotes with products",
        f"{product_quote_count:,}",
        f"{product_quote_count / quote_count:.1%} of filtered quotes",
    )

    product_geo_cols = st.columns(2)

    with product_geo_cols[0]:
        st.markdown("#### Products by state or region")
        if products_by_state.empty:
            st.info("No state-level product data matches the filters.")
        else:
            colorful_bar_chart(products_by_state, "state", "quotes", "State or region", "Quotes containing products", "product_states_chart")
            paginated_location_table(rank_table(all_products_by_state, "state"), "product_states")

    with product_geo_cols[1]:
        st.markdown("#### Products by city")
        if products_by_city.empty:
            st.info("No city-level product data matches the filters.")
        else:
            colorful_bar_chart(products_by_city, "city", "quotes", "City", "Quotes containing products", "product_cities_chart")
            paginated_location_table(rank_table(all_products_by_city, "city"), "product_cities")

    left, right = st.columns([1, 1.4])
    with left:
        st.markdown("#### Category penetration")
        if all_categories.empty:
            st.info("No product categories match the filters.")
        else:
            paginated_location_table(rank_table(all_categories, "category"), "product_categories")
        st.caption(
            "A quote can contain multiple categories, so shares do not total 100%."
        )

    with right:
        st.markdown("#### All products")
        if all_products.empty:
            st.info("No products match the selected filters.")
        else:
            paginated_location_table(rank_table(all_products, "product"), "top_products")
        st.caption("Each ranked product includes its city and inferred state.")

with dashboard_tabs[3]:
    scope_parts = selected_states + selected_cities
    hotel_scope = ", ".join(scope_parts) if scope_parts else "All locations"
    hotel_quote_count = filtered_hotels["quote_no"].nunique()
    hotels_by_state = penetration(
        filtered_hotels, "state", quote_count, 12
    )
    hotels_by_city = penetration(
        filtered_hotels, "city", quote_count, 15
    )
    all_hotels_by_state = penetration(
        filtered_hotels,
        "state",
        quote_count,
        filtered_hotels["state"].nunique(),
    )
    all_hotels_by_city = penetration(
        filtered_hotels,
        "city",
        quote_count,
        filtered_hotels["city"].nunique(),
    )
    all_hotels = entity_rank(
        filtered_hotels,
        "hotel",
        quote_count,
        len(filtered_hotels[["hotel", "city", "state"]].drop_duplicates()),
    )
    valid_nights = filtered_hotels.loc[
        filtered_hotels["nights"].ge(0),
        "nights",
    ]

    st.subheader(f"Hotel analysis — {hotel_scope}")
    hotel_cards = st.columns(4)
    hotel_cards[0].metric("Hotel stays", f"{len(filtered_hotels):,}")
    hotel_cards[1].metric(
        "Unique hotels",
        f"{filtered_hotels['hotel'].nunique():,}",
    )
    hotel_cards[2].metric(
        "Quotes with hotels",
        f"{hotel_quote_count:,}",
        f"{hotel_quote_count / quote_count:.1%} of filtered quotes",
    )
    hotel_cards[3].metric(
        "Median stay",
        (
            f"{valid_nights.median():.0f} nights"
            if not valid_nights.empty
            else "n/a"
        ),
    )

    hotel_geo_cols = st.columns(2)

    with hotel_geo_cols[0]:
        st.markdown("#### Hotels by state or region")
        if hotels_by_state.empty:
            st.info("No state-level hotel data matches the filters.")
        else:
            colorful_bar_chart(hotels_by_state, "state", "quotes", "State or region", "Quotes containing hotels", "hotel_states_chart")
            paginated_location_table(rank_table(all_hotels_by_state, "state"), "hotel_states")

    with hotel_geo_cols[1]:
        st.markdown("#### Hotels by city")
        if hotels_by_city.empty:
            st.info("No city-level hotel data matches the filters.")
        else:
            colorful_bar_chart(hotels_by_city, "city", "quotes", "City", "Quotes containing hotels", "hotel_cities_chart")
            paginated_location_table(rank_table(all_hotels_by_city, "city"), "hotel_cities")

    st.markdown("#### All hotels")
    if all_hotels.empty:
        st.info("No hotels match the selected filters.")
    else:
        paginated_location_table(rank_table(all_hotels, "hotel"), "top_hotels")
    st.caption("Each ranked hotel includes its city and inferred state.")

    if (
        not filtered_hotels.empty
        and filtered_hotels["checkin"].notna().any()
    ):
        monthly = filtered_hotels.dropna(subset=["checkin"]).copy()
        monthly["month"] = (
            monthly["checkin"].dt.to_period("M").astype(str)
        )
        monthly = monthly.groupby("month")["quote_no"].nunique()

        if len(monthly) >= 4:
            st.markdown("#### Hotel check-ins by month")
            st.line_chart(
                monthly.rename("Quotes"),
                x_label="Check-in month",
                y_label="Number of quotes",
                color="#315C75",
            )
            st.caption(
                "Unique filtered quotes with a hotel check-in in each month."
            )


with dashboard_tabs[4]:
    facts = summary.get("dataset", {})
    duplicate_products = max(
        facts.get("raw_product_rows", 0)
        - facts.get("deduplicated_product_rows", 0),
        0,
    )
    duplicate_hotels = max(
        facts.get("raw_hotel_rows", 0)
        - facts.get("deduplicated_hotel_rows", 0),
        0,
    )

    quality_cards = st.columns(5)
    quality_metrics = [
        (
            "Quotes with product duplicates",
            facts.get("quotes_with_product_duplicates", 0),
        ),
        (
            "Quotes with hotel duplicates",
            facts.get("quotes_with_hotel_duplicates", 0),
        ),
        ("Duplicate product rows", duplicate_products),
        ("Duplicate hotel rows", duplicate_hotels),
        (
            "Duration exceptions",
            int(filtered_quotes["duration_flag"].sum()),
        ),
    ]
    for card, (label, value) in zip(quality_cards, quality_metrics):
        card.metric(label, f"{value:,}")

    st.caption(
        "Duplicate KPIs are portfolio-wide. Duration exceptions respect "
        "the active filters and indicate a product scheduled after the "
        "declared itinerary length."
    )

    st.subheader("Quote-level explorer")
    search = st.text_input(
        "Find a quote number",
        placeholder="Example: TDU36555",
    ).strip().upper()

    detail = filtered_quotes.copy()
    if search:
        detail = detail[
            detail["quote_no"]
            .str.upper()
            .str.contains(search, regex=False)
        ]

    detail_columns = {
        "quote_no": "Quote",
        "days": "Days",
        "cities": "Cities",
        "states": "States",
        "product_count": "Products",
        "hotel_count": "Hotels",
        "duration_flag": "Duration exception",
    }
    paginated_location_table(
        detail[list(detail_columns)]
        .rename(columns=detail_columns)
        ,
        "quality_quote_explorer",
    )

    selected_quote = st.selectbox(
        "Inspect itinerary contents",
        options=[""] + detail["quote_no"].tolist(),
        format_func=lambda value: (
            "Select a quote" if not value else value
        ),
    )

    if selected_quote:
        product_col, hotel_col = st.columns(2)

        with product_col:
            st.markdown(f"**{selected_quote} products**")
            rows = filtered_products[
                filtered_products["quote_no"].eq(selected_quote)
            ]
            paginated_location_table(
                rows[[
                    "day",
                    "category",
                    "product",
                    "city",
                    "state",
                ]].sort_values("day"),
                "quality_selected_products",
            )

        with hotel_col:
            st.markdown(f"**{selected_quote} hotels**")
            rows = filtered_hotels[
                filtered_hotels["quote_no"].eq(selected_quote)
            ]
            paginated_location_table(
                rows[[
                    "hotel",
                    "city",
                    "state",
                    "checkin",
                    "checkout",
                    "nights",
                ]],
                "quality_selected_hotels",
            )


st.divider()
st.caption(
    "Coverage: 6,534 itinerary records. Quote-created date, price, "
    "margin, traveler count, and booking history are unavailable, so "
    "revenue and booking trends are intentionally omitted. "
    f"Invalid JSON files skipped: {invalid_files}."
)
