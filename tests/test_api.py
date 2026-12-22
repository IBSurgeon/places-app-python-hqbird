"""Tests of the Places API on Firebird (HQbird 5 with SQL/JSON support).

Set the environment before the run:

  PLACES_TEST_DB     path of a database file for the tests. The tests create it and drop it.
  DB_HOST, DB_PORT   server address. Leave DB_HOST empty to use the embedded mode.
  DB_USER, DB_PASS   user and password
  FB_CLIENT_LIBRARY  optional, full path of the client library
  PLACES_TEST_SQL    optional, the variants of the SQL statements to run: "mysql,standard" (default)

Each test runs for each variant. The variant "mysql" needs the parameter JsonExtensions = true
(firebird.conf or databases.conf). The variant "standard" does not need it.

Run:  python -m pytest tests
"""
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DB = os.getenv("PLACES_TEST_DB")

if not TEST_DB:
    pytest.skip("PLACES_TEST_DB is not set", allow_module_level=True)

os.environ["DB_NAME"] = TEST_DB
os.environ.setdefault("DB_USER", "SYSDBA")
sys.path.insert(0, os.path.join(ROOT, "src", "api"))

import flask
from firebird.driver import connect, create_database
import locations as api

KEYS = {"id", "name", "type", "longitude", "latitude", "description"}
VARIANTS = [v.strip() for v in os.getenv("PLACES_TEST_SQL", "mysql,standard").split(",") if v.strip()]


def dsn():
    host, port = os.getenv("DB_HOST"), os.getenv("DB_PORT")
    if not host:
        return TEST_DB
    return (host + "/" + port if port else host) + ":" + TEST_DB


def script_statements():
    text = open(os.path.join(ROOT, "data", "places.sql"), encoding="utf-8").read()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return [s.strip() for s in re.split(r";\s*\n", text) if s.strip()]


@pytest.fixture(scope="module", params=VARIANTS)
def client(request):
    os.environ["JSON_SQL"] = request.param
    args = dict(user=os.getenv("DB_USER"), password=os.getenv("DB_PASS"))
    try:
        connect(dsn(), **args).drop_database()
    except Exception:
        pass

    with create_database(dsn(), charset="UTF8", **args) as conn:
        cur = conn.cursor()
        for statement in script_statements():
            if statement.lower() == "commit":
                conn.commit()
            else:
                cur.execute(statement)
        if conn.main_transaction.is_active():
            conn.commit()

    app = flask.Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(api.locations)
    yield app.test_client()

    connect(dsn(), **args).drop_database()


def get(client, url):
    res = client.get(url)
    assert res.status_code == 200
    return json.loads(res.data)


def by_name(client):
    return {row["name"]: row for row in get(client, "/api/locations")}


def test_list(client):
    rows = get(client, "/api/locations")
    assert len(rows) == 14
    assert all(set(row) == KEYS for row in rows)

    places = {row["name"]: row for row in rows}
    assert places["The Scout"]["description"] == "1 favorite meals"
    assert places["Sunda"]["description"] == "0 favorite meals"
    assert places["The Publican"]["description"] == "5 favorite meals"
    assert places["Willis Tower"]["description"] == "11/11/2019"
    assert places["United Center"]["description"] == "4 events"
    assert places["United Center"]["type"] == "S"
    assert places["United Center"]["latitude"] == 41.880691
    assert places["United Center"]["longitude"] == -87.674176


def test_restaurant(client):
    place = get(client, "/api/locations/restaurant?id=%d" % by_name(client)["Giordanos"]["id"])
    assert set(place) == {"name", "foodType", "menu", "favorites"}
    assert place["name"] == "Giordanos"
    assert place["foodType"] == "Pizza"
    assert place["menu"] == "http://www.giordanos.com/menu"
    assert place["favorites"] == [{"description": "Chicago Classic", "price": "$24.99"},
                                  {"description": "Salad", "price": "$9.99"}]


def test_sportsvenue(client):
    place = get(client, "/api/locations/sportsvenue?id=%d" % by_name(client)["United Center"]["id"])
    assert set(place) == {"name", "yearOpened", "capacity", "events"}
    assert place["yearOpened"] == "1994"
    assert place["capacity"] == "23500"
    assert len(place["events"]) == 4
    assert place["events"][0] == {"date": "10/18/2019", "description": "Bulls vs Celtics"}


def test_add_location(client):
    attr = json.dumps({"details": {"foodType": "Thai", "menu": "http://example.com"}, "favorites": []}, indent=4)
    res = client.post("/api/locations", json={
        "name": "New place", "description": "A test place", "type": "R",
        "latitude": 41.5, "longitude": -87.5, "attr": attr})
    assert res.status_code == 200 and json.loads(res.data) == {"success": True}

    row = by_name(client)["New place"]
    assert row["description"] == "0 favorite meals"
    place = get(client, "/api/locations/restaurant?id=%d" % row["id"])
    assert place["foodType"] == "Thai" and place["favorites"] == []

    # The variant "mysql" removes the white space with JSON_COMPACT
    with connect(dsn(), user=os.getenv("DB_USER"), password=os.getenv("DB_PASS"), charset="UTF8") as conn:
        cur = conn.cursor()
        cur.execute("select attr from locations where id = ?", [row["id"]])
        stored = cur.fetchone()[0]

    assert json.loads(stored) == json.loads(attr)
    if os.environ["JSON_SQL"] == "mysql":
        assert stored == '{"details":{"foodType":"Thai","menu":"http://example.com"},"favorites":[]}'


def test_add_location_bad_json(client):
    with pytest.raises(Exception):
        client.post("/api/locations", json={
            "name": "Bad place", "description": None, "type": "A",
            "latitude": 1, "longitude": 1, "attr": "{bad"})
    assert "Bad place" not in by_name(client)


def test_add_favorite(client):
    id = by_name(client)["Sunda"]["id"]
    details = json.dumps({"description": "Sushi", "price": "$15.00"})
    res = client.post("/api/locations/restaurant/favorites", json={"locationId": id, "details": details})
    assert res.status_code == 200

    place = get(client, "/api/locations/restaurant?id=%d" % id)
    assert place["favorites"] == [{"description": "Sushi", "price": "$15.00"}]
    assert by_name(client)["Sunda"]["description"] == "1 favorite meals"


def test_add_event(client):
    id = by_name(client)["Soldier Field"]["id"]
    details = json.dumps({"date": "12/22/2026", "description": "Bears vs Packers"})
    res = client.post("/api/locations/sportsvenue/events", json={"locationId": id, "details": details})
    assert res.status_code == 200

    place = get(client, "/api/locations/sportsvenue?id=%d" % id)
    assert len(place["events"]) == 3
    assert place["events"][-1] == {"date": "12/22/2026", "description": "Bears vs Packers"}
    assert by_name(client)["Soldier Field"]["description"] == "3 events"


def test_update_last_visit(client):
    id = by_name(client)["Cloud Gate"]["id"]
    res = client.put("/api/locations/attractions?id=%d&dt=12/22/2026" % id)
    assert res.status_code == 200
    assert by_name(client)["Cloud Gate"]["description"] == "12/22/2026"
