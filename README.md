# Places

**Places** is a web application that records your favorite locations. It keeps structured (relational) data and semi-structured (JSON) data in one table of a [Firebird](https://firebirdsql.org/) database. The JSON functions come from HQbird 5 with SQL/JSON support.

This repository is a port of the MariaDB sample [places-app-python](https://github.com/mariadb-developers/places-app-python). The section [What changed in the port](#port) shows how small the difference is.

<p align="center" spacing="10">
    <kbd>
        <img src="media/map.png" />
    </kbd>
</p>

This application has two parts:

* Client
    - a web UI that calls the REST endpoints of the API app (see below).
    - a React.js project in the [client](src/client) folder (a git submodule, not changed by the port).
* API
    - uses [firebird-driver](https://github.com/FirebirdSQL/python3-driver) to connect to Firebird.
    - a Python (Flask) project in the [api](src/api) folder.

# Table of Contents
1. [Requirements](#requirements)
2. [Prepare the database](#database)
3. [Get the code](#code)
4. [Configure, build and run the apps](#app)
5. [Tests](#tests)
6. [What changed in the port](#port)
7. [JSON data models](#data-models)
8. [License](#license)

## Requirements <a name="requirements"></a>

* HQbird 5 with SQL/JSON support (server and client library `fbclient`)
* [Python (v. 3.8+)](https://www.python.org/downloads/)
* [Node.js](https://nodejs.org/) and NPM (for the Client/UI app)
* A [Google Maps API key](https://developers.google.com/maps/documentation/javascript/get-api-key) (for the Client/UI app)

## 1.) Prepare the database <a name="database"></a>

The application has two variants of its SQL statements (see [What changed in the port](#port)):

* `mysql` (default): the same functions as for MariaDB. The functions `JSON_LENGTH` and `JSON_COMPACT` need the parameter `JsonExtensions`.
* `standard`: the standard SQL/JSON functions. This variant does not need the parameter.

For the default variant, set the parameter in `firebird.conf` for all databases:

```
JsonExtensions = true
```

or in `databases.conf` for one database:

```
places = /data/places.fdb
{
	JsonExtensions = true
}
```

Restart the server after a change of `firebird.conf`.

Create the database and load the schema and the data with `isql`:

```
$ isql -user SYSDBA -password <password>
SQL> create database 'localhost:/data/places.fdb' default character set utf8;
SQL> in data/places.sql;
SQL> select count(*) from locations;
```

The last statement returns 14.

## 2.) Get the code <a name="code"></a>

```bash
$ git clone https://github.com/IBSurgeon/places-app-python-hqbird.git
$ cd places-app-python-hqbird
$ git submodule update --init --recursive
```

The second command gets the [client application](https://github.com/mariadb-developers/places-app-client).

## 3.) Configure, build and run the apps <a name="app"></a>

### a.) Configure the API app

Copy [src/api/.env.example](src/api/.env.example) to `src/api/.env` and set your values:

```
DB_HOST=localhost
DB_PORT=3050
DB_USER=SYSDBA
DB_PASS=<password>
DB_NAME=/data/places.fdb
```

`DB_NAME` is the path of the database on the server or its alias. To use the standard SQL/JSON functions, add `JSON_SQL=standard`. If the client library is not in the default search path, set `FB_CLIENT_LIBRARY` to the full path of `fbclient.dll` or `libfbclient.so`.

### b.) Create and activate a Python virtual environment

In [src/api](src/api):

```bash
$ python3 -m venv venv
$ . venv/bin/activate
```

On Windows: `venv\Scripts\activate`.

### c.) Install the Python packages

```bash
$ pip3 install -r requirements.txt
```

### d.) Run the API app

In [src/api](src/api):

```bash
$ python3 api.py
```

The API listens on http://localhost:8080. Do a quick check:

```bash
$ curl http://localhost:8080/api/locations
```

### e.) Build and run the Client app

In [src/client](src/client):

1. Add the file `.env` with your Google Maps key:

    ```
    REACT_APP_GOOGLE_API_KEY=<google_api_key_here>
    ```

2. Install the packages and start the client:

    ```bash
    $ npm install
    $ npm start
    ```

The client uses `react-scripts` 3.2. On Node.js 17 or later, set `NODE_OPTIONS=--openssl-legacy-provider` before `npm start`.

The client opens http://localhost:3000 and sends the API calls to http://localhost:8080.

## Tests <a name="tests"></a>

The tests in [tests/test_api.py](tests/test_api.py) create a database, load [data/places.sql](data/places.sql) and call each endpoint of the API.

```bash
$ pip3 install pytest
$ export PLACES_TEST_DB=/data/places_test.fdb
$ python3 -m pytest tests
```

The tests create and drop the database file `PLACES_TEST_DB`. Each test runs two times: with the variant `mysql` and with the variant `standard`. The parameter `JsonExtensions = true` must be active for this file. Without the parameter, run only the standard variant: `export PLACES_TEST_SQL=standard`.

The tests read `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASS` and `FB_CLIENT_LIBRARY` from the environment.

## What changed in the port <a name="port"></a>

**SQL statements of the application, variant `mysql`.** Five of the six statements have the same text as for MariaDB. One statement has one change:

| MariaDB | Firebird |
| --- | --- |
| `concat(json_length(attr, '$.favorites'), ' favorite meals')` | `json_length(attr, '$.favorites') \|\| ' favorite meals'` |

These calls work without a change: `JSON_VALUE`, `JSON_QUERY`, `JSON_LENGTH`, `JSON_COMPACT(?)`, `JSON_ARRAY_APPEND(attr, '$.favorites', JSON_COMPACT(?))`, `JSON_SET(attr, '$.lastVisitDate', ?)`.

**Schema** ([data/places.sql](data/places.sql)):

| MariaDB | Firebird |
| --- | --- |
| `INT unsigned NOT NULL AUTO_INCREMENT` | `INT GENERATED BY DEFAULT AS IDENTITY` |
| `longtext CHARACTER SET utf8mb4` | `BLOB SUB_TYPE TEXT CHARACTER SET UTF8` |
| `CHECK (json_valid(attr))` | `CHECK (attr IS JSON)`. `json_valid(attr)` also works with `JsonExtensions = true` |
| one `INSERT` with 14 rows | 14 `INSERT` statements |

**Python code** ([src/api/locations.py](src/api/locations.py)):

* The connector `mariadb` became `firebird-driver`. The parameter marker `?` is the same.
* Each column has an alias in double quotes (`as "foodType"`). Firebird changes a name without quotes to upper case.
* Each `INSERT` and `UPDATE` has a `commit()`. Each request closes its connection.
* The API returns `favorites` and `events` as JSON arrays. The client needs arrays, and `JSON_QUERY` returns text.

**SQL statements of the application, variant `standard`.** Set `JSON_SQL=standard` in `src/api/.env`. The application then uses the standard SQL/JSON functions and does not need `JsonExtensions`. The two variants are in the dictionary `QUERIES` of [src/api/locations.py](src/api/locations.py):

| Variant `mysql` | Variant `standard` |
| --- | --- |
| `json_length(attr, '$.favorites')` | `json_value(attr, '$.favorites.size()' returning int)` |
| `case when x is not null then x else 0 end` | `coalesce(x, 0)` |
| `json_array_append(attr, '$.favorites', json_compact(?))` | `json_modify(attr, '$.favorites', append cast(? as varchar(1000)) format json)` |
| `json_set(attr, '$.lastVisitDate', ?)` | `json_modify(attr, '$.lastVisitDate', update cast(? as varchar(20)))` |
| `json_compact(?)` in the `INSERT` | `?`. The constraint `CHECK (attr IS JSON)` rejects a text that is not JSON |

`JSON_VALUE` and `JSON_QUERY` are the same in the two variants. `JSON_MODIFY` is an extension, it is not in the SQL standard.

## JSON data models <a name="data-models"></a>

Below are samples of the data model for each location type.

**Attraction (A)**
```json
{
   "category":"Landmark",
   "lastVisitDate":"11/5/2019"
}
```

**Restaurant (R)**
```json
{
   "details":{
      "foodType":"Pizza",
      "menu":"www.giodanos.com/menu"
   },
   "favorites":[
      {
         "description":"Classic Chicago",
         "price":24.99
      },
      {
         "description":"Salad",
         "price":9.99
      }
   ]
}
```

**Sports Venue (S)**
```json
{
   "details":{
      "yearOpened":1994,
      "capacity":23500
   },
   "events":[
      {
         "date":"10/18/2019",
         "description":"Bulls vs Celtics"
      },
      {
         "date":"10/21/2019",
         "description":"Bulls vs Lakers"
      }
   ]
}
```

## License <a name="license"></a>
[![License](https://img.shields.io/badge/License-MIT-blue.svg?style=plastic)](https://opensource.org/licenses/MIT)

The original application and the sample data are the work of the MariaDB developers team: [places-app-python](https://github.com/mariadb-developers/places-app-python), [mariadb-json-quickstart](https://github.com/mariadb-developers/mariadb-json-quickstart).
