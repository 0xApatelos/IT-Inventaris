"""Search, filters, sorting allowlist, pagination behavior."""

from conftest import create_asset, create_location


def _seed(client, n=25):
    location = create_location(client, name="Seed Loc")
    for i in range(1, n + 1):
        create_asset(
            client,
            asset_tag=f"IT-L-{i:03d}",
            name=f"Device {i:02d}",
            category="Laptop" if i % 2 else "Monitor",
            location_id=location["id"],
            condition="good" if i % 3 else "fair",
        )
    return location


def test_default_pagination_envelope(client):
    _seed(client)
    response = client.get("/api/assets")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 25
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total_pages"] == 2
    assert len(body["items"]) == 20


def test_second_page_and_beyond_range(client):
    _seed(client)
    page2 = client.get("/api/assets", params={"page": 2}).json()
    assert len(page2["items"]) == 5

    page3 = client.get("/api/assets", params={"page": 3}).json()
    assert page3["items"] == []  # beyond range: empty page, meta preserved
    assert page3["total"] == 25


def test_pagination_limits(client):
    _seed(client)
    assert len(client.get("/api/assets", params={"page_size": 50}).json()["items"]) == 25
    assert client.get("/api/assets", params={"page_size": 101}).status_code == 422
    assert client.get("/api/assets", params={"page": 0}).status_code == 422
    assert client.get("/api/assets", params={"page": "abc"}).status_code == 422


def test_sorting_allowlist_and_order(client):
    _seed(client)
    asc = client.get("/api/assets", params={"sort": "asset_tag", "order": "asc"}).json()
    assert asc["items"][0]["asset_tag"] == "IT-L-001"

    desc = client.get("/api/assets", params={"sort": "asset_tag", "order": "desc"}).json()
    assert desc["items"][0]["asset_tag"] == "IT-L-025"

    invalid = client.get("/api/assets", params={"sort": "hacky_column"})
    assert invalid.status_code == 422


def test_search_matches_tag_name_and_serial(client):
    _seed(client)
    extra = create_location(client, name="Search Loc")
    create_asset(
        client,
        asset_tag="IT-X-999",
        name="Laser Cutter",
        location_id=extra["id"],
        serial_number="SN-SEARCH-42",
    )

    assert client.get("/api/assets", params={"q": "IT-X-999"}).json()["total"] == 1
    assert client.get("/api/assets", params={"q": "laser cutter"}).json()["total"] == 1
    assert client.get("/api/assets", params={"q": "SN-SEARCH-42"}).json()["total"] == 1
    assert client.get("/api/assets", params={"q": "device 05"}).json()["total"] == 1


def test_search_wildcards_are_escaped(client):
    # If % and _ were not escaped, these searches would match more rows.
    location = create_location(client, name="Escape Loc")
    create_asset(
        client, asset_tag="IT-PCT-1", location_id=location["id"], serial_number="SPECIAL%VALUE"
    )
    create_asset(
        client, asset_tag="IT-PCT-2", location_id=location["id"], serial_number="SPECIALZVALUE"
    )
    create_asset(client, asset_tag="IT-US-1", location_id=location["id"], serial_number="SN_TEST_1")
    create_asset(client, asset_tag="IT-US-2", location_id=location["id"], serial_number="SNZTESTZ1")

    assert client.get("/api/assets", params={"q": "SPECIAL%VALUE"}).json()["total"] == 1
    assert client.get("/api/assets", params={"q": "SN_TEST_1"}).json()["total"] == 1


def test_filters(client):
    _seed(client)
    assert client.get("/api/assets", params={"status": "available"}).json()["total"] == 25

    fair = client.get("/api/assets", params={"condition": "fair"}).json()
    assert fair["total"] == sum(1 for i in range(1, 26) if i % 3 == 0)

    monitors = client.get("/api/assets", params={"category": "Monitor"}).json()
    assert monitors["total"] == sum(1 for i in range(1, 26) if i % 2 == 0)

    combined = client.get("/api/assets", params={"category": "Laptop", "condition": "good"}).json()
    expected = sum(1 for i in range(1, 26) if i % 2 == 1 and i % 3 != 0)
    assert combined["total"] == expected

    assert client.get("/api/assets", params={"condition": "broken"}).status_code == 422


def test_facets_return_distinct_categories(client):
    _seed(client)
    response = client.get("/api/assets/facets")
    assert response.status_code == 200
    assert response.json()["categories"] == ["Laptop", "Monitor"]
