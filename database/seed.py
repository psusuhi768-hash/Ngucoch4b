from database.connection import (
    APP_DB_PATH,
    get_connection,
    init_database
)


DEMO_USERS = [
    ("USR-001", "accountant_018", "Accountant 018"),
    ("USR-002", "owner_018", "Owner 018"),
    ("USR-003", "owner2_018", "Second Owner 018"),
    ("USR-004", "accountant_011", "Accountant 011"),
    ("USR-005", "owner_011", "Owner 011"),
    ("USR-006", "owner2_011", "Second Owner 011"),
]


DEMO_MEMBERSHIPS = [
    ("USR-001", "MCH-018", "ACCOUNTANT"),
    ("USR-002", "MCH-018", "OWNER"),
    ("USR-003", "MCH-018", "OWNER"),
    ("USR-004", "MCH-011", "ACCOUNTANT"),
    ("USR-005", "MCH-011", "OWNER"),
    ("USR-006", "MCH-011", "OWNER"),
]


def seed_demo_data(db_path=APP_DB_PATH):

    init_database(db_path)

    conn = get_connection(db_path)

    try:
        with conn:

            conn.executemany(
                """
                INSERT INTO users (
                    user_id,
                    username,
                    display_name
                )
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO NOTHING
                """,
                DEMO_USERS
            )

            conn.executemany(
                """
                INSERT INTO merchant_memberships (
                    user_id,
                    merchant_id,
                    role
                )
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, merchant_id)
                DO NOTHING
                """,
                DEMO_MEMBERSHIPS
            )

    finally:
        conn.close()


if __name__ == "__main__":

    seed_demo_data()

    print("Demo users initialized successfully.")
    print("Demo memberships initialized successfully.")