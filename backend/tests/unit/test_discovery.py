"""Discovery normalization/selection and place-store unit tests."""

from __future__ import annotations

from app.integrations.places.normalization import (
    completeness_score,
    detect_attraction_type,
    haversine_km,
    is_valid_place_name,
    normalize_name_for_matching,
)
from app.integrations.places.overpass import normalize_element
from app.services.discovery.selection import (
    deduplicate_places,
    rank_by_interest,
    select_diverse_attractions,
)


def _overpass_element(**overrides) -> dict:
    element = {
        "type": "node",
        "id": 123456,
        "lat": 26.9239,
        "lon": 75.8267,
        "tags": {
            "name": "Hawa Mahal",
            "tourism": "attraction",
            "historic": "palace",
            "opening_hours": "Mo-Su 09:00-17:00",
            "addr:street": "Hawa Mahal Rd",
            "addr:city": "Jaipur",
            "website": "https://example.org/hawa-mahal",
            "wheelchair": "limited",
        },
    }
    element.update(overrides)
    return element


def test_normalize_overpass_element():
    place = normalize_element(_overpass_element(), 26.9124, 75.7873, "attractions")
    assert place is not None
    assert place["provider_place_id"] == "node/123456"
    assert place["provider"] == "openstreetmap"
    assert place["category"] == "attraction"
    assert place["subcategory"] == "historical"
    assert place["opening_hours"]["open"] == "09:00"
    assert place["opening_hours"]["close"] == "17:00"
    assert place["address"] == "Hawa Mahal Rd, Jaipur"
    assert place["source_attribution"] == "© OpenStreetMap contributors"
    assert place["accessibility"] == {"wheelchair": "limited"}
    assert 0 < place["data_completeness"] <= 1


def test_normalize_rejects_road_records_and_unnamed():
    road = _overpass_element(tags={"name": "Junction Road 5", "highway": "bus_stop"})
    assert normalize_element(road, 26.9, 75.8, "attractions") is None
    unnamed = _overpass_element(tags={"name": ""})
    assert normalize_element(unnamed, 26.9, 75.8, "attractions") is None


def test_normalize_restaurant_category():
    restaurant = _overpass_element(
        tags={"name": "Spice Garden", "amenity": "restaurant", "cuisine": "north_indian"},
    )
    place = normalize_element(restaurant, 26.9, 75.8, "restaurants")
    assert place is not None
    assert place["category"] == "restaurant"
    assert place["cuisine"] == "north_indian"


def test_name_validation_rules():
    assert is_valid_place_name("Albert Hall Museum")
    assert not is_valid_place_name("Bus Stop 12")
    assert not is_valid_place_name("")
    assert not is_valid_place_name("unknown")


def test_name_normalization():
    assert normalize_name_for_matching("Café & Bistro") == "cafe and bistro"


def test_haversine_sane():
    km = haversine_km(26.9124, 75.7873, 26.9855, 75.8513)
    assert 8 < km < 12  # Jaipur center to Amer Fort


def test_attraction_type_inference():
    assert detect_attraction_type("City Fort Palace", None, []) == "historical"
    assert detect_attraction_type("Rose Garden", None, []) == "nature"
    assert detect_attraction_type("Someplace", None, []) == "other"


def test_completeness_score_partial():
    score = completeness_score({"address": "x", "website": None, "phone": "1"})
    assert 0.0 < score < 0.5


def test_deduplicate_same_name_close_coordinates():
    places = [
        {"provider": "openstreetmap", "provider_place_id": "n/1", "name": "Blue Pottery",
         "category": "attraction", "latitude": 26.9, "longitude": 75.8, "data_completeness": 0.5},
        {"provider": "openstreetmap", "provider_place_id": "n/2", "name": "Blue Pottery",
         "category": "attraction", "latitude": 26.9001, "longitude": 75.8001, "data_completeness": 0.2},
        {"provider": "openstreetmap", "provider_place_id": "n/3", "name": "Blue Pottery",
         "category": "attraction", "latitude": 27.5, "longitude": 76.5, "data_completeness": 0.2},
    ]
    unique = deduplicate_places(places)
    # Near-identical duplicates merged; the far-apart one retained.
    assert len(unique) == 2


def test_diverse_selection_prefers_variety():
    places = [
        {"provider": "openstreetmap", "provider_place_id": f"n/{i}", "name": f"Temple {i}",
         "category": "attraction", "subcategory": "religious", "latitude": 26.9 + i * 0.001,
         "longitude": 75.8, "data_completeness": 0.4}
        for i in range(4)
    ] + [
        {"provider": "openstreetmap", "provider_place_id": "n/museum", "name": "City Museum",
         "category": "attraction", "subcategory": "museum", "latitude": 26.95,
         "longitude": 75.82, "data_completeness": 0.6},
    ]
    selected = select_diverse_attractions(places, limit=2)
    subcats = {s.get("subcategory") for s in selected}
    assert "museum" in subcats  # variety preferred over four temples


def test_rank_by_interest_orders_matches_first():
    from app.services.planning.interest_matching import matches_interest

    assert matches_interest({"category": "restaurant", "name": "Tandoor House"}, "food")
    assert not matches_interest({"category": "restaurant", "name": "Tandoor House"}, "history")
    assert matches_interest({"category": "attraction", "name": "Amber Fort"}, "history")

    places = [
        {"provider_place_id": "a", "name": "Random Market Hall", "category": "attraction",
         "subcategory": None, "distance_km": 1.0},
        {"provider_place_id": "b", "name": "Amber Fort", "category": "attraction",
         "subcategory": "historical", "distance_km": 5.0},
    ]
    ranked = rank_by_interest(places, ["history"])
    assert ranked[0]["provider_place_id"] == "b"


def test_place_store_upsert(db_session):
    from app.services.discovery.place_store import upsert_discovered_places

    from app.integrations.places.catalog import get_catalog_places, curated_to_discovered

    discovered = [curated_to_discovered(p, "Jaipur") for p in get_catalog_places("Jaipur")]
    mapping = upsert_discovered_places(db_session, discovered)
    assert len(mapping) == len(discovered)

    # Idempotent upsert: no duplicates on a second run.
    mapping2 = upsert_discovered_places(db_session, discovered)
    assert mapping == mapping2

    from sqlalchemy import func

    from app.models.place import Place

    count = db_session.query(func.count(Place.id)).scalar()
    assert count == len(discovered)
    row = db_session.query(Place).first()
    assert row.verification_status == "curated"
