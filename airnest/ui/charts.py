"""Altair chart for the day view. Imported only by the Streamlit app."""
from __future__ import annotations

from typing import Sequence

import altair as alt
import pandas as pd

SERIES = ["Outdoor", "Indoor, usual day", "Indoor, AirNest plan"]
COLORS = ["#5A6C73", "#E8A33D", "#178F83"]


def day_chart(outdoor: Sequence[float], baseline: Sequence[float],
              plan: Sequence[float], vent_hours: Sequence[int]) -> alt.LayerChart:
    rows = []
    for h in range(24):
        rows.append({"hour": h, "series": SERIES[0], "pm25": outdoor[h]})
        rows.append({"hour": h, "series": SERIES[1], "pm25": baseline[h]})
        rows.append({"hour": h, "series": SERIES[2], "pm25": plan[h]})
    df = pd.DataFrame(rows)

    lines = (
        alt.Chart(df)
        .mark_line(strokeWidth=3, interpolate="monotone")
        .encode(
            x=alt.X("hour:Q", title=None,
                    axis=alt.Axis(values=list(range(0, 24, 3)),
                                  labelExpr="datum.value + ':00'", grid=False)),
            y=alt.Y("pm25:Q", title="Fine-particle level (higher means more pollution)"),
            color=alt.Color("series:N", sort=SERIES,
                            scale=alt.Scale(domain=SERIES, range=COLORS),
                            legend=alt.Legend(orient="bottom", title=None)),
        )
    )
    layers = [lines]
    if vent_hours:
        shade = pd.DataFrame({"start": list(vent_hours),
                              "end": [h + 1 for h in vent_hours]})
        layers.insert(0, alt.Chart(shade).mark_rect(opacity=0.16, color="#178F83")
                      .encode(x="start:Q", x2="end:Q"))
    return alt.layer(*layers).properties(height=300)
