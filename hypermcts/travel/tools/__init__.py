import csv
import json
from functools import cached_property
from pathlib import Path

from .places import attractions, hotels, location, restaurant, restaurants, road
from .transport import routes


class TravelTools:
    def __init__(self, case_dir: Path, language: str):
        if language not in {"en", "zh"}:
            raise ValueError("Travel supports en and zh")
        self.language = language
        self.case_dir = Path(case_dir)
        if not self.case_dir.is_dir():
            raise FileNotFoundError("Missing travel case directory")
        path = Path(__file__).with_name(f"tool_schema_{language}.json")
        self.schemas = json.loads(path.read_text(encoding="utf-8"))
        self.parameters = {
            item["function"]["name"]: item["function"]["parameters"] for item in self.schemas
        }
        self.tables = {}
        for category in ("trains", "flights", "hotels", "attractions", "restaurants", "locations"):
            filename = "locations_coords" if category == "locations" else category
            source = self.case_dir / category / f"{filename}.csv"
            if source.is_file():
                with source.open(encoding="utf-8-sig", newline="") as stream:
                    self.tables[category] = list(csv.DictReader(stream))
            else:
                self.tables[category] = []

    @cached_property
    def roads(self):
        path = self.case_dir / "transportation" / "distance_matrix.csv"
        if not path.is_file():
            return {}
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return {
                (row["origin"], row["destination"]): road(row)
                for row in csv.DictReader(stream)
            }

    def query(self, name: str, params: dict):
        schema = self.parameters[name]
        if not isinstance(params, dict) or set(schema["required"]) - params.keys():
            raise ValueError("Missing required arguments")
        args = {k: v for k, v in params.items() if k in schema["properties"]}
        if name in ("query_train_info", "query_flight_info"):
            mode = "train" if name == "query_train_info" else "flight"
            return routes(self.tables[mode + "s"], mode, self.language, **args)
        if name == "query_hotel_info":
            return hotels(self.tables["hotels"], **args)
        if name == "recommend_attractions":
            return attractions(self.tables["attractions"], **args)
        if name == "query_attraction_details":
            return next(
                (r for r in self.tables["attractions"] if r["attraction_name"] == args["attraction_name"]),
                {},
            )
        if name == "recommend_restaurants":
            return restaurants(self.tables["restaurants"], **args)
        if name == "query_restaurant_details":
            return next(
                (restaurant(r) for r in self.tables["restaurants"]
                 if r["restaurant_name"] == args["restaurant_name"]),
                {},
            )
        if name == "search_location":
            return location(self.tables["locations"], **args)
        if name == "query_road_route_info":
            return self.roads.get((args["origin"], args["destination"]), {})
        raise ValueError("Unknown tool")

    def call(self, name: str, arguments: str | dict) -> str:
        try:
            params = json.loads(arguments) if isinstance(arguments, str) else arguments
            results = self.query(name, params)
            if name == "query_train_info":
                results = [[route] for route in results]
        except (KeyError, TypeError, ValueError):
            results = {"error": "Invalid tool name or arguments"}
        return json.dumps(results, ensure_ascii=False)
