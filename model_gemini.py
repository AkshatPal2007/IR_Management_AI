import time

# --- 1. SETUP: Define the Railway Section and Stations ---
# Distances are in kilometers from the starting point (Ghaziabad)
STATIONS = {
    "Ghaziabad (GZB)": {"distance": 0, "has_loop_line": True},
    "Chipyana Buzurg (CYZ)": {"distance": 12, "has_loop_line": True},
    "Aligarh (ALJN)": {"distance": 106, "has_loop_line": True}
}

# Train speeds in km/h, converted to km/s for simulation
SHATABDI_SPEED_KMPH = 130
XYZ_TRAIN_SPEED_KMPH = 70

SHATABDI_SPEED_KMPS = SHATABDI_SPEED_KMPH / 3600
XYZ_TRAIN_SPEED_KMPS = XYZ_TRAIN_SPEED_KMPH / 3600

# --- 2. TRAIN CLASS DEFINITION ---
class Train:
    def __init__(self, name, speed_kmps, start_time_seconds):
        self.name = name
        self.speed = speed_kmps
        self.location_km = 0.0
        self.start_time = start_time_seconds
        self.status = "Scheduled" # Can be "Running", "Halted", "Finished"
        self.total_delay_seconds = 0

    def update_position(self, current_time_seconds):
        if self.status == "Running" and current_time_seconds >= self.start_time:
            self.location_km += self.speed

    def __repr__(self):
        return f"{self.name} at {self.location_km:.2f} km | Status: {self.status} | Delay: {self.total_delay_seconds / 60:.1f} mins"

# --- 3. SIMULATION ENGINE ---
def run_simulation(shatabdi, xyz_train, overtake_strategy):
    """
    Runs the simulation for a given overtake strategy.
    Strategy can be 'GHAZIABAD_HALT' or 'CHIPYANA_OVERTAKE'.
    """
    current_time = 28200 # Start time at 7:50 AM (in seconds from midnight)
    end_time = 32400 # End time at 9:00 AM

    while current_time < end_time:
        # Update train statuses based on time
        if current_time >= shatabdi.start_time and shatabdi.status == "Scheduled":
            shatabdi.status = "Running"
        if current_time >= xyz_train.start_time and xyz_train.status == "Scheduled":
            xyz_train.status = "Running"

        # --- AI DECISION LOGIC BASED ON STRATEGY ---
        if overtake_strategy == 'GHAZIABAD_HALT':
            # Traditional method: Hold XYZ at Ghaziabad
            if xyz_train.location_km == STATIONS["Ghaziabad (GZB)"]["distance"] and xyz_train.status == "Running":
                 # Check if Shatabdi is approaching
                if shatabdi.start_time - current_time < 900: # If Shatabdi departs in next 15 mins
                    xyz_train.status = "Halted"

        elif overtake_strategy == 'CHIPYANA_OVERTAKE':
            # AI method: Let XYZ proceed to Chipyana and halt there
            cyz_dist = STATIONS["Chipyana Buzurg (CYZ)"]["distance"]
            if abs(xyz_train.location_km - cyz_dist) < 0.1 and xyz_train.status == "Running":
                xyz_train.status = "Halted" # Halt at Chipyana loop line
        
        # Overtake Logic: Check if Shatabdi has passed XYZ train
        if xyz_train.status == "Halted":
            if shatabdi.location_km > xyz_train.location_km + 2: # +2km for safety buffer
                xyz_train.status = "Running" # Resume journey after being overtaken
            else:
                xyz_train.total_delay_seconds += 1 # Increment delay while halted

        # Update positions
        shatabdi.update_position(current_time)
        xyz_train.update_position(current_time)

        # Check if trains reached destination
        if shatabdi.location_km >= STATIONS["Aligarh (ALJN)"]["distance"]:
            shatabdi.status = "Finished"
        if xyz_train.location_km >= STATIONS["Aligarh (ALJN)"]["distance"]:
            xyz_train.status = "Finished"

        # Break loop if both trains are finished
        if shatabdi.status == "Finished" and xyz_train.status == "Finished":
            break
            
        current_time += 1 # Advance time by 1 second

    return xyz_train.total_delay_seconds


# --- 4. MAIN EXECUTION: Run and Compare Scenarios ---
if __name__ == "__main__":
    print("--- Railway Overtake AI Simulation ---")

    # Scenario A: Traditional Method (Halt at Ghaziabad)
    print("\n--- Running Scenario A: Traditional Halt at Ghaziabad ---")
    shatabdi_A = Train("Shatabdi", SHATABDI_SPEED_KMPS, 28800) # 8:00 AM start
    xyz_train_A = Train("Train XYZ", XYZ_TRAIN_SPEED_KMPS, 28200) # 7:50 AM start
    delay_A = run_simulation(shatabdi_A, xyz_train_A, 'GHAZIABAD_HALT')
    print(f"\nFinal Result for Scenario A:")
    print(f"Shatabdi -> {shatabdi_A}")
    print(f"Train XYZ -> {xyz_train_A}")
    print("----------------------------------------------------------")

    # Scenario B: AI Optimized Method (Overtake at Chipyana Buzurg)
    print("\n--- Running Scenario B: AI Optimized Overtake at Chipyana ---")
    shatabdi_B = Train("Shatabdi", SHATABDI_SPEED_KMPS, 28800) # 8:00 AM start
    xyz_train_B = Train("Train XYZ", XYZ_TRAIN_SPEED_KMPS, 28200) # 7:50 AM start
    delay_B = run_simulation(shatabdi_B, xyz_train_B, 'CHIPYANA_OVERTAKE')
    print(f"\nFinal Result for Scenario B:")
    print(f"Shatabdi -> {shatabdi_B}")
    print(f"Train XYZ -> {xyz_train_B}")
    print("----------------------------------------------------------")

    # Final Comparison
    print("\n--- COMPARISON & RECOMMENDATION ---")
    print(f"Traditional Method Delay: {delay_A / 60:.2f} minutes")
    print(f"AI Optimized Method Delay: {delay_B / 60:.2f} minutes")
    
    if delay_B < delay_A:
        time_saved = (delay_A - delay_B) / 60
        print(f"\n✅ AI RECOMMENDATION: Use 'CHIPYANA_OVERTAKE'.")
        print(f"This saves approximately {time_saved:.2f} minutes of delay for Train XYZ.")
    else:
        print("\nRECOMMENDATION: Use 'GHAZIABAD_HALT'.")