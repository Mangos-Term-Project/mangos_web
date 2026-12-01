import hashlib
import json
import logging
import math
import os
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import bcrypt
import certifi
import psycopg2
import psycopg2.errors
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field
from redis import Redis

try:
    from . import email_service
    from .content_filter import is_blocked
    from .drawings import is_blank_png
    from .image_search import ImageSearchError, fetch_image_by_id, fetch_images
except ImportError:
    import email_service
    from content_filter import is_blocked
    from drawings import is_blank_png
    from image_search import ImageSearchError, fetch_image_by_id, fetch_images

API_DIR = Path(__file__).resolve().parent
load_dotenv(API_DIR.parent / ".env")


DATABASE_URL = os.getenv("DATABASE_URL", "")
REDIS_URL = os.getenv("REDIS_URL", "")
RELOAD = os.getenv("RELOAD", "true").lower() == "true"

SESSION_COOKIE = "mangos_session"
SESSION_SECONDS = 60 * 60
SESSION_KEY_PREFIX = "mangos:session:"
LOCAL_HOSTS = {"localhost", "127.0.0.1"}
USERNAME_PATTERN = re.compile(r"[a-z0-9_]{3,30}")
NAME_MAX_LENGTH = 256
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_BYTES = 72  # bcrypt only accepts up to 72 bytes
LOGIN_FAILED = "Incorrect username or password."
QUIZ_COIN_REWARD = 5
STORE_CATALOG = {
    1: ("Catrina", 25),
    2: ("Flippers", 25),
    3: ("Matilda", 25),
    4: ("Sammy", 30),
    5: ("Penny", 35),
    6: ("Humphry", 40),
    7: ("Carl", 50),
    8: ("Daisy", 50),
    9: ("Tweety", 50),
    10: ("Harry", 75),
    11: ("Robert", 100),
    12: ("Dorris", 100),
    13: ("Ella", 125),
    14: ("Annabel", 150),
    15: ("Teressa", 175),
    16: ("Penny", 200),
    17: ("Fred", 200),
    18: ("Walter", 225),
    19: ("Raulf", 250),
    20: ("Ophelia", 275),
    21: ("Winnie", 300),
}

# Checked against when a username doesn't exist, so a login for an unknown
# user does the same bcrypt work as one for a real user.
DUMMY_PASSWORD_HASH = bcrypt.hashpw(b"mangos-dummy-password", bcrypt.gensalt()).decode()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mangos-api")

redis_options: dict[str, Any] = {"decode_responses": True}
if REDIS_URL.startswith("rediss://"):  # TLS (Upstash); the local Redis is plain redis:// and rejects this option
    redis_options["ssl_ca_certs"] = certifi.where()
session_store = Redis.from_url(REDIS_URL, **redis_options) if REDIS_URL else None

app = FastAPI(title="Mangos API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RegisterRequest(BaseModel):
    name: str
    username: str
    password: str
    # The learner's own, or a parent's, guardian's or teacher's. Only used when
    # email verification is required.
    email: str | None = Field(default=None, max_length=email_service.EMAIL_MAX_LENGTH)


class LoginRequest(BaseModel):
    username: str
    password: str


class FlashCardRequest(BaseModel):
    word_id: UUID
    drawing: str = Field(max_length=2_000_000)
    set_id: UUID | None = None


class FlashCardDrawingRequest(BaseModel):
    drawing: str = Field(max_length=2_000_000)


class QuizAnswerRequest(BaseModel):
    set_id: UUID
    flashcard_id: UUID
    selected_flashcard_id: UUID


class StorePurchaseRequest(BaseModel):
    item_id: int


class EmailRequest(BaseModel):
    # Leave out to send a new code to the address the last code went to.
    email: str | None = Field(default=None, max_length=email_service.EMAIL_MAX_LENGTH)


class EmailCodeRequest(BaseModel):
    code: str = Field(max_length=12)


@app.middleware("http")
async def log_requests(request, call_next):
    logger.info("%s %s", request.method, request.url.path)
    return await call_next(request)


@contextmanager
def get_connection(action: str) -> Iterator[Any]:
    """Open a connection for one transaction: commit on success, roll back on error, always close.

    HTTPExceptions raised inside pass through; anything else is logged and becomes a generic 500.
    """
    try:
        if not DATABASE_URL:
            raise RuntimeError("DATABASE_URL is not configured")
        connection = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
        try:
            with connection:
                yield connection
        finally:
            connection.close()
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to %s", action)
        raise HTTPException(status_code=500, detail="Server Error") from None


@contextmanager
def get_session_store(action: str) -> Iterator[Redis]:
    """Use the shared Redis client and convert connection failures to a generic 500."""
    try:
        if session_store is None:
            raise RuntimeError("REDIS_URL is not configured")
        yield session_store
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to %s", action)
        raise HTTPException(status_code=500, detail="Server Error") from None


def get_drawable_word_rows(word: str, part_of_speech: str | None = None) -> list[dict[str, Any]]:
    query = (
        "SELECT word_id, word, part_of_speech, senses "
        "FROM public.word WHERE part_of_speech IS NOT NULL "
        "AND senses <> '[]'::jsonb AND LOWER(word) = %s"
    )
    params: tuple[str, ...] = (word,)
    if part_of_speech:
        query += " AND part_of_speech = %s"
        params += (part_of_speech,)
    query += " ORDER BY CASE part_of_speech WHEN 'noun' THEN 0 WHEN 'verb' THEN 1 ELSE 2 END"
    with get_connection("fetch drawable word") as connection, connection.cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchall()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def session_key(token: str) -> str:
    return f"{SESSION_KEY_PREFIX}{hash_token(token)}"


def create_session(user_id: Any) -> str:
    token = secrets.token_urlsafe(32)
    with get_session_store("create session") as store:
        store.set(session_key(token), str(user_id), ex=SESSION_SECONDS)
    return token


def is_local_request(request: Request) -> bool:
    return request.url.hostname in LOCAL_HOSTS


def set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_SECONDS,
        path="/",
        httponly=True,
        samesite="lax",
        secure=not is_local_request(request),
    )


def clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=not is_local_request(request),
    )


def password_matches(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        # Not a bcrypt hash (such as a plain-text legacy row) or a password bcrypt can't take.
        return False


def user_response(row: dict[str, Any], email_verified: bool) -> dict[str, Any]:
    return {
        "user_id": str(row["user_id"]),
        "username": row["username"],
        "name": row["name"] or row["username"],
        "coins": int(row.get("total_coins") or 0),
        "email_verified": email_verified,
        "email_required": email_service.verification_required(),
    }


def has_verified_email(cursor: Any, user_id: Any) -> bool:
    cursor.execute("SELECT 1 FROM user_emails WHERE user_id = %s", (str(user_id),))
    return cursor.fetchone() is not None


def authenticated_user_id(request: Request) -> str:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not logged in.")

    with get_session_store("fetch session") as store:
        user_id = store.get(session_key(token))
    if user_id is None:
        raise HTTPException(status_code=401, detail="Not logged in.")
    return user_id


def verified_user_id(request: Request) -> str:
    """Like authenticated_user_id, but also requires a verified email while verification is required.

    Sign-in, account and email endpoints use authenticated_user_id so an
    unverified account can still add and verify its email.
    """
    user_id = authenticated_user_id(request)
    if email_service.verification_required():
        with get_connection("check email verification") as connection, connection.cursor() as cursor:
            verified = has_verified_email(cursor, user_id)
        if not verified:
            raise HTTPException(status_code=403, detail="Please verify your email to continue.")
    return user_id


def get_or_create_in_progress_set(cursor: Any, user_id: str) -> dict[str, Any]:
    cursor.execute(
        "SELECT set_id, name, status FROM user_flashcard_sets "
        "WHERE user_id = %s AND status = 'in_progress' "
        "ORDER BY set_id LIMIT 1",
        (user_id,),
    )
    set_row = cursor.fetchone()
    if set_row is None:
        cursor.execute(
            "SELECT COUNT(*) AS completed_count FROM user_flashcard_sets "
            "WHERE user_id = %s AND status = 'in_review'",
            (user_id,),
        )
        completed_count = cursor.fetchone()["completed_count"]
        cursor.execute(
            "INSERT INTO user_flashcard_sets (user_id, name, is_active, status) "
            "VALUES (%s, %s, TRUE, 'in_progress') "
            "RETURNING set_id, name, status",
            (user_id, f"Set {completed_count + 1}"),
        )
        set_row = cursor.fetchone()
    return set_row


@app.get("/api/auth/config")
def auth_config() -> dict[str, bool]:
    """Public: lets the sign-up page know whether to ask for an email."""
    return {"email_verification_required": email_service.verification_required()}


@app.post("/api/auth/register", status_code=201)
def register(body: RegisterRequest, request: Request, response: Response) -> dict[str, Any]:
    name = body.name.strip()
    username = body.username.strip().lower()
    password = body.password
    email = None
    if email_service.verification_required():
        email = email_service.normalize_email(body.email or "")
        if email is None:
            raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    if not name:
        raise HTTPException(status_code=400, detail="Please enter your name.")
    if len(name) > NAME_MAX_LENGTH:
        raise HTTPException(status_code=400, detail="Name must be 256 characters or fewer.")
    if not USERNAME_PATTERN.fullmatch(username):
        raise HTTPException(
            status_code=400,
            detail="Username must be 3 to 30 characters: letters, numbers or underscores.",
        )
    if len(password) < PASSWORD_MIN_LENGTH:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if len(password.encode()) > PASSWORD_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Password must be at most 72 characters.")

    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    with get_connection("register user") as connection, connection.cursor() as cursor:
        try:
            cursor.execute(
                "INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING user_id",
                (username, password_hash),
            )
        except psycopg2.errors.UniqueViolation:
            raise HTTPException(status_code=409, detail="That username is taken.") from None
        user_id = cursor.fetchone()["user_id"]
        cursor.execute(
            "INSERT INTO profiles (user_id, display_name, total_coins) VALUES (%s, %s, 0)",
            (user_id, name),
        )
        token = create_session(user_id)

    set_session_cookie(response, request, token)
    result = user_response(
        {"user_id": user_id, "username": username, "name": name, "total_coins": 0},
        email_verified=False,
    )
    if email is not None:
        # The account is already saved. If the email cannot be sent, the
        # learner can ask for a new code from the verification page.
        try:
            result["email_code"] = issue_email_code(str(user_id), email)
        except HTTPException as error:
            result["email_code"] = {"sent": False, "detail": error.detail}
    return result


@app.post("/api/auth/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    username = body.username.strip().lower()

    with get_connection("log in") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT u.user_id, u.username, u.password_hash, p.display_name AS name, p.total_coins "
            "FROM users u LEFT JOIN profiles p ON p.user_id = u.user_id "
            "WHERE u.username = %s",
            (username,),
        )
        row = cursor.fetchone()
        matched = password_matches(body.password, row["password_hash"] if row else DUMMY_PASSWORD_HASH)
        if row is None or not matched:
            raise HTTPException(status_code=401, detail=LOGIN_FAILED)
        token = create_session(row["user_id"])
        verified = has_verified_email(cursor, row["user_id"])

    set_session_cookie(response, request, token)
    return user_response(row, email_verified=verified)


@app.get("/api/auth/me")
def get_current_user(request: Request) -> dict[str, Any]:
    user_id = authenticated_user_id(request)

    with get_connection("fetch current user") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT u.user_id, u.username, p.display_name AS name, p.total_coins "
            "FROM users u "
            "LEFT JOIN profiles p ON p.user_id = u.user_id "
            "WHERE u.user_id = %s",
            (user_id,),
        )
        row = cursor.fetchone()
        verified = has_verified_email(cursor, user_id) if row is not None else False

    if row is None:
        raise HTTPException(status_code=401, detail="Not logged in.")
    return user_response(row, email_verified=verified)


