from collections import defaultdict


def routes(rows, mode, language, origin, destination, depDate, seatClassName=""):
    grouped = defaultdict(list)
    for row in rows:
        if (row["origin_city"], row["destination_city"], row["dep_date"]) == (
            origin, destination, depDate
        ):
            grouped[row["route_index"]].append(row)

    result = []
    for key in sorted(grouped):
        segments = sorted(grouped[key], key=lambda row: int(row["segment_index"]))
        if seatClassName and any(s["seat_class"] != seatClassName for s in segments):
            continue
        route = {"price": float(segments[0]["price"] or 0)}
        for index, row in enumerate(segments, 1):
            label = f"第{index}段" if language == "zh" else f"Segment {index}"
            seats = "剩余票数量" if language == "zh" else "Remaining Seats"
            available = "充足" if language == "zh" else "Available"
            segment = {
                "arrCityName": row["destination_city"],
                "arrStationCode": row["arr_station_code"],
                "arrStationName": row["arr_station_name"],
                "depCityName": row["origin_city"],
                "depStationCode": row["dep_station_code"],
                "depStationName": row["dep_station_name"],
                "duration": int(row["duration"]),
                "arrDateTime": row["arr_datetime"],
                "depDateTime": row["dep_datetime"],
                "marketingTransportName": row["train_type" if mode == "train" else "airline"],
                "marketingTransportNo": row[f"{mode}_no"],
                "seatClassName": row["seat_class"],
                seats: row["seat_status"] or available,
            }
            if mode == "flight":
                segment.update(
                    equipSize=row["equip_size"],
                    equipType=row["equip_type"],
                    manufacturer=row["manufacturer"],
                )
            elif index > 1:
                previous_stop = segments[index - 2]["arr_station_name"]
                suffix = "站" if language == "zh" else " Station"
                segment["depCityName"] = previous_stop.removesuffix(suffix)
            route[label] = segment
        result.append(route)
    return result
