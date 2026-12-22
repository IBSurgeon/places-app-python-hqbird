import os
import simplejson as json
from flask import request
from flask import Blueprint
from dotenv import load_dotenv
from firebird.driver import connect, driver_config

load_dotenv()

locations = Blueprint('locations', __name__)

# Optional: the full path of the HQbird client library (fbclient.dll, libfbclient.so).
# Set it when the library is not in the default search path.
if os.getenv("FB_CLIENT_LIBRARY"):
    driver_config.fb_client_library.value = os.getenv("FB_CLIENT_LIBRARY")


def get_connection():
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT")
    database = os.getenv("DB_NAME")

    # Without DB_HOST the driver opens the database file directly (embedded mode)
    if host:
        database = (host + "/" + port if port else host) + ":" + database

    return connect(database,
                   user=os.getenv("DB_USER"),
                   password=os.getenv("DB_PASS"),
                   charset="UTF8")


def fetch_rows(cur):
    # Firebird keeps the case of a column alias only when the alias is in double quotes
    row_headers = [x[0] for x in cur.description]
    return [dict(zip(row_headers, row)) for row in cur.fetchall()]


def json_list(text):
    # JSON_QUERY returns the array as text. The client needs a JSON array.
    return json.loads(text) if text else []


def response(data):
    return json.dumps(data), 200, {'ContentType': 'application/json'}


@locations.route('/api/locations', methods=['GET', 'POST', 'PUT', 'DELETE'])
def index():
    json_data = []

    with get_connection() as conn:
        cur = conn.cursor()

        if request.method == 'GET':
            query = "select id as \"id\", name as \"name\", type as \"type\", " \
                    "longitude as \"longitude\", latitude as \"latitude\", " \
                    "case when type = 'R' then (case when json_length(attr, '$.favorites') " \
                    "is not null then json_length(attr, '$.favorites') else 0 end) || ' favorite meals' " \
                    "when type = 'A' then (case when json_value(attr, '$.lastVisitDate') is not null " \
                    "then json_value(attr, '$.lastVisitDate') else 'N/A' end) " \
                    "when type = 'S' then (case when json_length(attr, '$.events') is not null " \
                    "then json_length(attr, '$.events') else 0 end) || ' events' end as \"description\" " \
                    "from locations"
            cur.execute(query)
            json_data = fetch_rows(cur)

        if request.method == 'POST':
            name = request.json['name']
            description = request.json['description']
            type = request.json['type']
            latitude = request.json['latitude']
            longitude = request.json['longitude']
            attr = request.json['attr']
            query = "insert into locations (name, description, type, latitude, longitude, attr) " \
                    "values (?, ?, ?, ?, ?, json_compact(?))"
            cur.execute(query, (name, description, type, latitude, longitude, attr))
            conn.commit()
            json_data = {'success': True}

    return response(json_data)


@locations.route('/api/locations/restaurant', methods=['GET'])
def get_restaurant():
    id = request.args.get('id')
    query = "select " \
            "name as \"name\", " \
            "json_value(attr,'$.details.foodType') as \"foodType\", " \
            "json_value(attr,'$.details.menu') as \"menu\", " \
            "json_query(attr,'$.favorites') as \"favorites\" " \
            "from locations " \
            "where id = ?"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, [id])
        json_obj = fetch_rows(cur)[0]

    json_obj['favorites'] = json_list(json_obj['favorites'])
    return response(json_obj)


@locations.route('/api/locations/restaurant/favorites', methods=['POST'])
def add_restaurant_favorite():
    id = request.json['locationId']
    details = request.json['details']
    query = "update locations set attr = json_array_append(attr, '$.favorites', json_compact(?)) where id = ?"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, [details, id])
        conn.commit()

    return response({'success': True})


@locations.route('/api/locations/sportsvenue', methods=['GET'])
def get_sportsvenue():
    id = request.args.get('id')
    query = "select " \
            "name as \"name\", " \
            "json_value(attr,'$.details.yearOpened') as \"yearOpened\", " \
            "json_value(attr,'$.details.capacity') as \"capacity\", " \
            "json_query(attr,'$.events') as \"events\" " \
            "from locations " \
            "where id = ?"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, [id])
        json_obj = fetch_rows(cur)[0]

    json_obj['events'] = json_list(json_obj['events'])
    return response(json_obj)


@locations.route('/api/locations/sportsvenue/events', methods=['POST'])
def add_sportsvenue_event():
    id = request.json['locationId']
    details = request.json['details']
    query = "update locations set attr = json_array_append(attr, '$.events', json_compact(?)) where id = ?"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, [details, id])
        conn.commit()

    return response({'success': True})


@locations.route('/api/locations/attractions', methods=['PUT'])
def attractions():
    locationId = request.args.get('id')
    lastVisitDate = request.args.get('dt')
    query = "update locations set attr = json_set(attr,'$.lastVisitDate', ?) where id = ?"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(query, [lastVisitDate, locationId])
        conn.commit()

    return response({'success': True})
