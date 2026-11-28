"""AirNest Streamlit UI. Thin layer: all numbers come from airnest.core."""
from dataclasses import replace
import streamlit as st

from airnest.api.forecast import (get_outdoor_pm25_for_location, search_locations)
from airnest.core.models import (COOKING_FUELS, DEVICES, MEMBER_TYPES,
                                 VENTILATION, Home, Member, ValidationError)
from airnest.core.indoor_model import simulate_day
from airnest.core.plan import build_plan, fmt_hour
from airnest.core.risk import mean
from airnest.llm.explain import explain_with_source
from airnest.ui.charts import day_chart
from airnest.ui.geolocation import current_location_button
from airnest.ui.visuals import (CSS, air_scale_html, band_name, hero_html,
                                home_layout_svg, member_cards_html)

st.set_page_config(page_title="AirNest", page_icon="🏠", layout="wide")
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)
st.markdown(hero_html(), unsafe_allow_html=True)

if "location_results" not in st.session_state:
    st.session_state["location_results"] = [{
        "name": "Delhi", "admin1": "Delhi", "country": "India",
        "latitude": 28.6139, "longitude": 77.2090, "timezone": "Asia/Kolkata",
    }]

def area_input(label: str, key: str, default_m2: float, unit: str) -> float:
    factor = 0.092903 if unit == "ft²" else 1.0
    default = default_m2 / factor
    min_value = 40.0 if unit == "ft²" else 4.0
    max_value = 5382.0 if unit == "ft²" else 500.0
    value = st.number_input(label, min_value=min_value, max_value=max_value,
                            value=default, step=1.0, key=f"{key}_{unit}")
    return value * factor

st.subheader("1. Choose your location")
location_mode = st.radio(
    "How should AirNest find your location?",
    ["Search for a place", "Use my current location"],
    horizontal=True,
)
location = None
if location_mode == "Search for a place":
    with st.form("location_search"):
        location_query = st.text_input("City, town or postal code", "Delhi")
        search_clicked = st.form_submit_button("Search locations")
    if search_clicked:
        try:
            matches = search_locations(location_query)
            if matches:
                st.session_state["location_results"] = matches
                st.session_state["selected_location_index"] = 0
            else:
                st.warning("No matching locations found. Try adding the country name.")
        except (RuntimeError, ValidationError) as err:
            st.error(str(err))
    locations = st.session_state["location_results"]
    selected_location = st.selectbox(
        "Choose your location", range(len(locations)),
        format_func=lambda i: ", ".join(filter(None, (
            locations[i]["name"], locations[i].get("admin1", ""),
            locations[i].get("country", "")))),
        key="selected_location_index",
    )
    location = locations[selected_location]
else:
    st.caption("Your browser will ask permission. AirNest uses the location only to fetch its local forecast.")
    geo_result = current_location_button(
        on_location_change=lambda: None,
        on_location_error_change=lambda: None,
        key="airnest_geolocation",
    )
    if geo_result and geo_result.location:
        st.session_state["current_location"] = geo_result.location
    if geo_result and geo_result.location_error:
        st.warning("Could not get your location. You can search for a city or postal code instead.")
    location = st.session_state.get("current_location")
    if location:
        st.success("Current location is ready for the forecast.")

st.subheader("2. Describe your home")
structure_col, area_col, height_col = st.columns(3)
with structure_col:
    structure = st.selectbox("Home structure", [
        "Apartment / flat", "Detached house", "Row house / townhouse",
        "Shared home", "Studio / single room", "Other",
    ])
with area_col:
    area_unit = st.selectbox("Room size unit", ["m²", "ft²"])
with height_col:
    height_unit = st.selectbox("Ceiling height unit", ["m", "ft"])
    ceiling_default = 2.8 if height_unit == "m" else 9.2
    ceiling_height = st.number_input(
        "Ceiling height", min_value=2.0 if height_unit == "m" else 6.6,
        max_value=5.0 if height_unit == "m" else 16.4,
        value=ceiling_default, step=0.1, key=f"ceiling_height_{height_unit}",
    )
    ceiling_m = ceiling_height if height_unit == "m" else ceiling_height * 0.3048

