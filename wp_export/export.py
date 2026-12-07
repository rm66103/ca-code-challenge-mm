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

INDUSTRIES_QUERY = """
    SELECT t.term_id, t.name, t.slug
    FROM wp_terms t
    JOIN wp_term_taxonomy tt ON tt.term_id = t.term_id
    WHERE tt.taxonomy = 'industry'
    ORDER BY t.term_id
"""

# Filtering on post type leaves out Hello world, Sample Page, Privacy Policy, and the static pages.
POSTS_QUERY = """
    SELECT ID, post_type, post_title, post_name, post_content, post_author, post_date_gmt
    FROM wp_posts
    WHERE post_type IN ('brand', 'review') AND post_status = 'publish'
    ORDER BY ID
"""

# Only the ACF values. The `_` pointer rows, Yoast, and the stored average_rating are not read.
CONTENT_META_KEYS = (
    "website_url",
    "founded_year",
    "headquarters",
    "rating",
    "reviewer_name",
    "reviewer_location",
    "brand",
)
META_QUERY = "SELECT post_id, meta_key, meta_value FROM wp_postmeta WHERE meta_key IN %s"

# A relationship points at a term_taxonomy row, not at the term itself.
BRAND_INDUSTRIES_QUERY = """
    SELECT tr.object_id, tt.term_id
    FROM wp_term_relationships tr
    JOIN wp_term_taxonomy tt ON tt.term_taxonomy_id = tr.term_taxonomy_id
    WHERE tt.taxonomy = 'industry'
    ORDER BY tr.object_id, tt.term_id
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


def export_content(connection):
    with connection.cursor() as cursor:
        cursor.execute(INDUSTRIES_QUERY)
        industries = cursor.fetchall()
        cursor.execute(POSTS_QUERY)
        posts = cursor.fetchall()
        cursor.execute(META_QUERY, (CONTENT_META_KEYS,))
        meta_rows = cursor.fetchall()
        cursor.execute(BRAND_INDUSTRIES_QUERY)
        brand_industries = cursor.fetchall()

    meta = {}
    for row in meta_rows:
        meta.setdefault(row["post_id"], {})[row["meta_key"]] = row["meta_value"]

    industry_ids = {}
    for row in brand_industries:
        industry_ids.setdefault(row["object_id"], []).append(row["term_id"])

    brands = [
        {
            "id": post["ID"],
            "title": post["post_title"],
            "slug": post["post_name"],
            "content": post["post_content"],
            "meta": meta.get(post["ID"], {}),
            "industry_ids": industry_ids.get(post["ID"], []),
        }
        for post in posts
        if post["post_type"] == "brand"
    ]
    reviews = [
        {
            "id": post["ID"],
            "title": post["post_title"],
            "slug": post["post_name"],
            "content": post["post_content"],
            "author_id": post["post_author"],
            "date_gmt": post["post_date_gmt"].isoformat(),
            "meta": meta.get(post["ID"], {}),
        }
        for post in posts
        if post["post_type"] == "review"
    ]
    return {
        "industries": [
            {"id": row["term_id"], "name": row["name"], "slug": row["slug"]} for row in industries
        ],
        "brands": brands,
        "reviews": reviews,
    }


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
        content = export_content(connection)
    finally:
        connection.close()
    path = write_json("users.json", users)
    print(f"Wrote {len(users)} users to {path}")
    path = write_json("content.json", content)
    counts = ", ".join(f"{len(rows)} {name}" for name, rows in content.items())
    print(f"Wrote {counts} to {path}")


if __name__ == "__main__":
    main()
