"""API tests for the Checkpoint 4 feedback fixes. LOCAL database and Redis only.

    docker compose -f docker-compose.local.yml up -d
    python api/db/setup_local.py
    python -m pytest api/tests -q

Refuses to run unless DATABASE_URL and REDIS_URL point at this computer.
"""
import base64
import os
import struct
import sys
import uuid
import zlib
from pathlib import Path

import pytest
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
for name in ("DATABASE_URL", "REDIS_URL"):
    if not any(host in os.getenv(name, "") for host in ("127.0.0.1", "localhost")):
        pytest.skip(f"{name} is not a local address; these tests never touch shared data", allow_module_level=True)
os.environ["EMAIL_VERIFICATION_ENABLED"] = "false"

sys.path.insert(0, str(ROOT / "api"))
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

PASSWORD = "first-password-1"


def png_with_a_dot() -> str:
    """A 4x4 PNG with one dark pixel, so the server sees a drawing that is not blank."""
    rows = b""
    for y in range(4):
        rows += b"\x00" + b"".join(
            (b"\x2f\x24\x1b\xff" if (x, y) == (1, 1) else b"\x00\x00\x00\x00") for x in range(4))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode()


DRAWING = png_with_a_dot()


def new_learner(password: str = PASSWORD) -> tuple[TestClient, dict]:
    client = TestClient(main.app, base_url="http://localhost")
    username = f"t_{uuid.uuid4().hex[:12]}"
    response = client.post("/api/auth/register", json={"name": "Test Learner", "username": username, "password": password})
    assert response.status_code == 201, response.text
    return client, response.json()


def make_card(client: TestClient) -> dict:
    word = client.get("/api/words/next").json()
    response = client.post("/api/flashcards", json={"word_id": word["word_id"], "drawing": DRAWING, "set_id": word["set_id"]})
    assert response.status_code == 201, response.text
    return {"word": word, "card": response.json()}


def db_count(sql: str, params: tuple) -> int:
    with main.get_connection("test count") as connection, connection.cursor() as cursor:
        cursor.execute(sql, params)
        return list(cursor.fetchone().values())[0]


# Feedback 5: nouns first.
def test_first_words_are_nouns():
    client, _ = new_learner()
    for _ in range(5):
        made = make_card(client)
        assert made["word"]["part_of_speech"] == "noun"


# Feedback 6: coins for creating cards.
def test_creating_a_card_pays_coins_once():
    client, _ = new_learner()
    made = make_card(client)
    assert made["card"]["coinsAwarded"] == main.CARD_CREATE_COIN_REWARD
    assert made["card"]["coins"] == main.CARD_CREATE_COIN_REWARD
    assert client.get("/api/auth/me").json()["coins"] == main.CARD_CREATE_COIN_REWARD
    # Editing the drawing does not pay again.
    card_id = made["card"]["id"]
    assert client.put(f"/api/flashcards/{card_id}", json={"drawing": DRAWING}).status_code == 200
    assert client.get("/api/auth/me").json()["coins"] == main.CARD_CREATE_COIN_REWARD


# Feedback 6: coins for reviewing cards, once per card per day.
def test_reviewing_a_card_pays_once_a_day():
    client, _ = new_learner()
    card_id = make_card(client)["card"]["id"]
    first = client.post("/api/review/card", json={"flashcard_id": card_id}).json()
    assert first["coins_awarded"] is True and first["amount"] == main.CARD_REVIEW_COIN_REWARD
    second = client.post("/api/review/card", json={"flashcard_id": card_id}).json()
    assert second["coins_awarded"] is False and second["coins"] == first["coins"]


def test_cannot_review_someone_elses_card():
    owner, _ = new_learner()
    card_id = make_card(owner)["card"]["id"]
    stranger, _ = new_learner()
    assert stranger.post("/api/review/card", json={"flashcard_id": card_id}).status_code == 404
    assert stranger.get("/api/auth/me").json()["coins"] == 0


# Feedback 7: smaller sets unlock the quiz sooner.
def test_set_moves_to_review_at_the_new_limit():
    client, _ = new_learner()
    for number in range(1, main.SET_CARD_LIMIT + 1):
        made = make_card(client)
        assert made["word"]["set_card_limit"] == main.SET_CARD_LIMIT
        assert made["card"]["setCompleted"] is (number == main.SET_CARD_LIMIT)
    sets = client.get("/api/flashcard-sets").json()
    assert [s["status"] for s in sets] == ["in_review"]
    assert client.get("/api/words/next").json()["set_name"] == "Set 2"


def test_existing_set_over_the_limit_moves_to_review():
    """A set made under the old limit of 50 that already holds more cards than the new limit."""
    client, user = new_learner()
    first = make_card(client)
    set_id = first["word"]["set_id"]
    with main.get_connection("test fill set") as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO flashcard (user_id, set_id, word_id) "
            "SELECT %s, %s, word_id FROM word WHERE word_id <> %s LIMIT %s",
            (user["user_id"], set_id, first["word"]["word_id"], main.SET_CARD_LIMIT + 5),
        )
    assert client.get("/api/words/next").json()["set_name"] == "Set 2"
    statuses = {s["name"]: s["status"] for s in client.get("/api/flashcard-sets").json()}
    assert statuses["Set 1"] == "in_review"