with st.expander("Rooms in your home", expanded=True):
    hall_count = st.number_input("Halls / living rooms", min_value=0, max_value=8, value=1)
    kitchen_count = st.number_input("Kitchens", min_value=0, max_value=8, value=1)
    bedroom_count = st.number_input("Bedrooms", min_value=0, max_value=8, value=1)
    other_count = st.number_input("Other rooms", min_value=0, max_value=8, value=0)
    room_areas = []
    for i in range(int(hall_count)):
        label = "Hall / living room" if hall_count == 1 else f"Hall / living room {i + 1}"
        room_areas.append((label, area_input(
            f"{label} size", f"hall_area_{i}", 18.0, area_unit)))
    for i in range(int(kitchen_count)):
        label = "Kitchen" if kitchen_count == 1 else f"Kitchen {i + 1}"
        room_areas.append((label, area_input(
            f"{label} size", f"kitchen_area_{i}", 8.0, area_unit)))
    for i in range(int(bedroom_count)):
        room_areas.append((f"Bedroom {i + 1}", area_input(
            f"Bedroom {i + 1} size", f"bedroom_area_{i}", 12.0, area_unit)))
    for i in range(int(other_count)):
        room_areas.append((f"Other room {i + 1}", area_input(
            f"Other room {i + 1} size", f"other_area_{i}", 10.0, area_unit)))
area_m2 = sum(size for _, size in room_areas)
if room_areas:
    st.caption(f"Total home area: {area_m2:.1f} m²")
else:
    st.warning("Select at least one room to estimate your home size.")

vent_col, fuel_col, device_col, language_col = st.columns(4)
with vent_col:
    vent = st.selectbox("Windows", VENTILATION, index=1,
                        format_func=lambda v: v.replace("_", " ").capitalize())
with fuel_col:
    fuel = st.selectbox("Cooking fuel", COOKING_FUELS,
                        format_func=lambda v: {
                            "lpg": "Gas stove (LPG / natural gas)",
                            "induction": "Induction / electric",
                            "wood_chulha": "Wood or biomass stove",
                            "none": "No indoor cooking",
                        }[v])
with device_col:
    device = st.selectbox("Air cleaner you own", DEVICES,
                          format_func=lambda v: v.replace("_", " ").capitalize())
with language_col:
    language = st.selectbox("Advice language", ["English", "Hindi", "Hinglish"])

st.subheader("3. Who lives here?")
count = st.number_input("Number of people", 1, 12, 4)
people = []
cols = st.columns(min(int(count), 4))
for i in range(int(count)):
    with cols[i % len(cols)]:
        name = st.text_input("Name", f"Person {i + 1}", key=f"n{i}")
        kind = st.selectbox("Type", MEMBER_TYPES, key=f"k{i}",
                            format_func=lambda v: v.replace("_", " ").capitalize())
        people.append((name, kind))

