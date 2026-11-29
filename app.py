"""AirNest Streamlit UI. Thin layer: all numbers come from airnest.core."""
from dataclasses import replace
from datetime import datetime

import streamlit as st

try:
    from zoneinfo import ZoneInfo
except ImportError:  # very old Python
    ZoneInfo = None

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

# ---------------------------------------------------------------------------
# New helpers (winter smog, live "now", impact explorer, routine, community)
# Every number shown here comes from the existing model or the forecast data.
# ---------------------------------------------------------------------------
# Alert levels are AirNest's own planning levels. 60 µg/m³ is the Indian
# 24-hour PM2.5 standard; the WHO 24-hour guideline is much lower (15 µg/m³).
SMOG_ALERT = 60.0
SEVERE_SMOG = 120.0

FUEL_LABELS = {
    "lpg": "Gas stove (LPG / natural gas)",
    "induction": "Induction / electric",
    "wood_chulha": "Wood or biomass stove",
    "none": "No indoor cooking",
}


def pretty(value: str) -> str:
    return value.replace("_", " ").capitalize()


def now_hour(location):
    """Current hour at the location, or None if its timezone is unknown."""
    tz = (location or {}).get("timezone")
    if not tz or ZoneInfo is None:
        return None
    try:
        return datetime.now(ZoneInfo(tz)).hour
    except Exception:
        return None


def hour_ranges(hours) -> str:
    hs = sorted(set(int(h) for h in hours))
    ranges = []
    for h in hs:
        if ranges and h == ranges[-1][1] + 1:
            ranges[-1][1] = h
        else:
            ranges.append([h, h])
    return ", ".join(f"{fmt_hour(a)} to {fmt_hour((b + 1) % 24)}" for a, b in ranges)


def safe_section(title: str, fn, *args):
    """A problem in one new section must never break the whole app."""
    try:
        fn(*args)
    except Exception:
        st.info(f"{title} is not available right now. The rest of your plan is above and below.")


def render_smog_alert(plan, outdoor):
    avg = float(plan["outdoor_mean"])
    if avg < SMOG_ALERT:
        return
    best = fmt_hour(plan["cleanest_start"])
    if avg >= SEVERE_SMOG:
        st.error(
            f"🚨 **Severe smog day.** Today's outdoor fine-particle (PM2.5) average is about "
            f"{avg:.0f} µg/m³ (modeled). Keep windows shut except in your best window around {best}, "
            "limit outdoor time, and follow the smog-day checklist below.")
    else:
        st.warning(
            f"⚠️ **Smog alert.** Today's outdoor fine-particle (PM2.5) average is about "
            f"{avg:.0f} µg/m³ (modeled), above AirNest's alert level of {SMOG_ALERT:.0f} µg/m³. "
            f"Your best time to open windows is around {best}.")
    with st.expander("Smog-day checklist", expanded=True):
        st.markdown(
            "- Keep windows and doors closed, and open them only in the green hours shown below.\n"
            "- Keep children's outdoor play and exercise for the cleanest hours, or move it indoors.\n"
            "- If you must go out on a severe day, a well-fitted N95 / FFP2 mask helps; cloth or loose masks do not filter fine particles well.\n"
            "- Avoid adding indoor smoke: incense, mosquito coils, burning wood, leaves or waste.\n"
            "- Clean with a damp cloth or wet mop instead of dry sweeping, which lifts dust back into the air.")