# Feedback 10: editing shows the same meaning and suggested searches.
def test_card_details_include_meaning_and_searches():
    client, _ = new_learner()
    made = make_card(client)
    details = client.get(f"/api/flashcards/{made['card']['id']}").json()
    assert details["name"] == made["word"]["word"]
    assert details["hints"] == made["word"]["hints"]
    assert details["drawing"] == DRAWING


def test_card_details_are_private():
    owner, _ = new_learner()
    card_id = make_card(owner)["card"]["id"]
    stranger, _ = new_learner()
    assert stranger.get(f"/api/flashcards/{card_id}").status_code == 404


# Feedback 11: change password.
def test_change_password():
    client, user = new_learner()
    other_device = TestClient(main.app, base_url="http://localhost")
    assert other_device.post("/api/auth/login", json={"username": user["username"], "password": PASSWORD}).status_code == 200

    wrong = client.put("/api/account/password", json={"current_password": "not-it-at-all", "new_password": "second-password-2"})
    assert wrong.status_code == 401
    short = client.put("/api/account/password", json={"current_password": PASSWORD, "new_password": "short"})
    assert short.status_code == 400
    ok = client.put("/api/account/password", json={"current_password": PASSWORD, "new_password": "second-password-2"})
    assert ok.status_code == 200, ok.text

    assert client.get("/api/auth/me").status_code == 200  # this device stays signed in
    assert other_device.get("/api/auth/me").status_code == 401  # other devices are signed out
    fresh = TestClient(main.app, base_url="http://localhost")
    assert fresh.post("/api/auth/login", json={"username": user["username"], "password": PASSWORD}).status_code == 401
    assert fresh.post("/api/auth/login", json={"username": user["username"], "password": "second-password-2"}).status_code == 200


def test_wrong_passwords_are_limited():
    client, _ = new_learner()
    for _ in range(main.PASSWORD_FAIL_LIMIT):
        assert client.put("/api/account/password",
                          json={"current_password": "wrong-password", "new_password": "second-password-2"}).status_code == 401
    blocked = client.put("/api/account/password", json={"current_password": PASSWORD, "new_password": "second-password-2"})
    assert blocked.status_code == 429


# Feedback 11: delete account and data.
def test_delete_account_removes_everything():
    client, user = new_learner()
    card_id = make_card(client)["card"]["id"]
    client.post("/api/review/card", json={"flashcard_id": card_id})
    coins = client.get("/api/auth/me").json()["coins"]
    with main.get_connection("test give coins") as connection, connection.cursor() as cursor:
        cursor.execute("UPDATE profiles SET total_coins = 100 WHERE user_id = %s", (user["user_id"],))
    assert coins > 0
    assert client.post("/api/store/purchases", json={"item_id": 1}).status_code == 201

    assert client.request("DELETE", "/api/account", json={"password": "wrong-password"}).status_code == 401
    assert db_count("SELECT COUNT(*) FROM users WHERE user_id = %s", (user["user_id"],)) == 1

    response = client.request("DELETE", "/api/account", json={"password": PASSWORD})
    assert response.status_code == 200, response.text
    for table in ("users", "profiles", "flashcard", "user_flashcard_sets", "user_flashcard_progress",
                  "coin_transactions", "user_store_purchases"):
        assert db_count(f"SELECT COUNT(*) FROM {table} WHERE user_id = %s", (user["user_id"],)) == 0, table
    assert client.get("/api/auth/me").status_code == 401
    fresh = TestClient(main.app, base_url="http://localhost")
    assert fresh.post("/api/auth/login", json={"username": user["username"], "password": PASSWORD}).status_code == 401
    # The username can be used again.
    again = fresh.post("/api/auth/register", json={"name": "Again", "username": user["username"], "password": PASSWORD})
    assert again.status_code == 201


def test_account_endpoints_need_login():
    client = TestClient(main.app, base_url="http://localhost")
    assert client.request("DELETE", "/api/account", json={"password": PASSWORD}).status_code == 401
    assert client.put("/api/account/password", json={"current_password": PASSWORD, "new_password": "x" * 10}).status_code == 401


# Existing behaviour still works: quiz coins.
def test_quiz_still_pays_five_coins_once():
    client, _ = new_learner()
    cards = [make_card(client)["card"] for _ in range(main.SET_CARD_LIMIT)]
    set_id = cards[0]["setId"]
    before = client.get("/api/auth/me").json()["coins"]
    body = {"set_id": set_id, "flashcard_id": cards[0]["id"], "selected_flashcard_id": cards[0]["id"]}
    first = client.post("/api/quiz/answer", json=body).json()
    assert first["coins"] == before + main.QUIZ_COIN_REWARD
    assert client.post("/api/quiz/answer", json=body).json()["coins_awarded"] is False