if st.button("Make my plan", type="primary"):
    if not location:
        st.error("Search for a place or choose your current location first.")
        st.stop()
    if not room_areas:
        st.error("Add at least one room to continue.")
        st.stop()
    try:
        home = Home("Custom layout", area_m2, ceiling_m, vent, fuel, device,
                    [Member(n, k) for n, k in people])
    except ValidationError as err:
        st.error(str(err))
        st.stop()

    with st.spinner("Fetching today's air forecast..."):
        try:
            outdoor, source = get_outdoor_pm25_for_location(location)
        except RuntimeError as err:
            st.error(str(err))
            st.stop()
    plan = build_plan(home, outdoor)
    facts = {k: plan[k] for k in ("outdoor_mean", "outdoor_band", "cleanest_start",
                                  "vent_hours", "worst_hours", "impact")}
    words, explanation_source = explain_with_source(facts, language)
    kinds = {n: k for n, k in people}

    st.caption(f"Data source: {source}")
    st.markdown(f"### {words['summary']}")
    st.caption(f"Explanation: {explanation_source}")
    room_summary = ", ".join(
        f"{name}: {size / (0.092903 if area_unit == 'ft²' else 1.0):.0f} {area_unit}"
        for name, size in room_areas
    )
    st.caption(f"Home setup: {structure}; {room_summary}.")

    base_avg = mean(plan["indoor_baseline"])
    plan_avg = mean(plan["indoor_plan"])
    shown_base_avg = round(base_avg)
    shown_plan_avg = round(plan_avg)
    reduction_pct = ((shown_base_avg - shown_plan_avg) / shown_base_avg * 100) \
        if shown_base_avg > 0 else 0.0
    peak = max(plan["indoor_plan"])
    peak_hour = plan["indoor_plan"].index(peak)

    c1, c2, c3 = st.columns(3)
    location_name = ", ".join(filter(None, (location["name"], location.get("country", ""))))
    c1.metric(f"{location_name} outdoor air quality", plan["outdoor_band"])
    c2.metric("Best time to open windows", fmt_hour(plan["cleanest_start"]))
    c3.metric("Highest indoor level (short hourly peak)", "A brief spike",
              f"At {fmt_hour(peak_hour)}", delta_color="off")
    st.caption(
        f"Estimated daily indoor air quality: {band_name(base_avg)} → {band_name(plan_avg)} "
        f"({reduction_pct:.1f}% lower particle level than the usual-day estimate). "
        "The hourly peak is separate from the daily average; cooking emissions "
        "may contribute when cooking indoors. The plan estimate assumes a kitchen "
        "exhaust fan runs during cooking. These are model estimates, not measurements."
    )
    st.markdown(air_scale_html(plan["outdoor_mean"]), unsafe_allow_html=True)
    st.caption("Air-quality labels use AirNest's simple PM2.5 guide; they are not a local government AQI.")

    with st.expander("Technical readings (optional)"):
        st.write(f"Outdoor daily average: {plan['outdoor_mean']} µg/m³")
        st.write(f"Indoor daily average, usual day: {base_avg:.1f} µg/m³")
        st.write(f"Indoor daily average, with AirNest: {plan_avg:.1f} µg/m³")
        st.write(f"Highest modeled indoor hourly reading: {peak} µg/m³ at {fmt_hour(peak_hour)}")
        st.caption(
            "µg/m³ means micrograms of fine particles (PM2.5) in each cubic metre of air. "
            "A higher reading means more fine-particle pollution."
        )

    st.subheader("Your home layout")
    display_factor = 0.092903 if area_unit == "ft²" else 1.0
    display_rooms = [(name, size / display_factor) for name, size in room_areas]
    st.markdown(home_layout_svg(display_rooms, structure, plan_avg, area_unit),
                unsafe_allow_html=True)
    st.caption("The boxes show the rooms and sizes you selected; they are schematic, not a measured floor plan. "
               "AirNest currently combines them into one shared-air estimate.")

    st.subheader("Whole-home air estimate")
    usual_col, plan_col = st.columns(2)
    usual_col.metric("Usual day", band_name(base_avg))
    plan_col.metric("With AirNest", band_name(plan_avg),
                    f"{reduction_pct:.1f}% lower particle level", delta_color="off")

    st.subheader("See the impact of a cooking choice")
    if home.cooking_fuel in ("lpg", "wood_chulha"):
        induction_home = replace(home, cooking_fuel="induction")
        induction_day = simulate_day(
            induction_home, outdoor, set(plan["vent_hours"]), exhaust_on_cook=True)
        induction_avg = mean(induction_day)
        cooking_reduction = ((plan_avg - induction_avg) / plan_avg * 100
                             if plan_avg > 0 else 0.0)
        choice_current, choice_alt = st.columns(2)
        current_fuel_label = "Gas stove" if home.cooking_fuel == "lpg" else "Wood / biomass stove"
        choice_current.metric(f"Current plan with {current_fuel_label}", band_name(plan_avg))
        choice_alt.metric("Same plan with induction", band_name(induction_avg),
                          f"{cooking_reduction:.0f}% lower modeled particles",
                          delta_color="off")
        st.caption(
            "This comparison changes the cooking fuel only. It estimates indoor PM2.5 "
            "using AirNest's planning assumptions; it does not estimate electricity use, "
            "carbon emissions, cost, or measured health outcomes. The air-quality label "
            "may stay the same even when the modeled particle level improves."
        )
    elif home.cooking_fuel == "induction":
        st.info("You selected induction / electric cooking. AirNest models this as a lower indoor-particle option than a flame stove.")
    else:
        st.info("You selected no indoor cooking, so there is no cooking-fuel comparison for this home.")

    st.subheader("The day, hour by hour")
    st.altair_chart(day_chart(outdoor, plan["indoor_baseline"], plan["indoor_plan"],
                              plan["vent_hours"]), use_container_width=True)
    st.caption("The green band marks the hours when opening a window helps.")

    st.subheader("What changes for each person")
    st.markdown(member_cards_html(plan["impact"], kinds), unsafe_allow_html=True)
    st.write(f"**Children:** {words['kid_note']}")
    st.write(f"**Elders:** {words['elder_note']}")

    st.subheader("What to do, by budget")
    tabs = st.tabs(["No cost", "Low cost", "Higher cost"])
    for tab, tier in zip(tabs, (0, 500, 5000)):
        with tab:
            for a in plan["actions"]:
                if a.tier == tier:
                    st.markdown(f"**{a.title}**  \n{a.detail}")
else:
    st.info("Choose a location, describe your home, add the people who live there, then press Make my plan.")

st.divider()
st.caption("Indoor values come from a simple one-zone model with planning-grade assumptions. "
           "Outdoor data is modelled (Open-Meteo), not street-level. This is not medical advice: "
           "people with asthma, COPD, or pregnancy should follow their doctor's plan.")
