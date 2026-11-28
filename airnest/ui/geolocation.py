"""Small Streamlit component for an explicit browser geolocation request."""
import streamlit as st


current_location_button = st.components.v2.component(
    name="airnest_current_location_button",
    html="""
      <button id="airnest-location-button" type="button">Use my current location</button>
      <p id="airnest-location-status" role="status"></p>
    """,
    css="""
      #airnest-location-button {
        border: 1px solid var(--st-primary-color);
        border-radius: 0.5rem;
        background: var(--st-primary-color);
        color: white;
        padding: 0.55rem 0.9rem;
        font: inherit;
        cursor: pointer;
      }
      #airnest-location-button:disabled { opacity: 0.65; cursor: wait; }
      #airnest-location-status { margin: 0.35rem 0 0; color: var(--st-text-color); font: inherit; }
    """,
    js="""
      export default function ({ parentElement, setTriggerValue }) {
        const button = parentElement.querySelector("#airnest-location-button");
        const status = parentElement.querySelector("#airnest-location-status");
        button.onclick = () => {
          if (!navigator.geolocation) {
            setTriggerValue("location_error", "This browser does not provide location access.");
            return;
          }
          button.disabled = true;
          status.textContent = "Waiting for your permission and location…";
          navigator.geolocation.getCurrentPosition(
            (position) => {
              setTriggerValue("location", {
                name: "Current location",
                admin1: "",
                country: "",
                latitude: position.coords.latitude,
                longitude: position.coords.longitude,
                timezone: "auto"
              });
              button.disabled = false;
              status.textContent = "Location ready. Continue to Make my plan.";
            },
            (error) => {
              setTriggerValue("location_error", error.message || "Location permission was not granted.");
              button.disabled = false;
              status.textContent = "Location unavailable. Search for a city or postal code instead.";
            },
            { enableHighAccuracy: false, timeout: 12000, maximumAge: 300000 }
          );
        };
      }
    """,
)