# Open Pixabay results for these topics show weapons, explosions, or unrelated
# things (a "soldier" beetle, Siamese "fighting" fish). They show the checked
# pictures of a vocabulary word instead.
# Spanish and French too: a search typed in those languages is checked as typed,
# because the translation can be wrong ("soldados" came back as "soldier piles").
WAR_WORDS = {"war", "wars", "guerra", "guerras", "guerre", "guerres"}
SOLDIER_WORDS = {"soldier", "soldiers", "army", "armies", "military", "troops", "fight", "fighting", "battle", "battles",
                 "soldado", "soldados", "ejército", "ejércitos", "militar", "militares", "batalla", "batallas",
                 "pelea", "luchar", "soldat", "soldats", "armée", "armées", "militaire", "militaires", "bataille",
                 "batailles", "combattre"}

# Pictures that are fine in general but make no sense for one search, by Pixabay ID.
# "shot": a wasp, an ocean, an underwater swimmer, a bird ("macro/underwater/bird shot")
# and an espresso shot: real uses of the word, but confusing for beginners.
# "kitchen": a lemon pattern and a plain white cup.
HIDDEN_FOR_SEARCH = {
    "shot": {5595906, 8341156, 1854203, 10573046, 3759024},
    "kitchen": {6712130, 5063295},
}

# Pictures never shown in any search, by Pixabay ID: rude words written in the
# picture itself, which the tag filter cannot see.
# 6759667: a street sign with a swear word on it (tagged only "road sign, sign...").
HIDDEN_EVERYWHERE = {6759667}


def without_hidden(result: dict[str, Any], query: str) -> dict[str, Any]:
    hidden = HIDDEN_EVERYWHERE | HIDDEN_FOR_SEARCH.get(query, set())
    if not hidden:
        return result
    return result | {"images": [image for image in result.get("images", []) if image.get("id") not in hidden]}


def is_war_search(text: str) -> bool:
    """Any search that mentions war ("fighting for war"), or is just one war word ("soldiers").

    "fighting fish" and "soldier beetle" are not war searches.
    """
    tokens = text.split()
    return bool(WAR_WORDS & set(tokens)) or (len(tokens) == 1 and tokens[0] in SOLDIER_WORDS)