def render_right_now(location, outdoor):
    hour = now_hour(location)
    if hour is None or len(outdoor) != 24:
        return
    now_pm = float(outdoor[hour])
    upcoming = [float(v) for v in outdoor[hour + 1:hour + 7]]
    trend = "No more forecast hours today"
    if upcoming:
        nxt = sum(upcoming) / len(upcoming)
        if nxt < now_pm * 0.9:
            trend = "Getting cleaner over the next hours"
        elif nxt > now_pm * 1.1:
            trend = "Getting worse over the next hours"
        else:
            trend = "About the same over the next hours"
    st.subheader("Right now outdoors")
    c1, c2, c3 = st.columns(3)
    c1.metric(f"At {fmt_hour(hour)} (modeled)", band_name(now_pm))
    c2.metric("Fine particles (PM2.5)", f"{now_pm:.0f} µg/m³")
    c3.metric("Next few hours", trend)
    st.caption("Hourly modeled estimate for the current hour, not a street-level sensor reading.")


def run_variant(home_variant, outdoor, vent_hours, exhaust):
    try:
        return mean(simulate_day(home_variant, outdoor, set(vent_hours), exhaust_on_cook=exhaust))
    except Exception:
        return None


def render_impact_explorer(home, outdoor, plan, plan_avg, members, area_m2, ceiling_m, vent, fuel, device):
    st.subheader("Direct impact of your daily choices")
    st.caption("Each row changes ONE choice and re-runs AirNest's indoor model. "
               "Negative means a lower modeled indoor particle level than your current plan.")
    vent_hours = [int(h) for h in plan["vent_hours"]]
    rows = []

    def add(choice, why, avg):
        if avg is None or plan_avg <= 0:
            return
        change = (avg - plan_avg) / plan_avg * 100
        verdict = "Cleaner" if change <= -2 else ("Dirtier" if change >= 2 else "About the same")
        rows.append({"Choice": choice, "Modeled indoor PM2.5 (daily avg, µg/m³)": round(avg, 1),
                     "Change vs your plan": f"{change:+.0f}%", "Result": verdict,
                     "Why": why, "_sort": change})

    add("Keep windows shut all day",
        "Blocks outdoor smog but also traps indoor sources; the plan opens windows only when outdoor air is cleaner.",
        run_variant(home, outdoor, [], True))
    add("Cook without the exhaust fan",
        "The fan removes cooking particles at the source before they spread through the home.",
        run_variant(home, outdoor, vent_hours, False))
    for alt in COOKING_FUELS:
        if alt in (fuel, "none"):
            continue
        try:
            variant = Home("Custom layout", area_m2, ceiling_m, vent, alt, device, members)
        except ValidationError:
            continue
        add(f"Cook on: {FUEL_LABELS.get(alt, pretty(alt))}",
            "Flame and biomass stoves release particles indoors; induction burns no fuel in the room.",
            run_variant(variant, outdoor, vent_hours, True))
    for dev in DEVICES:
        if dev == device:
            continue
        try:
            variant = Home("Custom layout", area_m2, ceiling_m, vent, fuel, dev, members)
        except ValidationError:
            continue
        add(f"Air cleaner: {pretty(dev)}",
            "A working air cleaner removes particles from indoor air.",
            run_variant(variant, outdoor, vent_hours, True))

    if not rows:
        st.info("No comparison available for this home.")
        return
    rows.sort(key=lambda r: r["_sort"])
    best = [r for r in rows if r["Result"] == "Cleaner"][:3]
    if best:
        st.success("Biggest modeled improvements: " + "; ".join(
            f"{r['Choice']} ({r['Change vs your plan']})" for r in best))
    table = [{k: v for k, v in r.items() if k != "_sort"} for r in rows]
    try:
        st.dataframe(table, use_container_width=True, hide_index=True)
    except TypeError:
        st.dataframe(table, use_container_width=True)
    st.caption("Planning estimates from a simple one-zone model. They do not include cost, electricity use, "
               "carbon emissions or measured health outcomes.")


