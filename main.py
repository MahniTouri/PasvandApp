import json
import re
from pathlib import Path

import streamlit as st
import folium
from streamlit_folium import st_folium

BASE_DIR = Path(__file__).resolve().parent
LOCAL_JSON_FILE = BASE_DIR / "cities.json"

PLACE_VALUES = {
    "city",
    "town",
    "village",
    "hamlet",
    "suburb",
    "quarter",
    "neighbourhood",
}


def escape_overpass_regex(text: str) -> str:
    special_chars = r'\\.^$|?*+()[]{}'
    escaped = []
    for ch in text:
        if ch in special_chars:
            escaped.append("\\" + ch)
        else:
            escaped.append(ch)
    return "".join(escaped)


def build_name_regex(text: str, mode: str) -> str:
    escaped_text = escape_overpass_regex(text)

    if mode == "prefix":
        return f"^{escaped_text}"
    if mode == "suffix":
        return f"{escaped_text}$"
    if mode == "contains":
        return escaped_text

    raise ValueError("Invalid search mode. Allowed: 'prefix', 'suffix', 'contains'.")


def tags_match(tags: dict, pattern: re.Pattern) -> bool:
    for key in ("name", "name:fa", "name:ar"):
        value = tags.get(key)
        if value and pattern.search(value):
            return True
    return False


def load_local_elements() -> list[dict]:
    if not LOCAL_JSON_FILE.exists():
        raise FileNotFoundError(f"JSON file not found: {LOCAL_JSON_FILE.name}")

    with LOCAL_JSON_FILE.open("r", encoding="utf-8") as f:
        data = json.load(f)

    elements = data.get("elements")
    if not isinstance(elements, list):
        raise ValueError("The JSON file has no valid 'elements' list.")

    return elements


def run_local_search(text: str, mode: str, show_non_matches: bool) -> list[dict]:
    elements = load_local_elements()
    pattern = re.compile(build_name_regex(text, mode))

    results = []

    for el in elements:
        if el.get("type") != "node":
            continue

        tags = el.get("tags", {})
        place = tags.get("place", "")

        if place not in PLACE_VALUES:
            continue

        lat = el.get("lat")
        lon = el.get("lon")
        if lat is None or lon is None:
            continue

        matched = tags_match(tags, pattern)

        if not show_non_matches and not matched:
            continue

        name = tags.get("name") or tags.get("name:fa") or tags.get("name:ar") or "Unnamed"

        results.append({
            "id": el.get("id"),
            "name": name,
            "place": place,
            "lat": lat,
            "lon": lon,
            "matched": matched,
        })

    seen = set()
    unique_results = []
    for item in results:
        key = (item["lat"], item["lon"], item["name"], item["place"])
        if key not in seen:
            seen.add(key)
            unique_results.append(item)

    return unique_results


def build_map(markers: list[dict]) -> folium.Map:
    if markers:
        center_lat = sum(m["lat"] for m in markers) / len(markers)
        center_lon = sum(m["lon"] for m in markers) / len(markers)
        m = folium.Map(location=[center_lat, center_lon], zoom_start=6)
    else:
        m = folium.Map(location=[32.0, 53.0], zoom_start=5)

    bounds = []

    for item in markers:
        color = "#d81b60" if item["matched"] else "#666666"
        fill_opacity = 0.9 if item["matched"] else 0.45
        radius = 5 if item["matched"] else 4

        popup_html = f"""
        <b>{item['name']}</b><br>
        place: {item['place']}<br>
        match: {"yes" if item["matched"] else "no"}<br>
        lat: {item['lat']}<br>
        lon: {item['lon']}
        """

        folium.CircleMarker(
            location=[item["lat"], item["lon"]],
            radius=radius,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=fill_opacity,
            weight=1,
            popup=folium.Popup(popup_html, max_width=300),
            tooltip=item["name"],
        ).add_to(m)

        bounds.append([item["lat"], item["lon"]])

    if bounds:
        m.fit_bounds(bounds)

    return m


st.set_page_config(page_title="OSM Pas o Pishvand Iran", layout="wide")

st.title("OSM Pas o Pishvand Iran")

st.write(
    "Search in Iran for cities, towns, villages, hamlets, suburbs, "
    "quarters and neighbourhoods whose names start with, end with, "
    "or contain the entered text."
)

st.caption(f"Data source: local JSON file: {LOCAL_JSON_FILE.name}")

with st.form("search_form"):
    col1, col2, col3 = st.columns([1, 2, 1])

    with col1:
        mode = st.selectbox(
            "Search for:",
            options=["suffix", "prefix", "contains"],
            index=0,
        )

    with col2:
        text = st.text_input("Text:", placeholder="e. g. ا or آباد")

    with col3:
        show_non_matches = st.checkbox("Show non-matching places too")

    submitted = st.form_submit_button("Search")

markers = []
error = None

if submitted and text.strip():
    try:
        markers = run_local_search(text.strip(), mode, show_non_matches)
    except FileNotFoundError as e:
        error = str(e)
    except json.JSONDecodeError as e:
        error = f"Invalid JSON file: {e}"
    except Exception as e:
        error = f"Unexpected error: {e}"

if error:
    st.error(error)
elif submitted and text.strip():
    match_count = sum(1 for m in markers if m["matched"])
    non_match_count = sum(1 for m in markers if not m["matched"])

    st.success(f"Matching places: {match_count}")

    if show_non_matches:
        st.info(
            f"Non-matching places shown too: {non_match_count} | "
            f"Total displayed: {len(markers)}"
        )

    legend_col1, legend_col2 = st.columns(2)
    with legend_col1:
        st.markdown("🔴 Matching")
    with legend_col2:
        if show_non_matches:
            st.markdown("⚫ Non-matching")

    map_obj = build_map(markers)
    st_folium(map_obj, use_container_width=True, height=700)
else:
    map_obj = build_map([])
    st_folium(map_obj, use_container_width=True, height=700)
