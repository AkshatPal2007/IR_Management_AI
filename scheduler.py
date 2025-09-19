from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict, Any
import math
from datetime import datetime, timedelta


# -------------------- Data Models --------------------


@dataclass
class Station:
    code: str
    name: str
    km: float  # cumulative from origin
    has_loop: bool = True


@dataclass
class Corridor:
    name: str
    stations: List[Station]

    def station_index(self, code_or_name: str) -> int:
        for i, s in enumerate(self.stations):
            if s.code.lower() == code_or_name.lower() or s.name.lower() == code_or_name.lower():
                return i
        raise ValueError(f"Station not found: {code_or_name}")


@dataclass
class Train:
    name: str
    priority: str  # "high" or "low"
    speed_kmph: float
    start_station_index: int
    start_time_min: int  # minutes since midnight


@dataclass
class ScheduleEntry:
    station_index: int
    station_code: str
    station_name: str
    arrival_min: float
    departure_min: float


@dataclass
class TrainSchedule:
    train: Train
    entries: List[ScheduleEntry]

    def arrival_at(self, station_index: int) -> float:
        for e in self.entries:
            if e.station_index == station_index:
                return e.arrival_min
        raise ValueError("Station index not in schedule")

    def departure_at(self, station_index: int) -> float:
        for e in self.entries:
            if e.station_index == station_index:
                return e.departure_min
        raise ValueError("Station index not in schedule")


@dataclass
class OvertakePlan:
    hold_station_index: Optional[int]  # None if no hold needed
    feasible: bool
    low_delay_min: float
    high_delay_min: float
    schedule_high: TrainSchedule
    schedule_low: TrainSchedule
    reason: str = ""


# -------------------- Time helpers --------------------


def hhmm_to_min(hhmm: str) -> int:
    hh, mm = hhmm.split(":")
    return int(hh) * 60 + int(mm)


