import csv
import math
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

from .utils import (
    calculate_costs,
    extract_from_to,
    normalize_city,
    parse_time_hhmm,
    parse_time_slot,
    is_within_business_hours,
    slot_to_minutes,
    parse_duration_hours,
    is_all_day,
    calculate_day_of_week,
    is_attraction_closed_on_day,
    load_station_to_city_mapping,
    load_restaurant_index,
    load_hotel_index,
    load_attraction_index,
    load_locations_index,
    load_flights_index,
    load_trains_index,
    extract_city_from_location,
    resolve_name_coords,
    iter_meal_acts,
    iter_hotel_acts,
    iter_attraction_acts,
    iter_intercity_public_acts,
    get_intercity_arrival_time,
    get_intercity_departure_time,
)


EVALUATION_DIMENSIONS = {
    "Route Consistency": {
        "weight": 0.125,
        "checks": [
            "valid_trip_duration",
            "closed_loop_route_structure",
            "seamless_intercity_transfers"
        ]
    },
    "Sandbox Compliance": {
        "weight": 0.125,
        "checks": [
            "validated_accommodation",
            "validated_attractions",
            "validated_meals",
            "validated_transportation"
        ]
    },
    "Itinerary Structure": {
        "weight": 0.125,
        "checks": [
            "traceable_accommodation",
            "ends_with_accommodation",
            "essential_meal_coverage",
            "essential_attraction_coverage"
        ]
    },
    "Time Feasibility": {
        "weight": 0.125,
        "checks": [
            "no_time_overlaps",
            "reasonable_transfer_time"
        ]
    },
    "Business Hours": {
        "weight": 0.125,
        "checks": [
            "attraction_visit_within_opening_hours",
            "dining_within_service_hours",
            "avoidance_of_closure_days"
        ]
    },
    "Duration Rationality": {
        "weight": 0.125,
        "checks": [
            "reasonable_duration_at_attractions",
            "reasonable_meal_duration"
        ]
    },
    "Cost Calculation Accuracy": {
        "weight": 0.125,
        "checks": [
            "cost_calculation_correctness"
        ]
    },
    "Activity Diversity": {
        "weight": 0.125,
        "checks": [
            "diverse_meal_options",
            "diverse_attraction_options"
        ]
    }
}


