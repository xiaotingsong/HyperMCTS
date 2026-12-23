from typing import Dict, Any, Tuple, List, Optional

from .utils import calculate_costs


def eval_hard(plan: Dict[str, Any], meta: Dict[str, Any]) -> Dict[str, Tuple[Optional[bool], Optional[str]]]:
    res: Dict[str, Tuple[Optional[bool], Optional[str]]] = {}

    if 'hard_constraints' not in meta:
        return res

    hard_constraints = meta['hard_constraints']

    for constraint_key, constraint_data in hard_constraints.items():
        try:
            if constraint_key.startswith('flight_'):
                result = _eval_flight_constraint(constraint_key, constraint_data, plan, meta)
            elif constraint_key.startswith('train_'):
                result = _eval_train_constraint(constraint_key, constraint_data, plan, meta)
            elif constraint_key.startswith('hotel_'):
                result = _eval_hotel_constraint(constraint_key, constraint_data, plan, meta)
            elif constraint_key.startswith('restaurant_'):
                result = _eval_restaurant_constraint(constraint_key, constraint_data, plan, meta)
            elif constraint_key.startswith('attraction_'):
                result = _eval_attraction_constraint(constraint_key, constraint_data, plan, meta)
            elif constraint_key == 'budget_constraint':
                result = _eval_budget_constraint(constraint_data, plan, meta)
            else:
                result = (None, f"Unknown constraint type: {constraint_key}")

            res[constraint_key] = result
        except Exception as e:
            res[constraint_key] = (False, f"Evaluation error: {str(e)}")
    return res


def _eval_flight_constraint(
    constraint_key: str,
    constraint_data: Dict,
    plan: Dict,
    meta: Dict,
) -> Tuple[bool, Optional[str]]:
    flights = _extract_flights_from_plan(plan)
    flight_numbers = {flight['flight_no'] for flight in flights}

    required_flights = []

    if 'outbound_flight_no' in constraint_data:
        required_flights.append(('outbound', constraint_data['outbound_flight_no']))

    if 'inbound_flight_no' in constraint_data:
        required_flights.append(('inbound', constraint_data['inbound_flight_no']))

    for direction, flight_no in required_flights:
        if flight_no not in flight_numbers:
            return (False, f"Required {direction} flight not found: {flight_no}")
    return (True, None)


def _eval_train_constraint(
    constraint_key: str,
    constraint_data: Dict,
    plan: Dict,
    meta: Dict,
) -> Tuple[bool, Optional[str]]:
    trains = _extract_trains_from_plan(plan)
    train_numbers = {train['train_no'] for train in trains}

    required_trains = []

    if 'outbound_train_no' in constraint_data:
        required_trains.append(('outbound', constraint_data['outbound_train_no']))

    if 'inbound_train_no' in constraint_data:
        required_trains.append(('inbound', constraint_data['inbound_train_no']))

    for direction, train_no in required_trains:
        if train_no not in train_numbers:
            return (False, f"Required {direction} train not found: {train_no}")
    return (True, None)


def _eval_hotel_constraint(
    constraint_key: str,
    constraint_data: Dict,
    plan: Dict,
    meta: Dict,
) -> Tuple[bool, Optional[str]]:
    hotels = _extract_hotels_from_plan(plan)
    hotel_names = {hotel['name'] for hotel in hotels}

    required_hotel_name = constraint_data.get('hotel_name')

    if not required_hotel_name:
        return (False, "No hotel name specified in constraint data")

    if required_hotel_name not in hotel_names:
        if constraint_key == 'hotel_cheapest_brand':
            brand = constraint_data.get('brand', 'specified')
            return (False, f"Required {brand} brand hotel not found: {required_hotel_name}")
        elif constraint_key == 'hotel_highest_rated':
            return (False, f"Required highest rated hotel not found: {required_hotel_name}")
        elif constraint_key == 'hotel_cheapest_star':
            star = constraint_data.get('hotel_star', 'specified')
            return (False, f"Required {star}-star hotel not found: {required_hotel_name}")
        elif constraint_key == 'hotel_newest_decoration':
            return (False, f"Required hotel with newest decoration not found: {required_hotel_name}")
        elif constraint_key == 'hotel_brand_highest_rated':
            brand = constraint_data.get('brand', 'specified')
            return (False, f"Required highest rated {brand} hotel not found: {required_hotel_name}")
        elif constraint_key == 'hotel_star_highest_rated':
            star = constraint_data.get('hotel_star', 'specified')
            return (False, f"Required highest rated {star}-star hotel not found: {required_hotel_name}")
        elif constraint_key == 'hotel_price_range':
            price_range = constraint_data.get('price_range', 'specified')
            return (False, f"Required hotel in price range {price_range} not found: {required_hotel_name}")
        elif constraint_key == 'hotel_star_service_required':
            star = constraint_data.get('hotel_star', 'specified')
            service = constraint_data.get('required_service_cn', 'specified service')
            return (False, f"Required {star}-star hotel with {service} not found: {required_hotel_name}")
        else:
            return (False, f"Required hotel not found: {required_hotel_name}")
    return (True, None)


