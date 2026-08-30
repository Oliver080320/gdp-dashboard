# 🧭 Itinerary Portfolio Dashboard

An interactive Streamlit dashboard for exploring itinerary demand, destination mix, products, hotels, and source-data quality across the itinerary JSON portfolio.

## Features

- Portfolio KPIs for quote volume, itinerary duration, cities, products, and hotels
- Independent filters for state or region, city, and declared itinerary duration
- Overview charts for itinerary length and products per itinerary
- Destination analysis by city, state or region, and common city combinations
- Separate product and hotel analysis tabs
- Product and hotel rankings with city and inferred state context
- State and city figures displayed side by side
- Hotel check-in analysis by month
- Duplicate-row and duration-exception quality checks
- Searchable quote-level explorer with product and hotel details
- Defensive normalization of known city spelling and casing variants

## Data sources

The app expects these paths relative to `streamlit_app.py`:

```text
fit_itineraries_with_metadata_all/
  TDU*.json
itinerary_analysis_summary.json
```

Each itinerary JSON file supplies quote-level metadata, cities, states, products, and hotels. The summary JSON supplies portfolio-level quality statistics and rankings.

The dashboard does not currently analyze quote stage, revenue, margin, traveler count, or quote-creation trends.

## Project structure

```text
gdp-dashboard/
├── streamlit_app.py
├── itinerary_analysis_summary.json
├── fit_itineraries_with_metadata_all/
├── requirements.txt
└── README.md
```

## Run locally

1. Create and activate a virtual environment if desired.

2. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Start the dashboard:

   ```bash
   streamlit run streamlit_app.py
   ```

4. Open the URL shown by Streamlit, normally:

   ```text
   http://localhost:8501
   ```

If port 8501 is already occupied, use another port:

```bash
streamlit run streamlit_app.py --server.port 8502
```

## Using the filters

Use the sidebar to select one or more states or regions, cities, and a declared itinerary-duration range. Select **Apply filters** to update the dashboard or **Clear all filters** to restore the full portfolio.

City and state selections are independent. Product and hotel analysis is scoped to each row's own city and inferred state, preventing unrelated products or hotels from companion cities in a multi-city itinerary from entering the selected-location rankings.

## Metric notes

- **Quote share** is the percentage of filtered quotes containing an item. Because one quote can contain several cities, products, or categories, shares may not sum to 100%.
- **Duration exception** means the latest scheduled product day is greater than the itinerary's declared duration. It is a quality warning, not necessarily a confirmed error.
- Product and hotel state values are inferred from city-state co-occurrence because product and hotel rows contain a city but no direct state field.
- The source loader normalizes known aliases such as `Me;bourne` to `Melbourne`, `SydneyPoint` to `Sydney`, and `Tekapo` to `Lake Tekapo`.

## Data refresh

Replace or update the itinerary files and `itinerary_analysis_summary.json`, then rerun or refresh Streamlit. The summary file's modification timestamp is included in the cache key so updated source data is reloaded.