def render_routine(plan, outdoor, fuel):
    if len(outdoor) != 24:
        return
    st.subheader("Your low-emission daily routine")
    blocks = [("Morning", "6 AM to 12 PM", list(range(6, 12))),
              ("Afternoon", "12 PM to 5 PM", list(range(12, 17))),
              ("Evening", "5 PM to 9 PM", list(range(17, 21))),
              ("Night", "9 PM to 6 AM", [21, 22, 23, 0, 1, 2, 3, 4, 5])]
    means = {name: sum(float(outdoor[h]) for h in hrs) / len(hrs) for name, _, hrs in blocks}
    active = {n: means[n] for n in ("Morning", "Afternoon", "Evening")}
    cleanest = min(active, key=active.get)
    dirtiest = max(active, key=active.get)
    spread_ok = active[dirtiest] > active[cleanest] * 1.1
    vent_hours = [int(h) for h in plan["vent_hours"]]
    cols = st.columns(4)
    for col, (name, label, hrs) in zip(cols, blocks):
        lines = [f"**{name}**  \n{label}", f"Outdoor air: {band_name(means[name])}"]
        if name == cleanest and spread_ok:
            lines.append("🌿 Best block for walks, play and errands")
        elif name == dirtiest and spread_ok and means[name] >= SMOG_ALERT:
            lines.append("⛔ Keep outdoor time short")
        vh = [h for h in vent_hours if h in hrs]
        if vh:
            lines.append(f"🪟 Open windows: {hour_ranges(vh)}")
        elif name != "Night":
            lines.append("🪟 Keep windows closed")
        if name in ("Morning", "Evening"):
            if fuel == "induction":
                lines.append("🍳 Induction is the lowest-particle cooking choice; still run the exhaust fan.")
            elif fuel == "lpg":
                lines.append("🍳 Switch the exhaust fan on before lighting the stove and keep lids on pots.")
            elif fuel == "wood_chulha":
                lines.append("🍳 Run the exhaust fan, ventilate the kitchen, and keep children out of it while cooking.")
        col.markdown("  \n".join(lines))
    st.caption("Built from today's modeled hourly forecast and your home setup. General guidance, not medical advice.")


def render_alternatives(commute, heating, fuel):
    st.subheader("Sustainable alternatives for your lifestyle")
    items = []
    if commute == "Car":
        items.append(("Share rides or use metro / bus for some trips",
                      "Fewer vehicles on the road means less exhaust added to city air, especially in traffic hours."))
    elif commute == "Two-wheeler":
        items.append(("Combine errands into one trip and keep the vehicle well tuned",
                      "Fewer cold starts and well-tuned engines emit fewer particles."))
    elif commute == "Walk / cycle":
        items.append(("Keep walking or cycling, and plan it for the cleanest hours",
                      "Zero tailpipe emissions, and exercising in cleaner hours lowers what you breathe in."))
    else:
        items.append(("Keep using shared transport",
                      "Shared transport moves many people with far fewer vehicles."))
    if heating == "Wood / coal / biomass":
        items.append(("Replace indoor wood or coal burning with warm layers, blankets or electric heating",
                      "Burning fuel indoors releases fine particles right where you breathe."))
    elif heating == "Electric heater":
        items.append(("Layer clothing and seal drafts before turning the heater up",
                      "Less energy used means fewer upstream emissions."))
    if fuel in ("lpg", "wood_chulha"):
        items.append(("Move toward induction or electric cooking if you can",
                      "No flame or smoke in the kitchen; see the modeled difference in the impact table above."))
    items.append(("Never burn waste or dry leaves; use municipal collection or compost",
                  "Open burning is a large local source of smoke and toxic fumes."))
    for title, why in items:
        st.markdown(f"**{title}**  \n{why}")