def _eval_restaurant_constraint(
    constraint_key: str,
    constraint_data: Dict,
    plan: Dict,
    meta: Dict,
) -> Tuple[bool, Optional[str]]:
    restaurants = _extract_restaurants_from_plan(plan)
    restaurant_names = {restaurant['name'] for restaurant in restaurants}

    required_restaurant = constraint_data.get('restaurant_name')

    if not required_restaurant:
        return (False, "No restaurant name specified in constraint data")

    if required_restaurant not in restaurant_names:
        if constraint_key == 'restaurant_cheapest_nearby_attraction':
            attraction = constraint_data.get('attraction_name', 'specified attraction')
            return (False, f"Required restaurant near {attraction} not found: {required_restaurant}")
        elif constraint_key == 'restaurant_highest_rated':
            attraction = constraint_data.get('attraction_name', 'specified attraction')
            return (False, f"Required highly rated restaurant near {attraction} not found: {required_restaurant}")
        elif constraint_key == 'restaurant_must_eat_named':
            return (False, f"Required must-eat restaurant not found: {required_restaurant}")
        elif constraint_key == 'restaurant_closest_to_attraction':
            attraction = constraint_data.get('attraction_name', 'specified attraction')
            return (False, f"Required closest restaurant to {attraction} not found: {required_restaurant}")
        elif constraint_key == 'restaurant_specific_cuisine_nearby':
            attraction = constraint_data.get('attraction_name', 'specified attraction')
            cuisine = constraint_data.get('cuisine_type', 'specified cuisine')
            return (False, f"Required {cuisine} restaurant near {attraction} not found: {required_restaurant}")
        elif constraint_key == 'restaurant_specific_tag_nearby':
            attraction = constraint_data.get('attraction_name', 'specified attraction')
            tag = constraint_data.get('required_tag_cn', 'specified tag')
            return (False, f"Required restaurant with {tag} near {attraction} not found: {required_restaurant}")
        else:
            return (False, f"Required restaurant not found: {required_restaurant}")
    return (True, None)


def _eval_attraction_constraint(
    constraint_key: str,
    constraint_data: Dict,
    plan: Dict,
    meta: Dict,
) -> Tuple[bool, Optional[str]]:
    attractions = _extract_attractions_from_plan(plan)
    attraction_names = {attr['name'] for attr in attractions}

    required_attractions = constraint_data.get('attraction_names', [])

    if not required_attractions:
        return (False, "No attraction names specified in constraint data")

    missing_attractions = []
    for required_attraction in required_attractions:
        if required_attraction not in attraction_names:
            missing_attractions.append(required_attraction)

    if missing_attractions:
        if constraint_key == 'attraction_must_visit_named':
            return (False, f"Missing required attractions: {', '.join(missing_attractions)}")
        elif constraint_key == 'attraction_all_of_type':
            attraction_type = constraint_data.get('attraction_type', 'specified')
            return (False, f"Missing {attraction_type} type attractions: {', '.join(missing_attractions)}")
        elif constraint_key == 'attraction_top_rated_must_visit':
            return (False, f"Missing top rated attractions: {', '.join(missing_attractions)}")
        elif constraint_key == 'attraction_all_free_attractions':
            return (False, f"Missing free attractions: {', '.join(missing_attractions)}")
        elif constraint_key == 'attraction_type_highest_rated':
            attraction_type = constraint_data.get('attraction_type', 'specified')
            return (False, f"Required highest rated {attraction_type} attraction not found: {', '.join(missing_attractions)}")
        else:
            return (False, f"Missing attractions: {', '.join(missing_attractions)}")
    return (True, None)