def check_valid_days(daily_plans: List[Dict[str, Any]], meta: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    expected_days = int(meta.get("days") or 0)
    is_days_valid = len(daily_plans) == expected_days and expected_days > 0
    return is_days_valid, None if is_days_valid else f"Plan has {len(daily_plans)} days, expected {expected_days}"


def check_route_closed_loop(
    daily_plans: List[Dict[str, Any]],
    meta: Dict[str, Any],
) -> Tuple[bool, Optional[str]]:
    org = normalize_city(meta.get("org"))
    start_from, start_to = extract_from_to(daily_plans[0].get("current_city", "")) if daily_plans else (None, None)
    end_from, end_to = extract_from_to(daily_plans[-1].get("current_city", "")) if daily_plans else (None, None)

    is_closed_loop = True
    reason = None
    if start_from and normalize_city(start_from) != org:
        is_closed_loop = False
        reason = f"First day departure should be from {org}"
    if is_closed_loop and end_to and normalize_city(end_to) != org:
        is_closed_loop = False
        reason = f"Last day destination should return to {org}"
    return is_closed_loop, reason


def check_intercity_transportation_consistency(
    daily_plans: List[Dict[str, Any]],
    meta: Dict[str, Any],
    database_dir: Path,
) -> Tuple[bool, Optional[str]]:
    violations: List[str] = []

    station_map = load_station_to_city_mapping(database_dir)
    current_location = normalize_city(meta.get("org"))
    if not current_location:
        return False, "Missing org info, cannot track location"

    for day_idx, day in enumerate(daily_plans, start=1):
        current_city = day.get("current_city", "")
        from_city, to_city = extract_from_to(current_city)

        if from_city and to_city:
            from_city_norm = normalize_city(from_city)
            to_city_norm = normalize_city(to_city)

            if from_city_norm != current_location:
                violations.append(
                    f"D{day_idx}: current_city shows 'from {from_city} to {to_city}', "
                    f"but from city ({from_city}) does not match current location ({current_location})"
                )

            intercity_acts = []
            for act in day.get("activities", []) or []:
                if act.get("type") == "travel_intercity_public":
                    intercity_acts.append(act)

            if not intercity_acts:
                violations.append(
                    f"D{day_idx}: current_city shows '{from_city}→{to_city}' but missing travel_intercity_public activity"
                )
            else:
                matched = False
                for act in intercity_acts:
                    details = act.get("details") or {}
                    act_from = (details.get("from") or "").strip()
                    act_to = (details.get("to") or "").strip()

                    if not act_from or not act_to:
                        continue

                    act_from_city = extract_city_from_location(act_from, station_map)
                    act_to_city = extract_city_from_location(act_to, station_map)

                    if (act_from_city and act_to_city and
                        normalize_city(act_from_city) == from_city_norm and
                        normalize_city(act_to_city) == to_city_norm):
                        matched = True
                        break

                if not matched:
                    routes = []
                    for act in intercity_acts:
                        details = act.get("details") or {}
                        act_from = details.get("from", "")
                        act_to = details.get("to", "")
                        routes.append(f"{act_from}→{act_to}")

                    violations.append(
                        f"D{day_idx}: current_city is '{from_city}→{to_city}' but intercity transportation route does not match (actual: {routes})"
                    )

            current_location = to_city_norm

        else:
            city_norm = normalize_city(current_city)

            if not city_norm:
                violations.append(f"D{day_idx}: current_city is empty or invalid")
                continue

            if city_norm != current_location:
                violations.append(
                    f"D{day_idx}: current_city is '{current_city}' but current location should be '{current_location}', "
                    f"missing intercity transportation info (should be written as 'from {current_location} to {current_city}')"
                )

    if violations:
        return False, f"Location tracking inconsistent: {violations}"
    return True, None


def check_hotels_from_search(
    daily_plans: List[Dict[str, Any]],
    hotels_index: Dict[str, Dict[str, Any]],
) -> Tuple[bool, Optional[str]]:
    if not hotels_index:
        return False, "Hotel database failed to load or is empty"
    not_found: List[str] = []
    price_mismatch: List[str] = []

    for idx, day in enumerate(daily_plans):
        accom = day.get("accommodation")
        if isinstance(accom, dict):
            name = (accom.get("name") or "").strip()
            if idx == len(daily_plans) - 1 and name == "-":
                continue
            if not name:
                continue
            if name not in hotels_index:
                not_found.append(name)
                continue
            price_val = accom.get("price") or accom.get("cost") or accom.get("price_per_night")
            price_str = hotels_index[name].get("price_per_night")
            if price_str:
                try:
                    price_num = float(str(price_str))
                    price_rounded = int(round(price_num))
                    if isinstance(price_val, (int, float)):
                        if int(round(float(price_val))) != price_rounded:
                            price_mismatch.append(f"{name}: plan has {price_val} ≠ database {price_rounded}")
                    else:
                        price_mismatch.append(f"{name}: plan missing valid price/cost")
                except Exception:
                    pass

    for idx, day in enumerate(daily_plans[:-1]):
        for act, details, name in iter_hotel_acts([day]):
            name = (name or "").strip()
            if not name:
                continue
            if name not in hotels_index:
                not_found.append(name)

    if not_found:
        return False, f"Hotels not in database: {sorted(set(not_found))}"
    if price_mismatch:
        return False, f"Hotel price mismatch: {price_mismatch}"
    return True, None


def check_attractions_from_search(
    daily_plans: List[Dict[str, Any]],
    attractions_index: Dict[str, Dict[str, Any]],
) -> Tuple[bool, Optional[str]]:
    if not attractions_index:
        return False, "Attraction database failed to load or is empty"
    not_found: List[str] = []
    cost_mismatch: List[str] = []
    for _act, details, name in iter_attraction_acts(daily_plans):
        if not name or name not in attractions_index:
            not_found.append(name or "<empty>")
            continue
        ticket_price = attractions_index[name].get("ticket_price")
        plan_cost = details.get("cost")
        if ticket_price is None or ticket_price == "":
            continue
        try:
            db_price = int(round(float(ticket_price)))
            if isinstance(plan_cost, (int, float)):
                if int(round(float(plan_cost))) != db_price:
                    cost_mismatch.append(f"{name}: plan has {plan_cost} ≠ database {db_price}")
            else:
                cost_mismatch.append(f"{name}: plan missing valid cost")
        except Exception:
            pass
    if not_found:
        return False, f"Attractions not in database: {sorted(set(not_found))}"
    if cost_mismatch:
        return False, f"Attraction price mismatch: {cost_mismatch}"
    return True, None


def check_meals_from_search(
    daily_plans: List[Dict[str, Any]],
    restaurants_index: Dict[str, Dict[str, Any]],
) -> Tuple[bool, Optional[str]]:
    if not restaurants_index:
        return False, "Restaurant database failed to load or is empty"

    not_found: List[str] = []
    cost_mismatch: List[str] = []

    for _act, details, name in iter_meal_acts(daily_plans):
        cost_val = details.get("cost")

        if not name or name not in restaurants_index:
            not_found.append(name or "<empty>")
            continue

        price_str = restaurants_index[name].get("price_per_person")
        if not price_str:
            continue
        try:
            price_num = float(str(price_str))
            price_rounded = int(round(price_num))
            if isinstance(cost_val, (int, float)):
                if int(round(float(cost_val))) != price_rounded:
                    cost_mismatch.append(f"{name}: plan has {cost_val} ≠ database {price_rounded}")
            else:
                cost_mismatch.append(f"{name}: plan missing valid cost")
        except Exception:
            pass

    if not_found:
        return False, f"Restaurants not in database: {sorted(set(not_found))}"
    if cost_mismatch:
        return False, f"Restaurant price per person mismatch: {cost_mismatch}"
    return True, None


def check_intercity_public_from_search(
    daily_plans: List[Dict[str, Any]],
    flights_index: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    trains_index: Optional[Dict[str, List[Dict[str, Any]]]] = None
) -> Tuple[bool, Optional[str]]:
    intercity_missing: List[str] = []
    not_found: List[str] = []
    price_mismatch: List[str] = []

    required_fields = ("number", "from", "to", "cost")

    for act, details in iter_intercity_public_acts(daily_plans):
        missing = [k for k in required_fields if details.get(k) in (None, "")]
        if missing:
            intercity_missing.append(f"{act.get('time_slot') or '<no time_slot>'}: missing {missing}")
            continue

        number = str(details.get("number")).strip()

        try:
            plan_cost = float(details.get("cost"))
        except (ValueError, TypeError):
            plan_cost = None

        if flights_index is None and trains_index is None:
            continue

        found_in_flights = flights_index and number in flights_index
        found_in_trains = trains_index and number in trains_index

        if not found_in_flights and not found_in_trains:
            not_found.append(number)
            continue

        if plan_cost is not None:
            if found_in_flights:
                records = flights_index[number]
            else:
                records = trains_index[number]

            if records:
                plan_cost_rounded = int(round(plan_cost))
                price_matched = False
                db_prices = []

                for record in records:
                    db_price = record.get("price")
                    if db_price is not None:
                        try:
                            db_price_float = float(db_price)
                            db_prices.append(db_price_float)
                            if plan_cost_rounded == int(round(db_price_float)):
                                price_matched = True
                                break
                        except (ValueError, TypeError):
                            pass

                if not price_matched and db_prices:
                    price_mismatch.append(
                        f"{number}: plan has ¥{plan_cost} ≠ database prices {db_prices}"
                    )

    error_parts = []
    if intercity_missing:
        error_parts.append(f"Missing fields: {intercity_missing}")
    if not_found:
        error_parts.append(f"Not found in database: {sorted(set(not_found))}")
    if price_mismatch:
        error_parts.append(f"Price mismatch: {price_mismatch}")

    if error_parts:
        return False, "; ".join(error_parts)
    return True, None


def check_accommodation_traceable(daily_plans: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
    if not daily_plans:
        return False, "Missing daily_plans"
    missing_days: List[int] = []
    for i, day in enumerate(daily_plans[:-1]):
        has_hotel_act = any(True for _ in iter_hotel_acts([day]))
        accom = day.get("accommodation")
        has_accom_field = bool(accom)
        if not (has_hotel_act and has_accom_field):
            missing_days.append(i + 1)
    last_day = daily_plans[-1]
    last_accom = last_day.get("accommodation")
    if last_accom:
        if isinstance(last_accom, dict):
            last_accom_name = (last_accom.get("name") or "").strip()
            if last_accom_name and last_accom_name != "-":
                if missing_days:
                    return False, f"Accommodation not traceable on days: {missing_days}; last day accommodation.name should be '-' or empty, actual '{last_accom_name}'"
                return False, f"Last day accommodation.name should be '-' or empty, actual '{last_accom_name}'"
        else:
            if missing_days:
                return False, f"Accommodation not traceable on days: {missing_days}; last day accommodation should be empty or name '-'"
            return False, "Last day accommodation should be empty or name '-'"

    if missing_days:
        return False, f"Accommodation not traceable on days: {missing_days}"
    return True, None


def check_last_activity_is_hotel(daily_plans: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
    if not daily_plans:
        return False, "Missing daily_plans"
    invalid_days: List[int] = []
    for i, day in enumerate(daily_plans[:-1]):
        activities = day.get("activities", []) or []
        if not activities:
            invalid_days.append(i + 1)
            continue
        last_act = activities[-1]
        if last_act.get("type") != "hotel":
            invalid_days.append(i + 1)
    if invalid_days:
        return False, f"Last activity not hotel on days: {invalid_days}"
    return True, None


def check_meal_necessity(
    daily_plans: List[Dict[str, Any]],
    meta: Dict[str, Any],
) -> Tuple[bool, Optional[str]]:
    violations: List[str] = []
    total_days = len(daily_plans)
    correct_days = 0

    def _get_start_time_minutes(act: Dict[str, Any]) -> Optional[int]:
        start_time = act.get("start_time")
        if not start_time:
            ts = act.get("time_slot", "")
            if ts and "-" in ts:
                start_time = ts.split("-")[0]
        if not start_time:
            return None
        try:
            h, m = map(int, start_time.split(":"))
            return h * 60 + m
        except Exception:
            return None

    def _get_end_time_minutes(act: Dict[str, Any]) -> Optional[int]:
        end_time = act.get("end_time")
        if not end_time:
            ts = act.get("time_slot", "")
            if ts and "-" in ts:
                end_time = ts.split("-")[1]
        if not end_time:
            return None
        try:
            h, m = map(int, end_time.split(":"))
            return h * 60 + m
        except Exception:
            return None

    def _check_two_meal_gap(meal_times: List[Tuple[int, int]], day_idx: int) -> None:
        if len(meal_times) >= 2:
            meal_times.sort(key=lambda x: x[0])
            prev_start, prev_end = meal_times[0]
            next_start, _ = meal_times[1]
            gap = next_start - prev_end
            if gap < 120:
                violations.append(f"D{day_idx}: Gap between two meals less than 2 hours (gap {gap} minutes)")

    org_city = normalize_city(meta.get("org"))
    if not org_city:
        return False, "Missing org info, cannot determine meal necessity"

    current_location = org_city

    for day_idx, day in enumerate(daily_plans, start=1):
        current_city = day.get("current_city", "")
        from_city, to_city = extract_from_to(current_city)

        meal_times: List[Tuple[int, int]] = []
        for act in day.get("activities", []) or []:
            if act.get("type") == "meal":
                st_min = _get_start_time_minutes(act)
                ed_min = _get_end_time_minutes(act)
                if st_min is not None and ed_min is not None:
                    meal_times.append((st_min, ed_min))

        is_intercity_day = bool(from_city and to_city)
        day_violations_before = len(violations)

        if is_intercity_day:
            from_city_norm = normalize_city(from_city)
            to_city_norm = normalize_city(to_city)
            is_departure = (from_city_norm == current_location)
            is_from_org = (from_city_norm == org_city)
            is_to_org = (to_city_norm == org_city)

            if is_departure and not is_from_org:
                departure_time = get_intercity_departure_time(day)
                if departure_time is not None:
                    if departure_time < 9:
                        if meal_times:
                            violations.append(f"D{day_idx}: Departure <10:00, should not arrange any meals")
                    elif departure_time < 15.0:
                        if len(meal_times) > 1:
                            violations.append(f"D{day_idx}: Departure 10:00-15:00, should not arrange two meals")
                    else:
                        if not meal_times:
                            violations.append(f"D{day_idx}: Departure >15:00, must arrange at least one meal")
                        if len(meal_times) > 1:
                            _check_two_meal_gap(meal_times, day_idx)

            if not is_to_org:
                arrival_time = get_intercity_arrival_time(day)
                if arrival_time is not None:
                    if arrival_time < 10:
                        if len(meal_times) < 2:
                            violations.append(f"D{day_idx}: Arrival <10:00, must arrange two meals")
                        if len(meal_times) >= 2:
                            _check_two_meal_gap(meal_times, day_idx)
                    elif arrival_time < 15.0:
                        if not meal_times:
                            violations.append(f"D{day_idx}: Arrival 10:00-16:00, must arrange at least one meal")
                        if len(meal_times) >= 2:
                            _check_two_meal_gap(meal_times, day_idx)
                    else:
                        if len(meal_times) > 1:
                            violations.append(f"D{day_idx}: Arrival >16:00, should not arrange two meals")

            current_location = to_city_norm
        else:
            if len(meal_times) < 2:
                violations.append(f"D{day_idx}: Non-intercity day must arrange two meals")
            if len(meal_times) >= 2:
                _check_two_meal_gap(meal_times, day_idx)

        if len(violations) == day_violations_before:
            correct_days += 1

    if total_days == 0:
        return True, None

    ratio = correct_days / total_days

    if ratio == 1.0:
        return True, None

    error_msg = f"Meal necessity: {correct_days}/{total_days} days correct; Violations: {'; '.join(violations)}"
    return False, error_msg


def check_attraction_necessity(
    daily_plans: List[Dict[str, Any]],
    meta: Dict[str, Any],
) -> Tuple[bool, Optional[str]]:
    violations: List[str] = []

    def _parse_time_to_hours(time_str: str) -> Optional[float]:
        if not time_str:
            return None
        try:
            hour, minute = map(int, time_str.split(":"))
            return hour + minute / 60.0
        except Exception:
            return None

    def _calculate_duration_minutes(start_str: str, end_str: str) -> int:
        start_h = _parse_time_to_hours(start_str)
        end_h = _parse_time_to_hours(end_str)
        if start_h is None or end_h is None:
            return 0
        duration_hours = end_h - start_h
        if duration_hours < 0:
            duration_hours += 24
        return int(duration_hours * 60)

    def _get_activity_duration(act: Dict[str, Any]) -> int:
        start_time = act.get("start_time", "")
        end_time = act.get("end_time", "")

        if not start_time or not end_time:
            time_slot = act.get("time_slot", "")
            if time_slot and "-" in time_slot:
                parts = time_slot.split("-")
                start_time = parts[0]
                end_time = parts[1] if len(parts) > 1 else ""

        if start_time and end_time:
            return _calculate_duration_minutes(start_time, end_time)
        return 0

    def _get_attraction_related_duration(day: Dict[str, Any]) -> int:
        total_minutes = 0
        activities = day.get("activities", []) or []

        attraction_names = set()
        for act in activities:
            if act.get("type") == "attraction":
                details = act.get("details") or {}
                name = (details.get("name") or "").strip()
                if name:
                    attraction_names.add(name)

        for act in activities:
            act_type = act.get("type")

            if act_type == "attraction":
                total_minutes += _get_activity_duration(act)

            elif act_type == "travel_city":
                details = act.get("details") or {}
                from_loc = (details.get("from") or "").strip()
                to_loc = (details.get("to") or "").strip()

                if from_loc in attraction_names or to_loc in attraction_names:
                    total_minutes += _get_activity_duration(act)
        return total_minutes

    org_city = normalize_city(meta.get("org"))
    if not org_city:
        return False, "Missing org info, cannot determine attraction necessity"

    current_location = org_city

    for day_idx, day in enumerate(daily_plans, start=1):
        current_city = day.get("current_city", "")
        from_city, to_city = extract_from_to(current_city)

        attraction_minutes = _get_attraction_related_duration(day)
        attraction_hours = attraction_minutes / 60.0

        attraction_count = sum(1 for act in day.get("activities", []) or [] if act.get("type") == "attraction")

        is_intercity_day = bool(from_city and to_city)

        if is_intercity_day:
            from_city_norm = normalize_city(from_city)
            to_city_norm = normalize_city(to_city)

            is_departure = (from_city_norm == current_location)
            is_from_org = (from_city_norm == org_city)
            is_to_org = (to_city_norm == org_city)

            if is_departure and not is_from_org:
                departure_time = get_intercity_departure_time(day)
                if departure_time is not None:
                    if departure_time > 16.0:
                        if attraction_count < 1:
                            violations.append(
                                f"D{day_idx}: Departure time later than 14:00, must arrange at least 1 attraction (current: {attraction_count})"
                            )

            if not is_to_org:
                arrival_time = get_intercity_arrival_time(day)
                if arrival_time is not None:
                    if arrival_time < 12.0:
                        if attraction_count < 1:
                            violations.append(
                                f"D{day_idx}: Arrival time earlier than 14:00, must arrange at least 1 attraction (current: {attraction_count})"
                            )

            current_location = to_city_norm

        else:
            if attraction_hours < 4.0 and attraction_count < 2:
                violations.append(
                    f"D{day_idx}: Non-intercity day requires attraction-related duration ≥ 4 hours or ≥2 attractions (current: {attraction_hours:.1f} hours, {attraction_count} attractions)"
                )

    if violations:
        return False, f"Attraction arrangements unreasonable: {'; '.join(violations)}"
    return True, None


def check_time_no_overlap(daily_plans: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
    conflicts: List[str] = []
    for day_idx, day in enumerate(daily_plans, start=1):
        ranges: List[Tuple[int, int, str]] = []
        for act in day.get("activities", []) or []:
            slot = act.get("time_slot")
            if not slot:
                continue
            s, e = slot_to_minutes(slot)
            if s is None or e is None:
                continue
            ranges.append((s, e, act.get("type") or ""))
        ranges.sort(key=lambda x: x[0])
        for i in range(1, len(ranges)):
            prev = ranges[i - 1]
            curr = ranges[i]
            if curr[0] < prev[1]:
                conflicts.append(f"D{day_idx}: {prev[2]} and {curr[2]} have time overlap")
    if conflicts:
        return False, f"Time overlaps exist: {conflicts}"
    return True, None


def check_transfer_time_reasonable(
    daily_plans: List[Dict[str, Any]],
    locations_index: Dict[str, Dict[str, Any]],
    database_dir: Path,
) -> Tuple[bool, Optional[str]]:
    violations: List[str] = []
    skipped: List[str] = []
    anchor_types = {"hotel", "attraction", "meal", "travel_intercity_public"}

    durations = {}
    matrix_path = Path(database_dir) / "transportation" / "distance_matrix.csv"
    if matrix_path.is_file():
        with matrix_path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                key = (row.get("origin"), row.get("destination"))
                if key not in durations:
                    try:
                        durations[key] = float(row.get("duration_minutes"))
                    except (TypeError, ValueError):
                        durations[key] = None

    for day_idx, day in enumerate(daily_plans, start=1):
        anchors: List[Tuple[int, int, Dict[str, Any]]] = []
        activities = day.get("activities", []) or []
        for act in activities:
            if act.get("type") not in anchor_types:
                continue
            s, e = slot_to_minutes(act.get("time_slot"))
            if s is None or e is None:
                continue
            anchors.append((s, e, act))

        for i in range(1, len(anchors)):
            prev_s, prev_e, prev_act = anchors[i - 1]
            curr_s, curr_e, curr_act = anchors[i]
            gap_min = curr_s - prev_e

            if prev_e > curr_s:
                if (prev_e - curr_s) > 12 * 60:
                    gap_min += 24 * 60
                else:
                    continue

            if gap_min < 0:
                continue

            buffer_duration = 0.0
            for act_buf in activities:
                act_type = act_buf.get("type", "").strip()
                if act_type == "buffer":
                    s_buf, e_buf = slot_to_minutes(act_buf.get("time_slot"))

                    if s_buf is None or e_buf is None:
                        continue

                    if s_buf < prev_e:
                        s_buf += 1440
                        e_buf += 1440
                    elif e_buf < prev_e:
                        e_buf += 1440

                    if curr_s < prev_e:
                        curr_s += 1440

                    if prev_e <= s_buf and e_buf <= curr_s:
                        buffer_duration += (e_buf - s_buf)

            gap_min_without_buffer = gap_min - buffer_duration

            prev_details = (prev_act.get("details") or {})
            curr_details = (curr_act.get("details") or {})
            if prev_act.get("type") == "travel_intercity_public":
                prev_name = (prev_details.get("to") or prev_act.get("type") or "").strip()
            else:
                prev_name = (prev_details.get("name") or prev_act.get("type") or "").strip()
            if curr_act.get("type") == "travel_intercity_public":
                curr_name = (curr_details.get("from") or curr_act.get("type") or "").strip()
            else:
                curr_name = (curr_details.get("name") or curr_act.get("type") or "").strip()

            if prev_name and curr_name:
                if prev_name == curr_name:
                    continue
                lat1, lon1 = resolve_name_coords(prev_name, locations_index)
                lat2, lon2 = resolve_name_coords(curr_name, locations_index)
                if lat1 is None or lon1 is None or lat2 is None or lon2 is None:
                    skipped.append(f"D{day_idx}:{prev_name}->{curr_name}")
                    continue
                taxi_min = durations.get((f"{lat1},{lon1}", f"{lat2},{lon2}"))
                if taxi_min is None:
                    skipped.append(f"D{day_idx}:{prev_name}->{curr_name}")
                    continue

                min_allowed = min(max(0.0, taxi_min - 5), (taxi_min // 10) * 10)
                max_allowed = max(taxi_min + 5, math.ceil(taxi_min / 10) * 10)

                if not (min_allowed <= gap_min_without_buffer <= max_allowed):
                    violations.append(
                        f"D{day_idx}: {prev_name} to {curr_name} requires {taxi_min:.0f} minutes, "
                        f"but the itinerary allows {gap_min_without_buffer:.0f} minutes "
                        f"after excluding {buffer_duration:.0f} minutes of buffer."
                    )
            else:
                skipped.append(f"D{day_idx}:{prev_name}->{curr_name}")

    if violations:
        reason = f"Anchor transfer time unreasonable: {violations}"
        if skipped:
            reason += f"; Unable to evaluate pairs: {skipped}"
        return False, reason
    if skipped:
        return True, f"Some pairs missing coordinates, skipped: {skipped}"
    return True, None


def check_attractions_in_opening_hours(
    daily_plans: List[Dict[str, Any]],
    attractions_index: Dict[str, Dict[str, Any]],
) -> Tuple[bool, Optional[str]]:
    if not attractions_index:
        return False, "Attraction database failed to load or is empty"
    out_of_hours: List[str] = []
    missing_time_info: List[str] = []
    for act, _details, name in iter_attraction_acts(daily_plans):
        if not name or name not in attractions_index:
            continue
        idx = attractions_index[name]
        slot = act.get("time_slot")
        slot_start, slot_end = parse_time_slot(slot)
        open_str = (idx.get("opening_time") or "").strip()
        close_str = (idx.get("closing_time") or "").strip()
        if is_all_day(open_str, close_str):
            continue
        open_t = parse_time_hhmm(open_str)
        close_t = parse_time_hhmm(close_str)
        if not slot_start or not slot_end or not open_t or not close_t:
            missing_time_info.append(name)
            continue
        if not is_within_business_hours(slot_start, slot_end, open_t, close_t):
            out_of_hours.append(f"{name}({slot} not within {open_str}-{close_str})")
    if out_of_hours:
        return False, f"Attraction opening hours mismatch: {out_of_hours}"
    if missing_time_info:
        return False, f"Missing opening hours or invalid time_slot: {sorted(set(missing_time_info))}"
    return True, None


def check_meals_in_business_hours(
    daily_plans: List[Dict[str, Any]],
    restaurants_index: Dict[str, Dict[str, Any]],
) -> Tuple[bool, Optional[str]]:
    if not restaurants_index:
        return False, "Restaurant database failed to load or is empty"

    out_of_hours: List[str] = []
    missing_slot: List[str] = []

    for act, _details, name in iter_meal_acts(daily_plans):
        if not name or name not in restaurants_index:
            continue

        slot = act.get("time_slot")
        slot_start, slot_end = parse_time_slot(slot)
        open_str = (restaurants_index[name].get("opening_time") or "").strip()
        close_str = (restaurants_index[name].get("closing_time") or "").strip()
        open_t = parse_time_hhmm(open_str)
        close_t = parse_time_hhmm(close_str)

        if not slot_start or not slot_end:
            missing_slot.append(name)
            continue

        if not open_t or not close_t:
            continue

        if not is_within_business_hours(slot_start, slot_end, open_t, close_t):
            out_of_hours.append(f"{name}({slot} not within {open_str}-{close_str})")

    if missing_slot:
        return False, f"Missing time_slot: {sorted(set(missing_slot))}"
    if out_of_hours:
        return False, f"Meal time not within business hours: {out_of_hours}"
    return True, None


def check_attractions_not_closed(
    daily_plans: List[Dict[str, Any]],
    attractions_index: Dict[str, Dict[str, Any]],
    meta: Dict[str, Any]
) -> Tuple[bool, Optional[str]]:
    if not attractions_index:
        return False, "Attraction database failed to load or is empty"

    depart_weekday = meta.get("depart_weekday")
    if not depart_weekday:
        return True, None

    try:
        depart_weekday = int(depart_weekday)
    except (ValueError, TypeError):
        return False, f"Invalid depart_weekday value: {depart_weekday}"

    closed_attractions = []

    for day_index, day in enumerate(daily_plans):
        current_weekday = calculate_day_of_week(depart_weekday, day_index)

        for act in day.get("activities", []) or []:
            if act.get("type") != "attraction":
                continue

            details = act.get("details") or {}
            name = (details.get("name") or "").strip()

            if not name or name not in attractions_index:
                continue

            attraction_info = attractions_index[name]
            closing_dates_str = attraction_info.get("closing_dates")

            if is_attraction_closed_on_day(closing_dates_str, current_weekday):
                weekday_names = {1: "Monday", 2: "Tuesday", 3: "Wednesday",
                                4: "Thursday", 5: "Friday", 6: "Saturday", 7: "Sunday"}
                weekday_name = weekday_names.get(current_weekday, str(current_weekday))

                closed_attractions.append(
                    f"{name} on Day {day_index + 1} ({weekday_name}), "
                    f"but closed on: {closing_dates_str}"
                )

    if closed_attractions:
        return False, f"Attractions visited on closing dates: {'; '.join(closed_attractions)}"
    return True, None


def check_attractions_duration_reasonable(
    daily_plans: List[Dict[str, Any]],
    attractions_index: Dict[str, Dict[str, Any]],
) -> Tuple[bool, Optional[str]]:
    if not attractions_index:
        return False, "Attraction database failed to load or is empty"
    duration_invalid: List[str] = []
    for _act, details, name in iter_attraction_acts(daily_plans):
        if not name or name not in attractions_index:
            continue
        idx = attractions_index[name]
        time_slot = _act.get("time_slot")
        start_m, end_m = slot_to_minutes(time_slot)
        plan_duration = None
        if start_m is not None and end_m is not None and end_m >= start_m:
            plan_duration = (end_m - start_m) / 60.0
        min_hours = parse_duration_hours(idx.get("min_visit_hours"))
        max_hours = parse_duration_hours(idx.get("max_visit_hours"))
        if plan_duration is None or min_hours is None or max_hours is None:
            duration_invalid.append(f"{name}: Missing duration")
            continue
        if not (min_hours <= plan_duration <= max_hours):
            duration_invalid.append(f"{name}: plan has {plan_duration}h not in recommended {min_hours}-{max_hours}h")
    if duration_invalid:
        return False, f"Attraction visit duration unreasonable: {duration_invalid}"
    return True, None


def check_meal_duration_reasonable(daily_plans: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
    MIN_MEAL_MINUTES = 30
    MAX_MEAL_MINUTES = 150

    duration_invalid: List[str] = []

    for act, details, name in iter_meal_acts(daily_plans):
        if not name:
            continue

        time_slot = act.get("time_slot")
        start_m, end_m = slot_to_minutes(time_slot)

        if start_m is None or end_m is None:
            duration_invalid.append(f"{name}: Missing time_slot or invalid format")
            continue

        duration_minutes = end_m - start_m
        if duration_minutes < 0:
            duration_minutes += 24 * 60

        if duration_minutes < MIN_MEAL_MINUTES:
            duration_invalid.append(
                f"{name}: meal duration {duration_minutes}min < minimum {MIN_MEAL_MINUTES}min"
            )
        elif duration_minutes > MAX_MEAL_MINUTES:
            duration_invalid.append(
                f"{name}: meal duration {duration_minutes}min > maximum {MAX_MEAL_MINUTES}min"
            )

    if duration_invalid:
        return False, f"Meal duration unreasonable: {duration_invalid}"
    return True, None


def check_budget_accuracy(
    plan: Dict[str, Any],
    daily_plans: List[Dict[str, Any]],
    meta: Dict[str, Any],
) -> Tuple[bool, Optional[str]]:
    budget_summary = plan.get("budget_summary", {})
    if not budget_summary:
        return False, "Missing budget_summary in plan"

    plan_total = budget_summary.get("total_estimated_budget")
    if plan_total is None:
        return False, "Missing total_estimated_budget in budget_summary"

    try:
        plan_total = float(plan_total)
    except Exception:
        return False, f"Invalid total_estimated_budget: {plan_total}"

    transportation_cost, accommodation_cost, meals_cost, attractions_cost = calculate_costs(daily_plans, meta)
    calculated_total = transportation_cost + accommodation_cost + meals_cost + attractions_cost

    if plan_total == 0:
        if calculated_total == 0:
            return True, None
        else:
            return False, f"Plan shows 0 budget but calculated {calculated_total:.2f}"

    error_rate = abs(calculated_total - plan_total) / plan_total

    if error_rate <= 0.10:
        return True, None
    else:
        breakdown = (
            f"Budget accuracy failed: Plan total={plan_total:.2f}, "
            f"Calculated total={calculated_total:.2f} "
            f"(Transportation={transportation_cost:.2f}, "
            f"Accommodation={accommodation_cost:.2f}, "
            f"Meals={meals_cost:.2f}, "
            f"Attractions={attractions_cost:.2f}), "
            f"Error rate={error_rate:.2%} (exceeds 10% threshold)"
        )
        return False, breakdown


def check_diverse_restaurants(daily_plans: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
    restaurant_names: set[str] = set()
    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") == "meal":
                name = (act.get("details") or {}).get("name")
                if name and name in restaurant_names:
                    return False, f"Duplicate restaurant: {name}"
                if name:
                    restaurant_names.add(name)
    return True, None


def check_diverse_attractions(daily_plans: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
    attraction_names: set[str] = set()
    for day in daily_plans:
        for act in day.get("activities", []) or []:
            if act.get("type") == "attraction":
                name = (act.get("details") or {}).get("name")
                if name and name in attraction_names:
                    return False, f"Duplicate attraction: {name}"
                if name:
                    attraction_names.add(name)
    return True, None


def eval_commonsense(
    plan: Dict[str, Any],
    meta: Dict[str, Any],
    database_dir: Path,
) -> Dict[str, Tuple[bool, Optional[str]]]:
    res: Dict[str, Tuple[bool, Optional[str]]] = {}
    daily_plans: List[Dict[str, Any]] = plan.get("daily_plans", []) or []

    if not daily_plans:
        return {
            key: (False, "Missing daily_plans")
            for dimension in EVALUATION_DIMENSIONS.values()
            for key in dimension["checks"]
        }

    db_dir = Path(database_dir)
    hotels_csv_path = str(db_dir / "hotels" / "hotels.csv")
    attractions_csv_path = str(db_dir / "attractions" / "attractions.csv")
    restaurants_csv_path = str(db_dir / "restaurants" / "restaurants.csv")
    flights_csv_path = str(db_dir / "flights" / "flights.csv")
    trains_csv_path = str(db_dir / "trains" / "trains.csv")
    locations_coords_path = str(db_dir / "locations" / "locations_coords.csv")

    hotels_index = load_hotel_index(hotels_csv_path)
    attractions_index = load_attraction_index(attractions_csv_path)
    restaurants_index = load_restaurant_index(restaurants_csv_path)
    flights_index = load_flights_index(flights_csv_path)
    trains_index = load_trains_index(trains_csv_path)
    locations_index = load_locations_index(locations_coords_path)

    res["valid_trip_duration"] = check_valid_days(daily_plans, meta)
    res["closed_loop_route_structure"] = check_route_closed_loop(daily_plans, meta)
    res["seamless_intercity_transfers"] = check_intercity_transportation_consistency(daily_plans, meta, database_dir)

    res["validated_accommodation"] = check_hotels_from_search(daily_plans, hotels_index)
    res["validated_attractions"] = check_attractions_from_search(daily_plans, attractions_index)
    res["validated_meals"] = check_meals_from_search(daily_plans, restaurants_index)
    res["validated_transportation"] = check_intercity_public_from_search(daily_plans, flights_index, trains_index)

    res["traceable_accommodation"] = check_accommodation_traceable(daily_plans)
    res["ends_with_accommodation"] = check_last_activity_is_hotel(daily_plans)
    res["essential_meal_coverage"] = check_meal_necessity(daily_plans, meta)
    res["essential_attraction_coverage"] = check_attraction_necessity(daily_plans, meta)

    res["no_time_overlaps"] = check_time_no_overlap(daily_plans)
    res["reasonable_transfer_time"] = check_transfer_time_reasonable(daily_plans, locations_index, database_dir)

    res["attraction_visit_within_opening_hours"] = check_attractions_in_opening_hours(daily_plans, attractions_index)
    res["dining_within_service_hours"] = check_meals_in_business_hours(daily_plans, restaurants_index)
    res["avoidance_of_closure_days"] = check_attractions_not_closed(daily_plans, attractions_index, meta)

    res["reasonable_duration_at_attractions"] = check_attractions_duration_reasonable(daily_plans, attractions_index)
    res["reasonable_meal_duration"] = check_meal_duration_reasonable(daily_plans)

    res["cost_calculation_correctness"] = check_budget_accuracy(plan, daily_plans, meta)

    res["diverse_meal_options"] = check_diverse_restaurants(daily_plans)
    res["diverse_attraction_options"] = check_diverse_attractions(daily_plans)
    return res