def render_community(plan, location_name, language):
    st.subheader("Community actions")
    st.markdown(
        "- **Family:** agree on one cleaner-air rule this week, like cooking with the exhaust fan on.\n"
        "- **Neighbourhood or society:** organise a carpool day, ask neighbours not to burn waste, and check on elderly neighbours on smoggy days.\n"
        "- **School:** keep outdoor play and sports for the cleanest hours of the day.\n"
        "- **Workplace:** offer flexible hours or work-from-home on severe smog days and encourage shared commuting.")
    band = plan["outdoor_band"]
    best = fmt_hour(plan["cleanest_start"])
    messages = {
        "English": (f"🌫️ {location_name}: outdoor air is {band} today (modeled estimate). "
                    f"Best time to open windows: {best}. Let's help each other: share rides or use public transport, "
                    "don't burn waste or wood, check on elderly neighbours, and keep kids' outdoor play for the cleanest hours. #AirNest"),
        "Hinglish": (f"🌫️ Aaj {location_name} mein bahar ki hawa {band} hai (model estimate). "
                     f"Khidki kholne ka sabse achha samay: {best}. Chaliye milkar kuch aasaan kadam uthayein: "
                     "carpool ya public transport, kachra ya lakdi na jalayein, buzurg padosiyon ka haal poochein, "
                     "aur bachon ka bahar khelna sabse saaf ghanton mein rakhein. #AirNest"),
        "Hindi": (f"🌫️ आज {location_name} में बाहर की हवा {band} है (मॉडल अनुमान)। "
                  f"खिड़की खोलने का सबसे अच्छा समय: {best}। आइए मिलकर कदम उठाएँ: कारपूल या सार्वजनिक परिवहन, "
                  "कचरा या लकड़ी न जलाएँ, बुज़ुर्ग पड़ोसियों का हाल पूछें, और बच्चों का बाहर खेलना सबसे साफ़ घंटों में रखें। #AirNest"),
    }
    st.markdown("**Share with your neighbours or family group:**")
    st.code(messages.get(language, messages["English"]), language=None)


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
                        format_func=lambda v: FUEL_LABELS[v])
with device_col:
    device = st.selectbox("Air cleaner you own", DEVICES,
                          format_func=lambda v: v.replace("_", " ").capitalize())
with language_col:
    language = st.selectbox("Advice language", ["English", "Hindi", "Hinglish"])

commute_col, heating_col = st.columns(2)
with commute_col:
    commute = st.selectbox("How do you usually travel?",
                           ["Walk / cycle", "Two-wheeler", "Car", "Bus / metro / shared"])
with heating_col:
    heating = st.selectbox("Winter heating at home",
                           ["None", "Electric heater", "Wood / coal / biomass"])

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
    members = [Member(n, k) for n, k in people]
    try:
        home = Home("Custom layout", area_m2, ceiling_m, vent, fuel, device, members)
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
    safe_section("The smog alert", render_smog_alert, plan, outdoor)
    st.markdown(f"### {words['summary']}")
    st.caption(f"Explanation: {explanation_source}")
    room_summary = ", ".join(
        f"{name}: {size / (0.092903 if area_unit == 'ft²' else 1.0):.0f} {area_unit}"
        for name, size in room_areas
    )
    st.caption(f"Home setup: {structure}; {room_summary}.")

    safe_section("The live outdoor card", render_right_now, location, outdoor)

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

    safe_section("The impact explorer", render_impact_explorer, home, outdoor, plan, plan_avg,
                 members, area_m2, ceiling_m, vent, fuel, device)

    st.subheader("The day, hour by hour")
    st.altair_chart(day_chart(outdoor, plan["indoor_baseline"], plan["indoor_plan"],
                              plan["vent_hours"]), use_container_width=True)
    st.caption("The green band marks the hours when opening a window helps.")

    safe_section("The daily routine", render_routine, plan, outdoor, fuel)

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

    safe_section("Sustainable alternatives", render_alternatives, commute, heating, fuel)
    safe_section("Community actions", render_community, plan, location_name, language)
else:
    st.info("Choose a location, describe your home, add the people who live there, then press Make my plan.")

st.divider()
st.caption("Indoor values come from a simple one-zone model with planning-grade assumptions. "
           "Outdoor data is modelled (Open-Meteo), not street-level. This is not medical advice: "
           "people with asthma, COPD, or pregnancy should follow their doctor's plan.")
