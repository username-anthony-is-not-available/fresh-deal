
import math
from typing import Optional, Tuple, List, Dict, Any


class GeospatialService:
    # FSA coordinate mapping covering Montreal, Quebec regions, and major Canadian cities.
    FSA_MAPPING = {
        # Montreal & Greater Montreal
        "H4T": (45.4954, -73.6798),
        "H4B": (45.4600, -73.6300),
        "H2X": (45.5100, -73.5700),
        "H3G": (45.4975, -73.5786),
        "H1A": (45.6800, -73.5000),
        "H4E": (45.4542, -73.5855),
        "H3Z": (45.4852, -73.5960),
        "H2L": (45.5190, -73.5564),
        "H2Y": (45.5048, -73.5536),
        "H3A": (45.5028, -73.5735),
        "H3B": (45.4995, -73.5686),
        "H2S": (45.5356, -73.6064),
        "H1Y": (45.5450, -73.5740),
        "H7N": (45.5650, -73.7150),  # Laval
        "J4K": (45.5236, -73.5162),  # Longueuil
        "J7Y": (45.7750, -74.0000),  # Saint-Jérôme
        # Quebec City & Gatineau
        "G1R": (46.8139, -71.2080),
        "G1V": (46.7830, -71.2800),
        "J8X": (45.4287, -75.7155),
        # Ottawa & Toronto (ON)
        "K1P": (45.4215, -75.6972),
        "K1N": (45.4300, -75.6850),
        "M5V": (43.6426, -79.3871),
        "M5S": (43.6629, -79.3957),
        "M4W": (43.6790, -79.3840),
        "M6J": (43.6490, -79.4200),
        # Western & Atlantic Canada
        "V6B": (49.2827, -123.1207),  # Vancouver
        "V5K": (49.2810, -123.0400),
        "T2P": (51.0447, -114.0719),  # Calgary
        "T5J": (53.5461, -113.4938),  # Edmonton
        "R3C": (49.8951, -97.1384),   # Winnipeg
        "B3J": (44.6488, -63.5752),   # Halifax
    }

    @classmethod
    def get_coordinates(cls, postal_code: str) -> Optional[Tuple[float, float]]:
        """
        Returns (latitude, longitude) for a given Canadian postal code.
        Uses the FSA (first 3 characters) for approximation.
        """
        if not postal_code:
            return None

        fsa = postal_code.replace(" ", "")[:3].upper()
        return cls.FSA_MAPPING.get(fsa)

    @classmethod
    def get_store_coordinates(cls, store: Any) -> Tuple[Optional[float], Optional[float]]:
        """Return explicit store lat/lon if stored, otherwise resolve via FSA."""
        lat = getattr(store, "latitude", None)
        lon = getattr(store, "longitude", None)
        if lat is not None and lon is not None:
            return float(lat), float(lon)
        coords = cls.get_coordinates(getattr(store, "postal_code", "") or "")
        if coords:
            return coords
        return None, None

    @classmethod
    def list_nearby_stores(
        cls,
        stores: List[Any],
        postal_code: Optional[str] = None,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        radius_km: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Enrich stores with coordinates and optional distance from user coordinates/postal code."""
        origin: Optional[Tuple[float, float]] = None
        if lat is not None and lon is not None:
            origin = (float(lat), float(lon))
        elif postal_code:
            origin = cls.get_coordinates(postal_code)

        enriched: List[Dict[str, Any]] = []
        for s in stores:
            s_lat, s_lon = cls.get_store_coordinates(s)
            dist: Optional[float] = None
            if origin is not None and s_lat is not None and s_lon is not None:
                dist = round(cls.calculate_distance(origin[0], origin[1], s_lat, s_lon), 2)
                if radius_km is not None and dist > radius_km:
                    continue

            enriched.append({
                "id": s.id,
                "name": s.name,
                "chain": s.chain,
                "postal_code": s.postal_code,
                "address": s.address,
                "latitude": s_lat,
                "longitude": s_lon,
                "distance_km": dist,
                "is_stale": bool(getattr(s, "is_stale", False)),
            })

        enriched.sort(
            key=lambda item: (
                item["distance_km"] if item["distance_km"] is not None else float("inf"),
                item["name"],
            )
        )
        return enriched

    @staticmethod
    def calculate_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculates the Haversine distance between two points in kilometers.
        """
        R = 6371.0  # Earth radius in km

        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat / 2) ** 2 +
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return R * c

    @classmethod
    def get_distance_between_postal_codes(cls, pc1: str, pc2: str) -> Optional[float]:
        """
        Calculates distance between two postal codes in kilometers.
        Returns None if coordinates cannot be found for either.
        """
        coords1 = cls.get_coordinates(pc1)
        coords2 = cls.get_coordinates(pc2)

        if not coords1 or not coords2:
            return None

        return cls.calculate_distance(coords1[0], coords1[1], coords2[0], coords2[1])

    @classmethod
    def calculate_trip_travel_penalty(
        cls,
        store_postal_codes: list[str],
        user_postal_code: str = None,
        base_cost_per_km: float = 0.50,
        fixed_stop_cost: float = 3.50,
    ) -> float:
        """
        Calculates travel penalty based on the number of store stops and distance.
        Each additional store beyond the first incurs fixed_stop_cost + distance cost.
        """
        if not store_postal_codes or len(store_postal_codes) <= 1:
            return 0.0

        extra_stops = len(store_postal_codes) - 1
        penalty = extra_stops * fixed_stop_cost

        if user_postal_code:
            total_km = 0.0
            prev_pc = user_postal_code
            for s_pc in store_postal_codes:
                d = cls.get_distance_between_postal_codes(prev_pc, s_pc)
                if d is not None:
                    total_km += d
                prev_pc = s_pc
            d_return = cls.get_distance_between_postal_codes(prev_pc, user_postal_code)
            if d_return is not None:
                total_km += d_return
            penalty += total_km * base_cost_per_km

        return round(penalty, 2)

