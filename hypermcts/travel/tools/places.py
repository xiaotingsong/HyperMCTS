def hotels(rows, destination, checkinDate, checkoutDate, hotelStar="", hotelBrands=""):
    if checkoutDate <= checkinDate:
        raise ValueError("Invalid stay dates")
    results = []
    for row in rows:
        if row["city"] != destination:
            continue
        if hotelStar and row["hotel_star"] != str(hotelStar):
            continue
        if hotelBrands and row["brand"] != hotelBrands:
            continue
        result = {
            "name": row["name"],
            "address": row["address"],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "decorationTime": row["decoration_time"],
            "hotelStar": row["hotel_star"],
            "price": row["price"],
            "score": row["score"],
            "brand": row["brand"],
        }
        if row.get("services"):
            result["services"] = row["services"].split(";")
        results.append(result)
    return results


def attractions(rows, city, attraction_type=""):
    return [
        row for row in rows
        if row["city"] == city and (not attraction_type or row["attraction_type"] == attraction_type)
    ]


def restaurant(row):
    result = {
        "name": row["restaurant_name"],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "price_per_person": row["price_per_person"],
        "cuisine": row["cuisine"],
        "opening_time": row["opening_time"],
        "closing_time": row["closing_time"],
        "nearby_attraction_name": row["nearby_attraction_name"],
        "rating": row["rating"],
    }
    if row.get("tags"):
        result["tags"] = row["tags"].split(";")
    return result


def restaurants(rows, latitude, longitude):
    return [
        restaurant(row) for row in rows
        if row["query_latitude"] == latitude and row["query_longitude"] == longitude
    ]


def location(rows, place_name):
    for row in rows:
        if row.get("poi_name", row.get("place_name")) == place_name:
            return {
                "place_name": place_name,
                "latitude": row["latitude"],
                "longitude": row["longitude"],
            }
    return {}


def road(row):
    return {
        "origin": row["origin"],
        "destination": row["destination"],
        "distance_in_meters": int(row["distance_meters"]),
        "duration_in_minutes": int(row["duration_minutes"]),
        "cost": int(row["cost"]),
    }