@app.get("/api/images/search")
def search_images(
    request: Request,
    q: str = Query(min_length=1, max_length=80),
    image_type: str = Query(default="all", pattern="^(all|photo|illustration|vector)$"),
    typed: str = Query(default="", max_length=80),
    lang: str = Query(default="en", pattern="^(en|es|fr)$"),
):
    """Picture search. `q` is in English; `typed` is what the learner typed when that was
    Spanish or French (the website translates it to English for `q`), and `lang` its language."""
    user_id = verified_user_id(request)
    query = " ".join(q.split()).casefold()
    typed = " ".join(typed.split()).casefold()
    if not query:
        raise HTTPException(status_code=400, detail="Enter a word to search.")
    key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not key:
        raise HTTPException(status_code=503, detail="Picture search is not configured yet.")
    # Searches containing rude, adult or frightening words are refused (content_filter.py).
    if is_blocked(query) or is_blocked(typed, lang):
        raise HTTPException(status_code=400, detail="Please try a different word.")
    if is_war_search(query) or is_war_search(typed):
        query = "war"  # a vocabulary word with checked pictures
    # What the learner is shown as "Searching in English for:".
    searched = {"searched": query}
    # Vocabulary definitions, phrases, and curated Pixabay IDs live in PostgreSQL.
    word_rows = get_drawable_word_rows(query)
    if word_rows:
        word_row = word_rows[0]
        senses = word_row["senses"] or []
        if any(sense.get("pixabay_image_ids") for sense in senses):
            return picked_pictures(query, key, word_row=word_row) | searched
        if senses:
            query = senses[0]["search_phrase"]
            if image_type == "all" and word_row["part_of_speech"] != "noun":
                image_type = "illustration"
    # v6: Spanish and French blocked words (content_filter.py). Bump when the filter changes.
    cache_key = f"mangos:images:v6:{image_type}:{hash_token(query)}"
    with get_session_store("search reference pictures") as store:
        cached = store.get(cache_key)
        if cached:
            return without_hidden(json.loads(cached), query) | searched
        with store.pipeline() as pipe:
            count, _ = pipe.incr(f"mangos:images:rate:{user_id}").expire(
                f"mangos:images:rate:{user_id}", 60, nx=True).execute()
        if count > 10:
            raise HTTPException(status_code=429, detail="Please wait a minute before searching again.")
        try:
            result = fetch_images(query, key, image_type)
        except ImageSearchError as error:
            raise HTTPException(status_code=error.status, detail=error.message) from None
        store.set(cache_key, json.dumps(result), ex=86400)
        return without_hidden(result, query) | searched


