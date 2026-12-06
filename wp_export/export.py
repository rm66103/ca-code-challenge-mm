"""Read the WordPress data from the throwaway MariaDB and write it as JSON.

The output holds WordPress facts only. Each service's import command maps them to its own models.
"""

import json
import os
import re
import time
from pathlib import Path

import pymysql

EXPORT_DIR = Path(os.environ.get("EXPORT_DIR", "/export"))
CONNECT_TIMEOUT_SECONDS = 120

# user_pass is never selected, so no WordPress password hash leaves MariaDB.
USERS_QUERY = """
    SELECT u.ID, u.user_login, u.user_email, u.user_registered, m.meta_value AS capabilities
    FROM wp_users u
    LEFT JOIN wp_usermeta m ON m.user_id = u.ID AND m.meta_key = 'wp_capabilities'
    ORDER BY u.ID
"""

# wp_capabilities is PHP-serialized, for example a:1:{s:13:"administrator";b:1;}
GRANTED_ROLE = re.compile(r's:\d+:"([^"]+)";b:1;')


def parse_roles(capabilities):
    return GRANTED_ROLE.findall(capabilities or "")


def connect():
    deadline = time.monotonic() + CONNECT_TIMEOUT_SECONDS
    while True:
        try:
            connection = pymysql.connect(
                host=os.environ.get("WP_SOURCE_HOST", "wp_source"),
                user=os.environ["WP_SOURCE_USER"],
                password=os.environ["WP_SOURCE_PASSWORD"],
                database=os.environ.get("WP_SOURCE_DATABASE", "wp"),
                cursorclass=pymysql.cursors.DictCursor,
            )
            with connection.cursor() as cursor:
                cursor.execute("SELECT COUNT(*) AS n FROM wp_users")
            return connection
        except pymysql.MySQLError:
            if time.monotonic() > deadline:
                raise
            time.sleep(2)


def export_users(connection):
    with connection.cursor() as cursor:
        cursor.execute(USERS_QUERY)
        rows = cursor.fetchall()
    return [
        {
            "id": row["ID"],
            "username": row["user_login"],
            "email": row["user_email"],
            "registered": row["user_registered"].isoformat(),
            "wp_roles": parse_roles(row["capabilities"]),
        }
        for row in rows
    ]


def write_json(name, data):
    path = EXPORT_DIR / name
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2))
    temporary.replace(path)
    return path


def main():
    connection = connect()
    try:
        users = export_users(connection)
    finally:
        connection.close()
    path = write_json("users.json", users)
    print(f"Wrote {len(users)} users to {path}")


if __name__ == "__main__":
    main()
