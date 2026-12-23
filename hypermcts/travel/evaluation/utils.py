import re
import csv
from datetime import datetime, time
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional


def extract_from_to(text: str) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(text, str):
        return None, None
    m = re.search(r"from\s+(.+?)\s+to\s+([^,]+)(?=[,\s]|$)", text)
    return (m.group(1).strip(), m.group(2).strip()) if m else (None, None)


def normalize_city(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    return re.sub(r"[（(].*?[)）]", "", text).strip()


def parse_lonlat_string(text: Optional[str]) -> Tuple[Optional[float], Optional[float]]:
    if not text or not isinstance(text, str):
        return None, None
    m = re.match(r"\s*([\-0-9\.]+)\s*,\s*([\-0-9\.]+)\s*$", text)
    if not m:
        return None, None
    try:
        lat = float(m.group(1))
        lon = float(m.group(2))
        return lat, lon
    except Exception:
        return None, None


def parse_time_hhmm(t: Optional[str]) -> Optional[time]:
    if not t or not isinstance(t, str):
        return None
    t = t.strip()
    if t == "24:00":
        return time(23, 59)
    try:
        dt = datetime.strptime(t, "%H:%M")
        return time(dt.hour, dt.minute)
    except Exception:
        return None


def parse_time_slot(slot: Optional[str]) -> Tuple[Optional[time], Optional[time]]:
    if not slot or not isinstance(slot, str):
        return None, None
    m = re.match(r"\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*", slot)
    if not m:
        return None, None
    start = parse_time_hhmm(m.group(1))
    end = parse_time_hhmm(m.group(2))
    return start, end


def is_within_business_hours(slot_start: time, slot_end: time, open_t: time, close_t: time) -> bool:
    slot_crosses_midnight = slot_end < slot_start
    if open_t <= close_t:
        if slot_crosses_midnight:
            return False
        return (slot_start >= open_t) and (slot_end <= close_t)
    if slot_crosses_midnight:
        return (slot_start >= open_t) and (slot_end <= close_t)
    in_night = (slot_start >= open_t) and (slot_end >= open_t)
    in_morning = (slot_start <= close_t) and (slot_end <= close_t)
    return in_night or in_morning


def slot_to_minutes(slot: Optional[str]) -> Tuple[Optional[int], Optional[int]]:
    start_t, end_t = parse_time_slot(slot)
    if not start_t or not end_t:
        return None, None
    start_m = start_t.hour * 60 + start_t.minute
    end_m = end_t.hour * 60 + end_t.minute
    if end_m < start_m:
        end_m += 24 * 60
    return start_m, end_m


def load_restaurant_index(csv_path: str) -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    path_obj = Path(csv_path)
    if not path_obj.exists():
        return {}
    try:
        with open(csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = (row.get("restaurant_name") or "").strip()
                if not name:
                    continue
                index[name] = {
                    "price_per_person": row.get("price_per_person"),
                    "opening_time": row.get("opening_time"),
                    "closing_time": row.get("closing_time"),
                }
    except Exception:
        return {}
    return index


def load_hotel_index(csv_path: str) -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    path_obj = Path(csv_path)
    if not path_obj.exists():
        return {}
    try:
        with open(csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = (row.get("name") or "").strip()
                if not name:
                    continue
                index[name] = {
                    "price_per_night": row.get("price"),
                    "city": row.get("city"),
                }
    except Exception:
        return {}
    return index


def load_attraction_index(csv_path: str) -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    path_obj = Path(csv_path)
    if not path_obj.exists():
        return {}
    try:
        with open(csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = (row.get("attraction_name") or "").strip()
                if not name:
                    continue
                index[name] = {
                    "opening_time": row.get("opening_time"),
                    "closing_time": row.get("closing_time"),
                    "min_visit_hours": row.get("min_visit_hours"),
                    "max_visit_hours": row.get("max_visit_hours"),
                    "ticket_price": row.get("ticket_price"),
                    "latitude": row.get("latitude"),
                    "longitude": row.get("longitude"),
                    "closing_dates": row.get("closing_dates"),
                }
    except Exception:
        return {}
    return index


def load_locations_index(csv_path: str) -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    path_obj = Path(csv_path)
    if not path_obj.exists():
        return {}
    try:
        with open(csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = (row.get("poi_name") or "").strip()
                if not name:
                    continue
                index[name] = {
                    "latitude": (row.get("latitude") or "").strip(),
                    "longitude": (row.get("longitude") or "").strip(),
                    "poi_type": (row.get("poi_type") or "").strip(),
                }
    except Exception:
        return {}
    return index


def load_flights_index(csv_path: str) -> Dict[str, List[Dict[str, Any]]]:
    index: Dict[str, List[Dict[str, Any]]] = {}
    path_obj = Path(csv_path)
    if not path_obj.exists():
        return {}
    try:
        with open(csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                flight_no = (row.get("flight_no") or "").strip()
                if not flight_no:
                    continue
                record = {
                    "origin_city": (row.get("origin_city") or "").strip(),
                    "destination_city": (row.get("destination_city") or "").strip(),
                    "dep_station_name": (row.get("dep_station_name") or "").strip(),
                    "arr_station_name": (row.get("arr_station_name") or "").strip(),
                    "dep_datetime": (row.get("dep_datetime") or "").strip(),
                    "arr_datetime": (row.get("arr_datetime") or "").strip(),
                    "price": row.get("price"),
                    "airline": (row.get("airline") or "").strip(),
                    "segment_index": row.get("segment_index"),
                    "route_index": row.get("route_index"),
                }
                if flight_no not in index:
                    index[flight_no] = []
                index[flight_no].append(record)
    except Exception:
        return {}
    return index


def load_trains_index(csv_path: str) -> Dict[str, List[Dict[str, Any]]]:
    index: Dict[str, List[Dict[str, Any]]] = {}
    path_obj = Path(csv_path)
    if not path_obj.exists():
        return {}
    try:
        with open(csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                train_no = (row.get("train_no") or "").strip()
                if not train_no:
                    continue
                record = {
                    "origin_city": (row.get("origin_city") or "").strip(),
                    "destination_city": (row.get("destination_city") or "").strip(),
                    "dep_station_name": (row.get("dep_station_name") or "").strip(),
                    "arr_station_name": (row.get("arr_station_name") or "").strip(),
                    "dep_datetime": (row.get("dep_datetime") or "").strip(),
                    "arr_datetime": (row.get("arr_datetime") or "").strip(),
                    "price": row.get("price"),
                    "train_type": (row.get("train_type") or "").strip(),
                    "segment_index": row.get("segment_index"),
                    "route_index": row.get("route_index"),
                }
                if train_no not in index:
                    index[train_no] = []
                index[train_no].append(record)
    except Exception:
        return {}
    return index


def load_station_to_city_mapping(database_dir: Path) -> Dict[str, str]:
    mapping = {}
    for mode in ("flights", "trains"):
        path = Path(database_dir) / mode / f"{mode}.csv"
        if not path.is_file():
            continue
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                for station_key, city_key in (
                    ("dep_station_name", "origin_city"),
                    ("arr_station_name", "destination_city"),
                ):
                    station = (row.get(station_key) or "").strip()
                    city = (row.get(city_key) or "").strip()
                    if station and city:
                        mapping[station] = normalize_city(city)
    return mapping


def extract_city_from_location(location: str, station_map: Dict[str, str]) -> Optional[str]:
    if not location:
        return None

    if location in station_map:
        return station_map[location]

    match = re.match(r'^([\u4e00-\u9fa5]{2})', location)
    if match:
        return match.group(1)
    return None


def get_location_coords(
    name: str,
    locations_index: Dict[str, Dict[str, Any]],
) -> Tuple[Optional[str], Optional[str]]:
    if not name or name not in locations_index:
        return None, None
    lat_str = locations_index[name].get("latitude")
    lon_str = locations_index[name].get("longitude")
    if not lat_str or not lon_str:
        return None, None
    try:
        float(lat_str)
        float(lon_str)
        return lat_str, lon_str
    except Exception:
        return None, None


def resolve_name_coords(
    name: str,
    locations_index: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[Optional[str], Optional[str]]:
    if locations_index is not None:
        lat_str, lon_str = get_location_coords(name, locations_index)
        if lat_str is not None and lon_str is not None:
            return lat_str, lon_str
    lat_float, lon_float = parse_lonlat_string(name)
    if lat_float is not None and lon_float is not None:
        return str(lat_float), str(lon_float)
    return None, None


def parse_duration_hours(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except Exception:
        return None


def is_all_day(opening: Optional[str], closing: Optional[str]) -> bool:
    opening = (opening or "").strip()
    closing = (closing or "").strip()
    all_day_patterns = ["全天开放", "Open 24 Hours"]
    return opening in all_day_patterns and closing in all_day_patterns


def calculate_day_of_week(depart_weekday: int, day_index: int) -> int:
    result = depart_weekday + day_index
    while result > 7:
        result -= 7
    return result


def parse_closing_dates(closing_dates_str: Optional[str]) -> List[int]:
    if not closing_dates_str or not isinstance(closing_dates_str, str):
        return []

    day_map = {
        "monday": 1,
        "tuesday": 2,
        "wednesday": 3,
        "thursday": 4,
        "friday": 5,
        "saturday": 6,
        "sunday": 7,
        "周一": 1,
        "周二": 2,
        "周三": 3,
        "周四": 4,
        "周五": 5,
        "周六": 6,
        "周日": 7,
    }

    closing_days = []
    parts = closing_dates_str.split(',')

    for part in parts:
        part_stripped = part.strip()
        part_lower = part_stripped.lower()

        if part_lower in day_map:
            closing_days.append(day_map[part_lower])
        elif part_stripped in day_map:
            closing_days.append(day_map[part_stripped])
    return sorted(list(set(closing_days)))


def is_attraction_closed_on_day(closing_dates: Optional[str], weekday: int) -> bool:
    closed_days = parse_closing_dates(closing_dates)
    return weekday in closed_days


def iter_meal_acts(daily_plans: List[Dict[str, Any]]):
    results = []
    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") != "meal":
                continue
            details = act.get("details") or {}
            name = (details.get("name") or "").strip()
            results.append((act, details, name))
    return results


def iter_hotel_acts(daily_plans: List[Dict[str, Any]]):
    results = []
    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") != "hotel":
                continue
            details = act.get("details") or {}
            name = (details.get("name") or "").strip()
            results.append((act, details, name))
    return results


def iter_attraction_acts(daily_plans: List[Dict[str, Any]]):
    results = []
    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") != "attraction":
                continue
            details = act.get("details") or {}
            name = (details.get("name") or "").strip()
            results.append((act, details, name))
    return results


def iter_intercity_public_acts(daily_plans: List[Dict[str, Any]]):
    results = []
    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") != "travel_intercity_public":
                continue
            details = act.get("details") or {}
            results.append((act, details))
    return results


def get_intercity_arrival_time(day: Dict[str, Any]) -> Optional[float]:
    for act in day.get("activities", []) or []:
        if act.get("type") == "travel_intercity_public":
            end_time = act.get("end_time", "")
            if not end_time:
                time_slot = act.get("time_slot", "")
                if time_slot and "-" in time_slot:
                    end_time = time_slot.split("-")[1]

            if end_time:
                try:
                    hour, minute = map(int, end_time.split(":"))
                    return hour + minute / 60.0
                except Exception:
                    pass
    return None


def get_intercity_departure_time(day: Dict[str, Any]) -> Optional[float]:
    for act in day.get("activities", []) or []:
        if act.get("type") == "travel_intercity_public":
            start_time = act.get("start_time", "")
            if not start_time:
                time_slot = act.get("time_slot", "")
                if time_slot and "-" in time_slot:
                    start_time = time_slot.split("-")[0]

            if start_time:
                try:
                    hour, minute = map(int, start_time.split(":"))
                    return hour + minute / 60.0
                except Exception:
                    pass
    return None


def calculate_costs(daily_plans: List[Dict], meta: Dict) -> Tuple[float, float, float, float]:
    people_number = int(meta.get("people_number", 1))
    room_number = int(meta.get("room_number", 1))

    transportation_cost = 0.0
    accommodation_cost = 0.0
    meals_cost = 0.0
    attractions_cost = 0.0

    for day in daily_plans:
        day_intercity_cost = 0.0
        found_first = False
        for act in day.get("activities", []) or []:
            if act.get("type") == "travel_intercity_public" and not found_first:
                details = act.get("details") or {}
                cost = details.get("cost", 0)
                try:
                    day_intercity_cost = float(cost)
                    found_first = True
                except Exception:
                    pass

        if day_intercity_cost > 0:
            transportation_cost += day_intercity_cost * people_number

    for day in daily_plans[:-1]:
        accom = day.get("accommodation")
        if isinstance(accom, dict):
            price = accom.get("price") or accom.get("price_per_night") or accom.get("cost")
            if price:
                try:
                    accommodation_cost += float(price) * room_number
                except Exception:
                    pass

    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") == "meal":
                details = act.get("details") or {}
                cost = details.get("cost")
                if cost:
                    try:
                        meals_cost += float(cost) * people_number
                    except Exception:
                        pass

    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") == "attraction":
                details = act.get("details") or {}
                cost = details.get("cost")
                if cost:
                    try:
                        attractions_cost += float(cost) * people_number
                    except Exception:
                        pass

    taxis_needed = max(1, (people_number + 3) // 4)
    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") == "travel_city":
                details = act.get("details") or {}
                cost = details.get("cost")
                if cost:
                    try:
                        transportation_cost += float(cost) * taxis_needed
                    except Exception:
                        pass
    return transportation_cost, accommodation_cost, meals_cost, attractions_cost
