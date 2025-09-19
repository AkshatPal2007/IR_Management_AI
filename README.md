# Rail Overtake Planner (Prototype)

Interactive tool to help a line controller decide where to hold a low-priority train so a high-priority train (e.g., Shatabdi) can pass with minimal delays.

It computes free-run schedules for both trains, checks if/where the high-priority train would catch the low-priority train, and then chooses a feasible loop station to hold the low train. It aims for zero delay to the high train and minimal delay to the low train.

## Features
- Editable corridor with stations, kms, and loop availability (`data_corridor.json`)
- Input controls for start times, start stations, speeds, safety headway
- Optimization to select hold station before the catch-up point
- Visual time–distance diagram (Plotly) + schedule tables
- Free-run vs optimized comparison

## How to run (Windows PowerShell)

From the `gemini` folder:

```powershell
# Optional but recommended: Create a virtual environment
python -m venv .venv
. .venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Launch the UI
streamlit run app.py
```

Then open the URL shown in the terminal (usually http://localhost:8501).

## Customize the corridor
Edit `data_corridor.json`. Each station needs code, name, km, and whether it has a loop (true/false). Distances are cumulative from origin.

## Notes and assumptions
- Speeds are treated as constant between stations; no acceleration/braking modeled.
- Dwell times are zero except when the low train is explicitly held for a pass.
- Headway is the minimum time difference required at the pass station to keep the high train unimpeded.
- The prototype optimizes a single overtake between two trains in one direction of a corridor.

## Next steps
- Add multiple trains and directions, track occupancy and block lengths.
- Variable segment speeds, sectional running times, and dwell times.
- Enforce headway across consecutive blocks, not just at the pass station.
- Export decisions as controller directives (hold/clear times).
