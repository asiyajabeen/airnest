# AirNest: clean-air plans for homes worldwide

AirNest helps people in compact homes understand indoor particle pollution. Search for a
city or postal code worldwide, describe the home's structure and room sizes, and get a
local outdoor-air forecast with practical actions for different budgets.

## How it works
```
Open-Meteo hourly PM2.5 --> core/indoor_model (mass balance) --> core/plan + risk
                                   ^ tested Python                    |
                                                                      v
                              llm/explain (Gemini, JSON only) --> Streamlit UI
```
- **Numbers come from code, never from the LLM.** `airnest/core` is pure, typed and unit-tested.
- **Gemini only explains.** The prompt forbids invented statistics; replies are validated
  against a JSON schema; without an API key a deterministic template is used.
- **Location:** users can search a city or postal code, or choose to share their current
  browser location. The forecast uses the selected coordinates and local time zone.
- **Choice impact:** for homes using a gas or biomass stove, users can compare the
  modeled indoor PM2.5 estimate with the same plan using induction. This is a planning
  estimate for indoor particles; it does not calculate electricity use, carbon emissions,
  cost, or measured health outcomes.
- If live air-quality data is unavailable, the app asks the user to try again instead of
  showing a sample forecast from another place.

## Model
Single shared-air zone: selected room areas are combined into one home volume;
`dC/dt = ACH*P*Cout + S/V - (ACH + k + CADR/V)*C`
(P=0.7 penetration, k=0.2/h deposition). Solved exactly per hour.
Constants and sources are in `airnest/core/constants.py`.

## Run
```
python -m pip install -r requirements.txt
python -m streamlit run app.py
python -m unittest discover -s tests -t .
```

The Gemini API key is optional. Without it, AirNest uses built-in explanations.
For Streamlit Community Cloud, choose `app.py` as the main file. If using Gemini,
add `GEMINI_API_KEY` in the app's Secrets settings; never commit a real key.

## Limitations
- Outdoor data is modelled (Open-Meteo), not street-level sensors.
- Room layouts help estimate total home size; rooms are not simulated separately yet.
- Forecast coverage and resolution vary by region.
- Emission and CADR values are planning estimates; indoor results are not measurements.
- Not medical advice. People with asthma, COPD or pregnancy should follow their doctor.

## Roadmap
GRAP stage mode, Hinglish voice questions, what-if slider, symptom diary, CPCB/OpenAQ cross-check.