def min_to_str(m: float) -> str:
    if m is None or math.isinf(m):
        return "--:--"
    m = max(0, int(round(m)))
    h = (m // 60) % 24
    mm = m % 60
    return f"{h:02d}:{mm:02d}"


# -------------------- Core computations --------------------


def travel_time_min(km_delta: float, speed_kmph: float) -> float:
    if speed_kmph <= 0:
        return math.inf
    return 60.0 * km_delta / speed_kmph


def free_run_schedule(corridor: Corridor, train: Train) -> TrainSchedule:
    entries: List[ScheduleEntry] = []
    sidx = train.start_station_index
    start_km = corridor.stations[sidx].km
    t = float(train.start_time_min)
    # Arrival at start station equals start time; no dwell assumed
    entries.append(
        ScheduleEntry(
            station_index=sidx,
            station_code=corridor.stations[sidx].code,
            station_name=corridor.stations[sidx].name,
            arrival_min=t,
            departure_min=t,
        )
    )
    # Move forward through stations
    for i in range(sidx + 1, len(corridor.stations)):
        km_delta = corridor.stations[i].km - corridor.stations[i - 1].km
        t += travel_time_min(km_delta, train.speed_kmph)
        entries.append(
            ScheduleEntry(
                station_index=i,
                station_code=corridor.stations[i].code,
                station_name=corridor.stations[i].name,
                arrival_min=t,
                departure_min=t,  # no dwell
            )
        )
    return TrainSchedule(train=train, entries=entries)


def catch_up_time_min(
    corridor: Corridor,
    high: Train,
    low: Train,
) -> Optional[Tuple[float, float]]:
    """
    Compute catch-up time and km position if both run free without any holds.
    Returns (t_catch_min, x_km) or None if no catch-up on the corridor.
    Assumes both trains move forward with constant speeds from their start stations.
    """
    vh = high.speed_kmph
    vl = low.speed_kmph
    if vh <= vl:
        return None

    th = float(high.start_time_min)
    tl = float(low.start_time_min)
    xh0 = corridor.stations[high.start_station_index].km
    xl0 = corridor.stations[low.start_station_index].km

    # For t < each train's start, position is fixed at start. Consider t >= max(th, tl)
    t0 = max(th, tl)
    xh_t0 = xh0 + max(0.0, (t0 - th)) * vh / 60.0
    xl_t0 = xl0 + max(0.0, (t0 - tl)) * vl / 60.0
    dx = xl_t0 - xh_t0
    if dx <= 0:
        # High is already ahead or at same position at t0 -> no catch-up needed
        return None
    rel_v = (vh - vl) / 60.0  # km per min
    t_rel = dx / rel_v  # minutes after t0
    t_catch = t0 + t_rel
    x_catch = xh_t0 + (vh / 60.0) * t_rel

    # If catch occurs beyond corridor end, ignore
    x_end = corridor.stations[-1].km
    if x_catch >= x_end:
        return None
    return (t_catch, x_catch)


def station_index_by_km(corridor: Corridor, km_pos: float) -> int:
    # Returns index of the first station with km >= km_pos
    for i, s in enumerate(corridor.stations):
        if s.km >= km_pos:
            return i
    return len(corridor.stations) - 1


def simulate_hold_and_pass(
    corridor: Corridor,
    high: Train,
    low: Train,
    hold_station_index: int,
    headway_min: float = 5.0,
    pass_clear_min: float = 0.0,
) -> Tuple[bool, TrainSchedule, TrainSchedule, float, float, str]:
    """
    Simulate holding the low-priority train at a loop station to allow the high-priority train to pass.
    Returns: (feasible, schedule_high, schedule_low, high_delay_min, low_delay_min, reason)
    """
    # Free-run schedules
    sch_h_free = free_run_schedule(corridor, high)
    sch_l_free = free_run_schedule(corridor, low)

    # Arrival times at hold station under free-run
    try:
        tL_arr = sch_l_free.arrival_at(hold_station_index)
        tH_arr = sch_h_free.arrival_at(hold_station_index)
    except ValueError:
        return False, sch_h_free, sch_l_free, 0.0, math.inf, "Hold station not on both paths"

    # Preconditions: station must have loop and low must arrive before high by at least headway
    hold_station = corridor.stations[hold_station_index]
    if not hold_station.has_loop:
        return False, sch_h_free, sch_l_free, 0.0, math.inf, "Selected station has no loop"

    if tL_arr > tH_arr - headway_min:
        return (
            False,
            sch_h_free,
            sch_l_free,
            0.0,
            math.inf,
            "Low train arrives too late to clear for pass (violates headway)",
        )

    # Ensure high is never impeded before hold station
    # This is ensured by the above condition for the station; also check earlier segments
    # Compute catch-up without hold and ensure it doesn't happen before station
    catch = catch_up_time_min(corridor, high, low)
    if catch is not None:
        t_catch, x_catch = catch
        if x_catch < hold_station.km - 1e-6:
            return False, sch_h_free, sch_l_free, 0.0, math.inf, "Catch-up occurs before hold station"

    # Build adjusted schedules: up to hold station same as free-run
    # High train: identical to free-run (no delay) up to and beyond hold station
    sch_h = sch_h_free

    # Low train: hold at station until after high passes + headway
    tH_pass_dep = sch_h_free.departure_at(hold_station_index)  # high passes time at station
    tL_dep_new = max(tL_arr, tH_pass_dep + pass_clear_min + headway_min)

    # Recompute low schedule beyond the hold station with delayed departure
    new_entries: List[ScheduleEntry] = []
    for e in sch_l_free.entries:
        if e.station_index < hold_station_index:
            new_entries.append(e)
        elif e.station_index == hold_station_index:
            new_entries.append(
                ScheduleEntry(
                    station_index=e.station_index,
                    station_code=e.station_code,
                    station_name=e.station_name,
                    arrival_min=tL_arr,
                    departure_min=tL_dep_new,
                )
            )
            t_cursor = tL_dep_new
            prev_km = corridor.stations[hold_station_index].km
        else:
            # Travel from previous station to this station
            km_prev = prev_km
            km_here = corridor.stations[e.station_index].km
            seg_time = travel_time_min(km_here - km_prev, low.speed_kmph)
            t_cursor += seg_time
            new_entries.append(
                ScheduleEntry(
                    station_index=e.station_index,
                    station_code=e.station_code,
                    station_name=e.station_name,
                    arrival_min=t_cursor,
                    departure_min=t_cursor,
                )
            )
            prev_km = km_here

    sch_l = TrainSchedule(train=low, entries=new_entries)

    # Delays
    high_delay = sch_h.entries[-1].arrival_min - sch_h_free.entries[-1].arrival_min
    low_delay = sch_l.entries[-1].arrival_min - sch_l_free.entries[-1].arrival_min
    return True, sch_h, sch_l, high_delay, low_delay, "OK"


def optimize_overtake(
    corridor: Corridor,
    high: Train,
    low: Train,
    headway_min: float = 5.0,
    pass_clear_min: float = 0.0,
) -> OvertakePlan:
    # If no catch-up, no hold needed
    sch_h_free = free_run_schedule(corridor, high)
    sch_l_free = free_run_schedule(corridor, low)

    catch = catch_up_time_min(corridor, high, low)
    if catch is None:
        return OvertakePlan(
            hold_station_index=None,
            feasible=True,
            low_delay_min=0.0,
            high_delay_min=0.0,
            schedule_high=sch_h_free,
            schedule_low=sch_l_free,
            reason="High does not catch low; no hold required",
        )

    # Candidate stations: loop stations between low's start and catch-up location (inclusive)
    _, x_catch = catch
    s_start = low.start_station_index
    s_end = station_index_by_km(corridor, x_catch)
    candidates = [
        i
        for i in range(s_start, s_end + 1)
        if corridor.stations[i].has_loop
    ]

    best: Optional[Tuple[int, float, TrainSchedule, TrainSchedule]] = None
    best_reason = ""
    for i in candidates:
        feasible, sch_h, sch_l, dh, dl, reason = simulate_hold_and_pass(
            corridor, high, low, i, headway_min=headway_min, pass_clear_min=pass_clear_min
        )
        if not feasible:
            best_reason = reason  # keep last infeasible reason for info
            continue
        # Prefer zero high delay; among those, minimize low delay
        if dh <= 1e-6:
            if best is None or dl < best[1]:
                best = (i, dl, sch_h, sch_l)
    if best is None:
        return OvertakePlan(
            hold_station_index=None,
            feasible=False,
            low_delay_min=math.inf,
            high_delay_min=0.0,
            schedule_high=sch_h_free,
            schedule_low=sch_l_free,
            reason=f"No feasible hold before catch-up. Last reason: {best_reason}",
        )
    i, dl, sch_h, sch_l = best
    return OvertakePlan(
        hold_station_index=i,
        feasible=True,
        low_delay_min=dl,
        high_delay_min=0.0,
        schedule_high=sch_h,
        schedule_low=sch_l,
        reason="Optimal hold computed",
    )


def build_corridor_from_dict(name: str, data: Dict[str, Any]) -> Corridor:
    sts = [
        Station(code=s["code"], name=s["name"], km=float(s["km"]), has_loop=bool(s.get("has_loop", True)))
        for s in data["stations"]
    ]
    return Corridor(name=name, stations=sts)


def schedule_to_segments(schedule: TrainSchedule) -> List[Dict[str, Any]]:
    """
    Convert schedule to time-distance segments for plotting (line segments between stations).
    Each segment: {"t0": minutes, "t1": minutes, "x0": km, "x1": km, "label": station_to_station}
    Includes flat segments for holds when departure > arrival.
    """
    segs: List[Dict[str, Any]] = []
    stns = schedule.entries
    # Include potential hold at a station (flat segment)
    for idx, e in enumerate(stns):
        if e.departure_min - e.arrival_min > 1e-6:
            km = e.station_index  # we'll convert to real km below
    # Moving segments
    for i in range(1, len(stns)):
        prev = stns[i - 1]
        cur = stns[i]
        x0 = schedule_corridor_km(schedule, prev.station_index)
        x1 = schedule_corridor_km(schedule, cur.station_index)
        t0 = prev.departure_min
        t1 = cur.arrival_min
        segs.append({
            "t0": t0, "t1": t1, "x0": x0, "x1": x1,
            "label": f"{prev.station_code}->{cur.station_code}",
        })
        # Flat hold at current station if any
        if cur.departure_min - cur.arrival_min > 1e-6:
            segs.append({
                "t0": cur.arrival_min, "t1": cur.departure_min, "x0": x1, "x1": x1,
                "label": f"Hold @ {cur.station_code}",
            })
    return segs


def schedule_corridor_km(schedule: TrainSchedule, station_index: int) -> float:
    # Assume schedule.train belongs to a known corridor; derive km by station index ordering
    # Since TrainSchedule doesn't carry corridor, the caller should ensure consistent mapping when plotting
    # We'll store km in a side map when plotting; here, return index as placeholder (not used directly)
    return float(station_index)