def _extract_flights_from_plan(plan: Dict) -> List[Dict]:
    flights = []

    if 'daily_plans' not in plan:
        return flights

    for day_plan in plan['daily_plans']:
        if 'activities' not in day_plan:
            continue

        for activity in day_plan['activities']:
            if activity.get('type') == 'travel_intercity_public':
                details = activity.get('details', {})
                mode = details.get('mode', '').lower()
                if mode in ['flight', '飞机', 'airplane', 'plane']:
                    flights.append({
                        'flight_no': details.get('number', ''),
                        'airline': details.get('number', ''),
                    })
    return flights


def _extract_trains_from_plan(plan: Dict) -> List[Dict]:
    trains = []

    if 'daily_plans' not in plan:
        return trains

    for day_plan in plan['daily_plans']:
        if 'activities' not in day_plan:
            continue

        for activity in day_plan['activities']:
            if activity.get('type') == 'travel_intercity_public':
                details = activity.get('details', {})
                mode = details.get('mode', '').lower()
                if mode in ['train', '火车', 'railway', '高铁', 'gaotie']:
                    trains.append({
                        'train_no': details.get('number', ''),
                    })
    return trains


def _extract_hotels_from_plan(plan: Dict) -> List[Dict]:
    hotels = []

    if 'daily_plans' not in plan:
        return hotels

    for day_plan in plan['daily_plans']:
        accommodation = day_plan.get('accommodation')
        if accommodation:
            hotels.append({
                'name': accommodation.get('name', ''),
            })
    return hotels


def _extract_restaurants_from_plan(plan: Dict) -> List[Dict]:
    restaurants = []

    if 'daily_plans' not in plan:
        return restaurants

    for day_plan in plan['daily_plans']:
        if 'activities' not in day_plan:
            continue

        for activity in day_plan['activities']:
            if activity.get('type') == 'meal':
                details = activity.get('details', {})
                restaurants.append({
                    'name': details.get('name', ''),
                })
    return restaurants


def _extract_attractions_from_plan(plan: Dict) -> List[Dict]:
    attractions = []

    if 'daily_plans' not in plan:
        return attractions

    for day_plan in plan['daily_plans']:
        if 'activities' not in day_plan:
            continue

        for activity in day_plan['activities']:
            if activity.get('type') == 'attraction':
                details = activity.get('details', {})
                attractions.append({
                    'name': details.get('name', ''),
                })
    return attractions


def _eval_budget_constraint(constraint_data: Dict, plan: Dict, meta: Dict) -> Tuple[bool, Optional[str]]:
    max_budget = constraint_data.get('max_budget')

    if max_budget is None:
        return (False, "Budget constraint missing max_budget value")

    try:
        max_budget = float(max_budget)
    except (ValueError, TypeError):
        return (False, f"Invalid max_budget value: {max_budget}")

    daily_plans = plan.get('daily_plans', [])
    if not daily_plans:
        return (False, "Plan missing daily_plans")

    transportation_cost, accommodation_cost, meals_cost, attractions_cost = calculate_costs(daily_plans, meta)
    calculated_total = transportation_cost + accommodation_cost + meals_cost + attractions_cost

    if calculated_total <= max_budget:
        return (True, None)
    else:
        breakdown = (
            f"Actual budget exceeds limit: {calculated_total:.2f} > {max_budget:.2f} "
            f"(exceeded by {calculated_total - max_budget:.2f}). "
            f"Breakdown: Transportation={transportation_cost:.2f}, "
            f"Accommodation={accommodation_cost:.2f}, "
            f"Meals={meals_cost:.2f}, "
            f"Attractions={attractions_cost:.2f}"
        )
        return (False, breakdown)