def picked_pictures(
    word: str,
    key: str,
    part_of_speech: str | None = None,
    word_row: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fetch curated pictures stored on a drawable word row."""
    # Bump the version when words.json pictures change, so learners do not see old picks for 24 hours.
    cache_key = f"mangos:images:picked:v11:{word}:{part_of_speech or (word_row or {}).get('part_of_speech', 'any')}"
    with get_session_store("load picked pictures") as store:
        cached = store.get(cache_key)
        if cached:
            return json.loads(cached)
        if word_row is None:
            rows = get_drawable_word_rows(word, part_of_speech)
            if not rows:
                return {"images": [], "groups": [], "picked": False}
            word_row = rows[0]
        groups = []
        for sense_index, sense_data in enumerate(word_row["senses"] or []):
            images = []
            for image_id in sense_data.get("pixabay_image_ids", []):
                try:
                    image = fetch_image_by_id(image_id, key)
                except ImageSearchError as error:
                    raise HTTPException(status_code=error.status, detail=error.message) from None
                if image:
                    images.append(image)
            if images:
                groups.append({"part": word_row["part_of_speech"], "sense": sense_index, "images": images})
        # "images" lists every picture; "groups" splits them by part of speech.
        result = {"images": [image for group in groups for image in group["images"]], "groups": groups, "picked": True}
        store.set(cache_key, json.dumps(result), ex=86400)
        return result


@app.get("/api/images/word")
def word_pictures(
    request: Request,
    word: str = Query(min_length=1, max_length=40),
    part_of_speech: str | None = Query(default=None, pattern="^(noun|verb|adjective)$"),
):
    """Hand-picked pictures for a vocabulary word; empty when none are picked yet."""
    verified_user_id(request)
    normalized = word.strip().casefold()
    key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not key:
        raise HTTPException(status_code=503, detail="Picture search is not configured yet.")
    return picked_pictures(normalized, key, part_of_speech)


@app.get("/api/words/next")
def get_next_word(
    request: Request,
    exclude_words: list[str] = Query(default=[]),
) -> dict[str, Any] | None:
    user_id = verified_user_id(request)
    excluded_words = [word.strip().lower() for word in exclude_words if word.strip()]

    with get_connection("fetch next word") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT w.word_id, w.word, w.part_of_speech, w.senses "
            "FROM word w "
            "WHERE w.part_of_speech IS NOT NULL "
            "AND w.senses <> '[]'::jsonb "
            "AND LOWER(w.word) <> ALL(%s) "
            "AND NOT EXISTS ("
            "  SELECT 1 FROM flashcard f "
            "  JOIN word saved_word ON saved_word.word_id = f.word_id "
            "  WHERE f.user_id = %s AND LOWER(saved_word.word) = LOWER(w.word)"
            ") "
            "ORDER BY RANDOM() "
            "LIMIT 1",
            (excluded_words, user_id),
        )
        row = cursor.fetchone()
    if row is None:
        return None

    with get_connection("fetch active flash card set") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s FOR UPDATE", (user_id,))
        set_row = get_or_create_in_progress_set(cursor, user_id)
        cursor.execute(
            "SELECT COUNT(*) AS card_count FROM flashcard WHERE user_id = %s AND set_id = %s",
            (user_id, set_row["set_id"]),
        )
        card_count = cursor.fetchone()["card_count"]

    senses = row["senses"] or []
    return {
        "word_id": str(row["word_id"]),
        "word": row["word"],
        "part_of_speech": row["part_of_speech"],
        "set_id": str(set_row["set_id"]),
        "set_name": set_row["name"],
        "set_card_number": card_count + 1,
        "set_card_limit": 50,
        "hints": [{
            "partOfSpeech": row["part_of_speech"],
            "senses": [{
                "definition": sense["definition"],
                "searchPhrase": sense["search_phrase"],
                "moreSearches": sense.get("more_searches", []),
            } for sense in senses],
        }],
    }


@app.get("/api/flashcard-sets")
def get_flashcard_sets(request: Request) -> list[dict[str, Any]]:
    user_id = verified_user_id(request)
    with get_connection("fetch flash card sets") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT s.set_id, s.name AS set_name, s.status, f.flashcard_id, w.word, p.drawing_url "
            "FROM user_flashcard_sets s "
            "LEFT JOIN flashcard f ON f.set_id = s.set_id AND f.user_id = s.user_id "
            "LEFT JOIN word w ON w.word_id = f.word_id "
            "LEFT JOIN user_flashcard_progress p "
            "  ON p.user_id = f.user_id AND p.flashcard_id = f.flashcard_id "
            "WHERE s.user_id = %s "
            "ORDER BY s.set_id, w.word",
            (user_id,),
        )
        rows = cursor.fetchall()

    sets_by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        set_id = str(row["set_id"])
        flashcard_set = sets_by_id.setdefault(set_id, {
            "id": set_id,
            "name": row["set_name"],
            "status": row["status"],
            "flashCards": [],
        })
        if row["flashcard_id"] is not None:
            flashcard_set["flashCards"].append({
                "id": str(row["flashcard_id"]),
                "name": row["word"],
                "drawing": row["drawing_url"],
            })
    return list(sets_by_id.values())


@app.get("/api/flashcards")
def get_flashcards(request: Request) -> list[dict[str, str | None]]:
    user_id = verified_user_id(request)
    with get_connection("fetch flash cards") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT f.flashcard_id, w.word, p.drawing_url "
            "FROM flashcard f "
            "JOIN word w ON w.word_id = f.word_id "
            "LEFT JOIN user_flashcard_progress p "
            "  ON p.user_id = f.user_id AND p.flashcard_id = f.flashcard_id "
            "WHERE f.user_id = %s "
            "ORDER BY w.word",
            (user_id,),
        )
        rows = cursor.fetchall()
    return [
        {
            "id": str(row["flashcard_id"]),
            "name": row["word"],
            "drawing": row["drawing_url"],
        }
        for row in rows
    ]


@app.post("/api/flashcards", status_code=201)
def create_flashcard(body: FlashCardRequest, request: Request) -> dict[str, Any]:
    user_id = verified_user_id(request)
    word_id = str(body.word_id)
    if not body.drawing.startswith("data:image/png;base64,"):
        raise HTTPException(status_code=400, detail="The drawing must be a PNG image.")
    if is_blank_png(body.drawing):
        raise HTTPException(status_code=400, detail="Draw something before saving.")

    with get_connection("create flash card") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s FOR UPDATE", (user_id,))
        cursor.execute(
            "SELECT word, word_id FROM word WHERE word_id = %s FOR UPDATE",
            (word_id,),
        )
        word_row = cursor.fetchone()
        if word_row is None:
            raise HTTPException(status_code=404, detail="That word could not be found.")

        cursor.execute(
            "SELECT flashcard_id FROM flashcard WHERE user_id = %s AND word_id = %s LIMIT 1",
            (user_id, word_id),
        )
        if cursor.fetchone() is not None:
            raise HTTPException(status_code=409, detail="You have already saved a flash card for this word.")

        set_row = get_or_create_in_progress_set(cursor, user_id)
        if body.set_id is not None and str(body.set_id) != str(set_row["set_id"]):
            raise HTTPException(status_code=409, detail="Your active set changed. Please try this word again.")

        cursor.execute(
            "INSERT INTO flashcard (user_id, set_id, word_id) "
            "VALUES (%s, %s, %s) RETURNING flashcard_id",
            (user_id, set_row["set_id"], word_id),
        )
        flashcard_id = cursor.fetchone()["flashcard_id"]
        cursor.execute(
            "INSERT INTO user_flashcard_progress (user_id, flashcard_id, drawing_url) "
            "VALUES (%s, %s, %s)",
            (user_id, flashcard_id, body.drawing),
        )
        cursor.execute(
            "SELECT COUNT(*) AS card_count FROM flashcard WHERE set_id = %s AND user_id = %s",
            (set_row["set_id"], user_id),
        )
        card_count = cursor.fetchone()["card_count"]
        if card_count >= 50 and set_row["status"] == "in_progress":
            cursor.execute(
                "UPDATE user_flashcard_sets SET status = 'in_review', is_active = FALSE "
                "WHERE set_id = %s AND user_id = %s",
                (set_row["set_id"], user_id),
            )
            set_row["status"] = "in_review"

    return {
        "id": str(flashcard_id),
        "name": word_row["word"],
        "drawing": body.drawing,
        "setId": str(set_row["set_id"]),
        "setName": set_row["name"],
        "setStatus": set_row["status"],
        "setCardNumber": card_count,
        "setCompleted": set_row["status"] == "in_review",
    }


@app.put("/api/flashcards/{flashcard_id}")
def update_flashcard_drawing(flashcard_id: UUID, body: FlashCardDrawingRequest, request: Request) -> dict[str, Any]:
    """Replace the drawing on one of the learner's own flash cards. The word, set,
    coins and review progress stay as they are."""
    user_id = verified_user_id(request)
    if not body.drawing.startswith("data:image/png;base64,"):
        raise HTTPException(status_code=400, detail="The drawing must be a PNG image.")
    if is_blank_png(body.drawing):
        raise HTTPException(status_code=400, detail="Draw something before saving.")

    with get_connection("update flash card") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT f.flashcard_id, f.set_id, w.word FROM flashcard f "
            "JOIN word w ON w.word_id = f.word_id "
            "WHERE f.flashcard_id = %s AND f.user_id = %s",
            (str(flashcard_id), user_id),
        )
        card = cursor.fetchone()
        if card is None:
            # Also when the card belongs to someone else: never reveal that it exists.
            raise HTTPException(status_code=404, detail="That flash card could not be found.")
        cursor.execute(
            "UPDATE user_flashcard_progress SET drawing_url = %s WHERE user_id = %s AND flashcard_id = %s",
            (body.drawing, user_id, str(flashcard_id)),
        )
        if cursor.rowcount == 0:
            cursor.execute(
                "INSERT INTO user_flashcard_progress (user_id, flashcard_id, drawing_url) VALUES (%s, %s, %s)",
                (user_id, str(flashcard_id), body.drawing),
            )

    return {
        "id": str(card["flashcard_id"]),
        "name": card["word"],
        "drawing": body.drawing,
        "setId": str(card["set_id"]),
    }


@app.post("/api/quiz/answer")
def record_quiz_answer(body: QuizAnswerRequest, request: Request) -> dict[str, Any]:
    user_id = verified_user_id(request)
    if body.selected_flashcard_id != body.flashcard_id:
        raise HTTPException(status_code=400, detail="The selected answer is not correct.")

    reward_reason = f"quiz_correct:{body.set_id}:{body.flashcard_id}"
    with get_connection("record correct quiz answer") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT total_coins FROM profiles WHERE user_id = %s FOR UPDATE",
            (user_id,),
        )
        profile = cursor.fetchone()
        if profile is None:
            raise HTTPException(status_code=404, detail="Profile not found.")

        cursor.execute(
            "SELECT 1 FROM flashcard f "
            "JOIN user_flashcard_sets s ON s.user_id = f.user_id AND s.set_id = f.set_id "
            "WHERE f.user_id = %s AND f.set_id = %s AND f.flashcard_id = %s "
            "AND s.status = 'in_review'",
            (user_id, str(body.set_id), str(body.flashcard_id)),
        )
        if cursor.fetchone() is None:
            raise HTTPException(status_code=404, detail="That quiz card was not found in a review set.")

        cursor.execute(
            "SELECT transaction_id FROM coin_transactions "
            "WHERE user_id = %s AND reason = %s",
            (user_id, reward_reason),
        )
        was_awarded = cursor.fetchone() is None
        if was_awarded:
            cursor.execute(
                "INSERT INTO coin_transactions (user_id, amount, reason) "
                "VALUES (%s, %s, %s)",
                (user_id, QUIZ_COIN_REWARD, reward_reason),
            )
            cursor.execute(
                "UPDATE profiles SET total_coins = total_coins + %s "
                "WHERE user_id = %s RETURNING total_coins",
                (QUIZ_COIN_REWARD, user_id),
            )
            total_coins = cursor.fetchone()["total_coins"]
        else:
            total_coins = profile["total_coins"]

    return {"coins": total_coins, "coins_awarded": was_awarded, "amount": QUIZ_COIN_REWARD if was_awarded else 0}


@app.get("/api/store/purchases")
def get_store_purchases(request: Request) -> list[dict[str, Any]]:
    user_id = verified_user_id(request)
    with get_connection("fetch store purchases") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT item_id AS id, item_name AS name, coin_cost AS price "
            "FROM user_store_purchases WHERE user_id = %s ORDER BY purchased_at",
            (user_id,),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


@app.post("/api/store/purchases", status_code=201)
def purchase_store_item(body: StorePurchaseRequest, request: Request) -> dict[str, Any]:
    user_id = verified_user_id(request)
    item = STORE_CATALOG.get(body.item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="That store item is not available.")
    item_name, coin_cost = item

    with get_connection("purchase store item") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT total_coins FROM profiles WHERE user_id = %s FOR UPDATE",
            (user_id,),
        )
        profile = cursor.fetchone()
        if profile is None:
            raise HTTPException(status_code=404, detail="Profile not found.")

        cursor.execute(
            "SELECT 1 FROM user_store_purchases WHERE user_id = %s AND item_id = %s",
            (user_id, body.item_id),
        )
        if cursor.fetchone() is not None:
            raise HTTPException(status_code=409, detail="You already own this item.")
        if profile["total_coins"] < coin_cost:
            raise HTTPException(status_code=400, detail="You do not have enough coins for this item.")

        cursor.execute(
            "INSERT INTO user_store_purchases (user_id, item_id, item_name, coin_cost) "
            "VALUES (%s, %s, %s, %s)",
            (user_id, body.item_id, item_name, coin_cost),
        )
        cursor.execute(
            "INSERT INTO coin_transactions (user_id, amount, reason) VALUES (%s, %s, %s)",
            (user_id, -coin_cost, f"store_purchase:{body.item_id}"),
        )
        cursor.execute(
            "UPDATE profiles SET total_coins = total_coins - %s "
            "WHERE user_id = %s RETURNING total_coins",
            (coin_cost, user_id),
        )
        total_coins = cursor.fetchone()["total_coins"]

    return {
        "coins": total_coins,
        "item": {"id": body.item_id, "name": item_name, "price": coin_cost},
    }


# Fixed sentences (not "{n} tries left") so the website can translate them.
WRONG_CODE_MESSAGES = {
    4: "That code is not right. 4 tries left.",
    3: "That code is not right. 3 tries left.",
    2: "That code is not right. 2 tries left.",
    1: "That code is not right. 1 try left.",
}


def resend_wait_seconds(seconds_since_last: Any) -> int:
    if seconds_since_last is None:
        return 0
    return max(0, math.ceil(email_service.RESEND_COOLDOWN_SECONDS - float(seconds_since_last)))


def email_status(cursor: Any, user_id: str) -> dict[str, Any]:
    cursor.execute("SELECT email FROM user_emails WHERE user_id = %s", (user_id,))
    row = cursor.fetchone()
    # A code that can still be used, so the verify page survives a reload.
    cursor.execute(
        "SELECT email FROM email_verification_codes WHERE user_id = %s AND used_at IS NULL "
        "AND expires_at > now() AND attempts < %s ORDER BY created_at DESC LIMIT 1",
        (user_id, email_service.MAX_ATTEMPTS_PER_CODE),
    )
    pending = cursor.fetchone()
    cursor.execute(
        "SELECT EXTRACT(EPOCH FROM now() - MAX(created_at)) AS seconds_since_last "
        "FROM email_verification_codes WHERE user_id = %s",
        (user_id,),
    )
    seconds_since_last = cursor.fetchone()["seconds_since_last"]
    return {
        "required": email_service.verification_required(),
        "verified": row is not None,
        "email_masked": email_service.mask_email(row["email"]) if row else None,
        "code_active": pending is not None,
        "pending_email_masked": email_service.mask_email(pending["email"]) if pending else None,
        "resend_wait_seconds": resend_wait_seconds(seconds_since_last),
    }


def require_email_feature() -> None:
    if not email_service.feature_enabled():
        raise HTTPException(status_code=503, detail="Email verification is turned off on this server.")
    if not email_service.is_configured():
        raise HTTPException(status_code=503, detail="Email sending is not set up on this server yet.")


def issue_email_code(user_id: str, email: str) -> dict[str, Any]:
    """Create and send a new code, enforcing the resend limits. Raises HTTPException on failure."""
    require_email_feature()
    with get_connection("send email code") as connection, connection.cursor() as cursor:
        # Lock the account row so two quick requests cannot both pass the limits.
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s FOR UPDATE", (user_id,))
        if cursor.fetchone() is None:
            raise HTTPException(status_code=401, detail="Not logged in.")
        cursor.execute(
            "SELECT COUNT(*) AS recent, EXTRACT(EPOCH FROM now() - MAX(created_at)) AS seconds_since_last "
            "FROM email_verification_codes WHERE user_id = %s AND created_at > now() - interval '1 hour'",
            (user_id,),
        )
        limits = cursor.fetchone()
        if resend_wait_seconds(limits["seconds_since_last"]) > 0:
            raise HTTPException(status_code=429, detail="Please wait a minute before asking for another code.")
        if limits["recent"] >= email_service.MAX_CODES_PER_HOUR:
            raise HTTPException(status_code=429, detail="Too many codes this hour. Please try again later.")

        # A new code replaces any earlier one.
        cursor.execute(
            "UPDATE email_verification_codes SET used_at = now() WHERE user_id = %s AND used_at IS NULL",
            (user_id,),
        )
        code_id = str(uuid4())
        code = email_service.generate_code()
        cursor.execute(
            "INSERT INTO email_verification_codes (code_id, user_id, email, code_hash, expires_at) "
            "VALUES (%s, %s, %s, %s, now() + make_interval(mins => %s))",
            (code_id, user_id, email, email_service.hash_code(code_id, code), email_service.CODE_TTL_MINUTES),
        )
        try:
            email_service.send_verification_email(email, code)
        except email_service.EmailDeliveryFailed:
            # Rolls back the new code, so nothing is stored for an email that was not sent.
            raise HTTPException(status_code=502, detail="We could not send the email. Please try again later.") from None

    return {
        "sent": True,
        "email_masked": email_service.mask_email(email),
        "expires_in_minutes": email_service.CODE_TTL_MINUTES,
        "resend_wait_seconds": email_service.RESEND_COOLDOWN_SECONDS,
    }


@app.get("/api/account")
def get_account(request: Request) -> dict[str, Any]:
    user_id = authenticated_user_id(request)
    with get_connection("fetch account") as connection, connection.cursor() as cursor:
        return {"email": email_status(cursor, user_id)}


@app.post("/api/account/email")
def request_email_code(body: EmailRequest, request: Request) -> dict[str, Any]:
    """Send a code to an email (also to change the email). Without an email, send
    a new code to the address of the last one, which the page only knows masked."""
    user_id = authenticated_user_id(request)
    require_email_feature()
    if body.email is None:
        with get_connection("find email for new code") as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT email FROM email_verification_codes WHERE user_id = %s ORDER BY created_at DESC LIMIT 1",
                (user_id,),
            )
            row = cursor.fetchone()
        email = row["email"] if row else None
    else:
        email = email_service.normalize_email(body.email)
    if email is None:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    return issue_email_code(user_id, email)


@app.post("/api/account/email/verify")
def verify_email_code(body: EmailCodeRequest, request: Request) -> dict[str, Any]:
    user_id = authenticated_user_id(request)
    require_email_feature()
    code = body.code.strip()
    if not re.fullmatch(r"\d{%d}" % email_service.CODE_LENGTH, code):
        raise HTTPException(status_code=400, detail="Enter the 6-digit code from the email.")

    failure: HTTPException | None = None
    with get_connection("verify email code") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT code_id, email, code_hash, attempts, (expires_at <= now()) AS expired "
            "FROM email_verification_codes WHERE user_id = %s AND used_at IS NULL "
            "ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
            (user_id,),
        )
        row = cursor.fetchone()
        if row is None:
            failure = HTTPException(status_code=400, detail="There is no active code. Ask for a new one.")
        elif row["expired"]:
            failure = HTTPException(status_code=400, detail="That code has expired. Ask for a new one.")
        elif row["attempts"] >= email_service.MAX_ATTEMPTS_PER_CODE:
            failure = HTTPException(status_code=429, detail="Too many wrong tries. Ask for a new code.")
        elif not email_service.code_matches(str(row["code_id"]), code, row["code_hash"]):
            # Saved even though the request fails (the error is raised after the
            # commit), so every wrong guess counts.
            cursor.execute(
                "UPDATE email_verification_codes SET attempts = attempts + 1 WHERE code_id = %s",
                (row["code_id"],),
            )
            left = email_service.MAX_ATTEMPTS_PER_CODE - row["attempts"] - 1
            failure = (
                HTTPException(status_code=400, detail=WRONG_CODE_MESSAGES[left]) if left > 0
                else HTTPException(status_code=429, detail="Too many wrong tries. Ask for a new code.")
            )
        else:
            cursor.execute("UPDATE email_verification_codes SET used_at = now() WHERE code_id = %s", (row["code_id"],))
            cursor.execute(
                "INSERT INTO user_emails (user_id, email, verified_at) VALUES (%s, %s, now()) "
                "ON CONFLICT (user_id) DO UPDATE SET email = EXCLUDED.email, verified_at = now()",
                (user_id, row["email"]),
            )
            status = email_status(cursor, user_id)
    if failure is not None:
        raise failure
    return status


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with get_session_store("log out") as store:
            store.delete(session_key(token))

    clear_session_cookie(response, request)
    return {"ok": True}


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5001")),
        reload=RELOAD,
        reload_dirs=[str(API_DIR)],
    )
