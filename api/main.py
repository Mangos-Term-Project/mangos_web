import hashlib
import json
import time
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
# Coins for making a card (once per card) and for reviewing one (once per card per day),
# so every learning step pays, not only the quiz.
CARD_CREATE_COIN_REWARD = 2
CARD_REVIEW_COIN_REWARD = 1
# Cards in a set before it moves into review and unlocks the quiz (was 50).
SET_CARD_LIMIT = 20
# Wrong current passwords allowed per account in PASSWORD_FAIL_WINDOW seconds
# (password change and account deletion).
PASSWORD_FAIL_LIMIT = 5
PASSWORD_FAIL_WINDOW = 15 * 60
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


class CardReviewRequest(BaseModel):
    flashcard_id: UUID


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class DeleteAccountRequest(BaseModel):
    password: str = Field(max_length=200)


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


def get_word_rows_by_phrase(phrase: str) -> list[dict[str, Any]]:
    """Words with this suggested search (search phrase or one of the more searches), e.g.
    "dad holding a baby" -> father, so typing a hint shows the same pictures as clicking it."""
    query = (
        "SELECT word_id, word, part_of_speech, senses FROM public.word w "
        "WHERE part_of_speech IS NOT NULL AND senses <> '[]'::jsonb AND EXISTS ("
        "  SELECT 1 FROM jsonb_array_elements(w.senses) AS sense "
        "  WHERE LOWER(sense->>'search_phrase') = %s OR EXISTS ("
        "    SELECT 1 FROM jsonb_array_elements_text(sense->'more_searches') AS more WHERE LOWER(more) = %s)) "
        "ORDER BY CASE part_of_speech WHEN 'noun' THEN 0 WHEN 'verb' THEN 1 ELSE 2 END"
    )
    with get_connection("fetch word by suggested search") as connection, connection.cursor() as cursor:
        cursor.execute(query, (phrase, phrase))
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


def check_new_password(password: str) -> None:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if len(password.encode()) > PASSWORD_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Password must be at most 72 characters.")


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
    if set_row is not None:
        # A set that already holds SET_CARD_LIMIT cards (for example after the limit was
        # lowered from 50) moves into review, and a new set starts.
        cursor.execute(
            "SELECT COUNT(*) AS card_count FROM flashcard WHERE user_id = %s AND set_id = %s",
            (user_id, set_row["set_id"]),
        )
        if cursor.fetchone()["card_count"] >= SET_CARD_LIMIT:
            cursor.execute(
                "UPDATE user_flashcard_sets SET status = 'in_review', is_active = FALSE "
                "WHERE set_id = %s AND user_id = %s",
                (set_row["set_id"], user_id),
            )
            set_row = None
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


def word_hints(row: dict[str, Any]) -> list[dict[str, Any]]:
    """A word's meanings and suggested picture searches, as the Draw page shows them."""
    return [{
        "partOfSpeech": row["part_of_speech"],
        "senses": [{
            "definition": sense["definition"],
            "searchPhrase": sense["search_phrase"],
            "moreSearches": sense.get("more_searches", []),
        } for sense in row["senses"] or []],
    }]


def award_coins_once(cursor: Any, user_id: str, amount: int, reason: str) -> tuple[int | None, bool]:
    """Add coins unless this reason was already paid. Returns (balance, awarded).

    The profile row is locked first, so two requests for the same reason cannot both pay.
    """
    cursor.execute("SELECT total_coins FROM profiles WHERE user_id = %s FOR UPDATE", (user_id,))
    profile = cursor.fetchone()
    if profile is None:
        return None, False
    cursor.execute(
        "SELECT 1 FROM coin_transactions WHERE user_id = %s AND reason = %s",
        (user_id, reason),
    )
    if cursor.fetchone() is not None:
        return profile["total_coins"], False
    cursor.execute(
        "INSERT INTO coin_transactions (user_id, amount, reason) VALUES (%s, %s, %s)",
        (user_id, amount, reason),
    )
    cursor.execute(
        "UPDATE profiles SET total_coins = total_coins + %s WHERE user_id = %s RETURNING total_coins",
        (amount, user_id),
    )
    return cursor.fetchone()["total_coins"], True


def revoke_sessions(user_id: str, keep_token: str | None = None) -> None:
    """Sign the account out everywhere, except the session with keep_token (if given)."""
    keep_key = session_key(keep_token) if keep_token else None
    with get_session_store("revoke sessions") as store:
        stale = [key for key in store.scan_iter(match=f"{SESSION_KEY_PREFIX}*", count=500)
                 if key != keep_key and store.get(key) == str(user_id)]
        if stale:
            store.delete(*stale)


def check_password_attempt(user_id: str, password: str) -> None:
    """Raise 401 for a wrong current password and 429 after too many wrong tries."""
    fail_key = f"mangos:password-fail:{user_id}"
    with get_session_store("check password attempts") as store:
        failures = int(store.get(fail_key) or 0)
    if failures >= PASSWORD_FAIL_LIMIT:
        raise HTTPException(status_code=429, detail="Too many wrong passwords. Please try again in 15 minutes.")
    with get_connection("check password") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT password_hash FROM users WHERE user_id = %s", (user_id,))
        row = cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Not logged in.")
    if not password_matches(password, row["password_hash"]):
        with get_session_store("count wrong password") as store:
            with store.pipeline() as pipe:
                pipe.incr(fail_key).expire(fail_key, PASSWORD_FAIL_WINDOW, nx=True).execute()
        raise HTTPException(status_code=401, detail="Your current password is not correct.")
    with get_session_store("reset password attempts") as store:
        store.delete(fail_key)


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
    check_new_password(password)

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
# "rules": a blank sheet of lined paper.
HIDDEN_FOR_SEARCH = {
    "shot": {5595906, 8341156, 1854203, 10573046, 3759024},
    "kitchen": {6712130, 5063295},
    "rules": {2500942},  # a blank sheet of lined paper
    "family": {2447163},  # hands linked together
    "parents": {2416718, 3120717, 10095583, 2579147, 10531368},  # close-ups of hands
}

# Pictures never shown in any search, by Pixabay ID: rude words written in the
# picture itself, which the tag filter cannot see.
# 6759667: a street sign with a swear word on it (tagged only "road sign, sign...").
# 310675: a rifle crossed with an arrow ("archery"; tagged only "arrow, silhouette, archery").
# 613708: a fantasy archer in a revealing outfit ("archery").
# "love": love locks on a bridge and close-up old hands do not show love.
# "melt" and "melting": a cloudy iceberg picture.
HIDDEN_FOR_SEARCH["melt"] = HIDDEN_FOR_SEARCH["melting"] = {1866516}
# "aid", "aids", "first aid": a series of wooden dolls getting heart massage after an accident.
for word in ("aid", "aids", "first aid"):
    HIDDEN_FOR_SEARCH[word] = {850489, 850481, 851240, 850486, 850485, 957433, 957436, 850482, 851239}
# "cave": a cenote with people swimming in it.
HIDDEN_FOR_SEARCH["cave"] = HIDDEN_FOR_SEARCH["caves"] = {5066180}
# "clothes": an old French fashion drawing.
HIDDEN_FOR_SEARCH["clothes"] = HIDDEN_FOR_SEARCH["clothing"] = {1297196}
HIDDEN_FOR_SEARCH["love"] = {505878, 2906458}
HIDDEN_EVERYWHERE = {6759667, 310675, 613708, 7808776, 2690541,
                     5187986, 3905685, 4763065, 1571343,  # from "strange": trailer, wall of eyes, prison display, Marvel
                     1867485, 2961974, 828726,  # from "arm": a tattooed woman, a makeup portrait, a gym workout
                     2591693, 2591692,  # from "police": riot police at a protest
                     1846250,  # from "chest": a shirtless bodybuilder
                     2150164,  # from "shower": a man bathing under a waterfall
                     8643149,  # from "bathroom": a drawing of a woman relaxing in a bathroom
                     8397145,  # a sad angel in chains in a dungeon
                     7110208,  # from "bones": a praying skeleton
                     1838330, 3519153}  # from "pants": a man falling, legs in tights


# Checked pictures shown first for a search that is not a vocabulary word, by Pixabay ID.
# "shooting": archery (a girl at an archery range, two targets with arrows); Pixabay's
# own results for it are shooting stars, cameras and basketball.
FIRST_FOR_SEARCH = {
    "shooting": [2721785, 472932, 2886223],
    "rules": [3772063, 1622517],  # "Follow the Rules!" chalkboard, a checklist on a clipboard
}
# Real photos of a dad with his children: holding a baby, carrying them on his shoulders,
# sledding, building a sandcastle, playing kitchen. Pixabay's own results are mostly whole
# families and silhouettes.
# Shown on their own (no other results), plus two cartoons of a dad with his children.
DAD_WITH_KIDS = [5093047, 3765979, 6623844, 8696694, 1431789, 413480, 10123892, 1294906, 149865]
ONLY_FIRST_FOR_SEARCH = {"dad with kids", "dad with kid", "father with kids", "father and kids", "dad and kid", "father and kid"}
for _search in ONLY_FIRST_FOR_SEARCH:
    FIRST_FOR_SEARCH[_search] = DAD_WITH_KIDS
# "family": three cartoons of a whole family first. "parents": a mom and dad with their children
# first, instead of close-ups of hands.
FIRST_FOR_SEARCH["family"] = [1299084, 5033990, 1082921]
FIRST_FOR_SEARCH["parents"] = [9050396, 6475821, 10156021, 6398107]
# "repeat": arrows going round in a cycle first; Pixabay's own results are mostly repeating
# wallpaper patterns, so only four of those follow.
FIRST_FOR_SEARCH["repeat"] = [150123, 1968246, 6568981, 7098828, 2019530, 8729280, 2935463, 151635]
# "cycle": tricycles and unicycles (Pixabay shows only bicycles), and arrows going round,
# before the bicycle results.
FIRST_FOR_SEARCH["cycle"] = [8362684, 5132234, 9199030, 2677579, 150123, 7098828]
# How many pictures in total for a search, when fewer than 12 should follow the checked ones.
# "cycle": the six above and only two of Pixabay's bicycles.
TOTAL_FOR_SEARCH = {"cycle": 8}
# "acceptable" (a hint for "fine"): Pixabay has no picture of the word, only check marks and
# unrelated word art, so it shows the checked "fine" pictures on their own.
FIRST_FOR_SEARCH["acceptable"] = [1468680, 8572773, 6781191, 307289, 1299636]
ONLY_FIRST_FOR_SEARCH.add("acceptable")
# "negative": Pixabay shows film negatives. Minus signs, then sad and upset faces.
FIRST_FOR_SEARCH["negative"] = [24843, 151678, 1428080, 9389326, 440352]
ONLY_FIRST_FOR_SEARCH.add("negative")
# "split": Pixabay shows a city called Split and gymnasts. Fruit split into halves.
FIRST_FOR_SEARCH["split"] = [511479, 3651037, 815072, 7127148, 756386]
ONLY_FIRST_FOR_SEARCH.add("split")
# "women": a group of women, chosen by hand (an open search brings fashion and model photos).
FIRST_FOR_SEARCH["women"] = [3104635, 2567915]
ONLY_FIRST_FOR_SEARCH.add("women")
# "women's life" and similar: the same women pictures (Pixabay shows dolphins for "life").
for word in [f"{who}{life}" for who in ("woman", "women", "womans", "womens", "woman's", "women's", "womens'",
                                         "female", "females", "female's")
             for life in ("", " life", " lives")] + ["lady", "ladies", "lady's life", "ladies life"]:
    FIRST_FOR_SEARCH[word] = FIRST_FOR_SEARCH["women"]
    ONLY_FIRST_FOR_SEARCH.add(word)
# "man's life" and similar: the checked "man" pictures (Pixabay shows an old man paddling a boat).
for word in [f"{who}{life}" for who in ("man", "men", "mans", "mens", "man's", "men's", "mens'",
                                         "male", "males", "male's")
             for life in ("", " life", " lives")] + ["gentleman", "gentlemen"]:
    FIRST_FOR_SEARCH[word] = [2194457, 613601, 1836445, 3803551]
    ONLY_FIRST_FOR_SEARCH.add(word)
# "driving": Pixabay shows angry drivers. The checked "drive" pictures instead.
FIRST_FOR_SEARCH["driving"] = [10153221, 1866521, 3092580, 7243436]
ONLY_FIRST_FOR_SEARCH.add("driving")
# "fire": the checked campfires and fireplaces from "hot" ("burn" is a blocked word).
FIRST_FOR_SEARCH["fire"] = [1867275, 123784, 2178749, 1975215]
ONLY_FIRST_FOR_SEARCH.add("fire")
# "fear", "scared", "afraid": cartoon scared faces instead of frightening photos.
for word in ("fear", "scared", "afraid"):
    FIRST_FOR_SEARCH[word] = [4584552, 4004029, 1683129, 4836210, 1958283]
    ONLY_FIRST_FOR_SEARCH.add(word)
# "mom", "mommy" and other names for mother: the checked "mother" pictures (Pixabay shows
# Christmas elves for "mommy").
for word in ("mom", "mommy", "mum", "mummy mom", "mama", "momma", "mamma", "mommies", "moms"):
    FIRST_FOR_SEARCH[word] = [7361023, 3389671, 4100420, 84628]
    ONLY_FIRST_FOR_SEARCH.add(word)
# "dad", "daddy" and other names for father: the checked "father" pictures.
for word in ("dad", "daddy", "dads", "daddies", "papa", "father figure"):
    FIRST_FOR_SEARCH[word] = [1294906, 149865, 5093047, 3765979]
    ONLY_FIRST_FOR_SEARCH.add(word)
# "gym", "workout" and "dumbbells": only dumbbells, no people.
for word in ("gym", "gym workout", "workout", "dumbbell", "dumbbells"):
    FIRST_FOR_SEARCH[word] = [2465478, 594143, 1284616, 595529]
    ONLY_FIRST_FOR_SEARCH.add(word)


# Searches that used to be open Pixabay searches with some pictures hidden; now fixed to the
# pictures they showed (December 2026), since only checked pictures are shown.
FIRST_FOR_SEARCH["aid"] = [543041, 6797470, 1010903, 24298, 1849086, 1015453, 3116999, 158454, 5484873, 151873, 1010904]
FIRST_FOR_SEARCH["aids"] = [543041, 6797470, 1010903, 24298, 1849086, 1015453, 3116999, 158454, 5484873, 151873, 1010904]
FIRST_FOR_SEARCH["cave"] = [3029665, 1835825, 2750995, 8105949, 1835823, 8063737, 1839298, 2608985, 8673761, 767573, 540123, 9817865]
FIRST_FOR_SEARCH["caves"] = [2750995, 3184019]
FIRST_FOR_SEARCH["clothes"] = [5961193]
FIRST_FOR_SEARCH["clothing"] = [5961193, 10593794, 1850082, 10599525, 1283863, 10612505, 1853504, 613601, 10599901, 10579034, 2047596, 1741487]
FIRST_FOR_SEARCH["first aid"] = [62643, 1849086, 306058, 4089599, 24298, 1010903, 1732523, 3082670, 5484873, 955339, 1015453]
FIRST_FOR_SEARCH["kitchen"] = [9288111, 2165756, 532651, 2486092, 819362, 1974841, 1417239, 1171462, 1940174, 2174593, 943245, 1868396]
FIRST_FOR_SEARCH["love"] = [2757831, 8239223, 2258681, 22194, 8564951, 10531368, 7188730, 1807500, 2483926]
FIRST_FOR_SEARCH["melt"] = [1954827, 7096769, 4498677, 10422309, 7125386, 1762861, 1163897, 1608570, 10389331, 8654238, 2731215, 4041185]
FIRST_FOR_SEARCH["melting"] = [1954827, 1166564, 1274894, 1868139, 1125335, 6779681, 570500, 8195933, 926426, 1224804, 6932230]
FIRST_FOR_SEARCH["shot"] = [108622, 30012, 1869428, 10591674, 1215279, 1274661, 2258651, 1327847, 805537, 846352, 4152982]


# "care" and "caring": harmless words, fixed to checked pictures (hands holding, a seedling,
# a parent and baby, brushing teeth; a doctor, hugs, feeding a cat).
for _search in ("care", "cares", "cared", "take care", "taking care"):
    FIRST_FOR_SEARCH[_search] = [7306978, 1681181, 2516133, 24232, 571741, 1838658, 22194, 10531368, 84628, 2935723]
for _search in ("caring", "caregiver"):
    FIRST_FOR_SEARCH[_search] = [8859070, 1973778, 938729, 10595409, 10544988, 1015657, 1197111, 5074959, 440313, 8743656]


def singular_of(word: str) -> str | None:
    """"results" -> "result", "families" -> "family"; None for words that are not plurals."""
    if " " in word or len(word) < 4:
        return None
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return None


def hint_pictures_of(word_row: dict[str, Any], hint: str) -> tuple[int, list[int]] | None:
    """(meaning number, picture IDs) when a meaning lists this hint in "hint_pictures"."""
    for sense_index, sense in enumerate(word_row["senses"] or []):
        ids = {k.casefold(): v for k, v in (sense.get("hint_pictures") or {}).items()}.get(hint)
        if ids:
            return sense_index, ids
    return None


def only_this_hint(picked: dict[str, Any], word_row: dict[str, Any], hint: str) -> dict[str, Any]:
    """A hint's own pictures, when the word lists them in "hint_pictures" (e.g. result's
    "crossing the finish line" shows the runner). The word itself still shows every picture."""
    found = hint_pictures_of(word_row, hint)
    if found:
        sense_index, ids = found
        by_id = {image["id"]: image for image in picked.get("images", [])}
        images = [by_id[i] for i in ids if i in by_id]
        if images:
            group = next((g for g in picked.get("groups", []) if g.get("sense") == sense_index),
                         {"part": word_row["part_of_speech"], "sense": sense_index})
            return picked | {"images": images, "groups": [group | {"images": images}]}
    return picked


def edit_distance(a: str, b: str) -> int:
    """Letters to add, remove, change or swap to turn a into b ("scorebord" -> "scoreboard": 1)."""
    previous_row, row = None, list(range(len(b) + 1))
    for i, letter in enumerate(a, 1):
        before, row = row, [i] + [0] * len(b)
        for j, other in enumerate(b, 1):
            row[j] = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (letter != other))
            if previous_row and i > 1 and j > 1 and letter == b[j - 2] and a[i - 2] == other:
                row[j] = min(row[j], previous_row[j - 2] + 1)
        previous_row = before
    return row[-1]


SPELLING_TARGETS: dict[str, Any] = {"loaded": 0.0, "targets": []}


def closest_word_or_hint(query: str) -> tuple[str, dict[str, Any]] | None:
    """The vocabulary word or suggested search a misspelled search meant ("giraf" -> giraffe).

    Only used when Pixabay finds nothing, so a real word ("horse") is never changed. One letter
    off for 4 to 6 letters, two for longer searches; words win over hints when equally close.
    """
    if len(query) < 4:
        return None
    if time.monotonic() - SPELLING_TARGETS["loaded"] > 600:
        with get_connection("load words for spelling") as connection, connection.cursor() as cursor:
            cursor.execute("SELECT word_id, word, part_of_speech, senses FROM public.word "
                           "WHERE part_of_speech IS NOT NULL AND senses <> '[]'::jsonb")
            rows = cursor.fetchall()
        targets = []
        for row in rows:
            if not any(sense.get("pixabay_image_ids") for sense in row["senses"] or []):
                continue
            targets.append((row["word"].casefold(), True, row))
            for sense in row["senses"] or []:
                hints = [sense["search_phrase"], *sense.get("more_searches", []), *(sense.get("hint_pictures") or {})]
                targets += [(hint.casefold(), False, row) for hint in dict.fromkeys(hints)]
        SPELLING_TARGETS.update(loaded=time.monotonic(), targets=targets)
    allowed = 1 if len(query) <= 6 else 2
    best = None
    for text, is_word, row in SPELLING_TARGETS["targets"]:
        if abs(len(text) - len(query)) > allowed:
            continue
        distance = edit_distance(query, text)
        if distance <= allowed and (best is None or (distance, not is_word) < best[0]):
            best = ((distance, not is_word), text, row)
    return (best[1], best[2]) if best else None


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
    # Only the vocabulary words, their suggested searches and the hand-checked searches in
    # FIRST_FOR_SEARCH show pictures; open Pixabay searches showed unsafe pictures ("waiters").
    word_rows = get_drawable_word_rows(query)
    if not word_rows:
        for base, parts in other_forms(query):
            # "results" -> result, "waiting" -> wait. "news" is not "new": plurals are nouns.
            word_rows = [row for row in get_drawable_word_rows(base) if row["part_of_speech"] in parts]
            if word_rows:
                query = base
                break
    for word_row in word_rows:
        if any(sense.get("pixabay_image_ids") for sense in word_row["senses"] or []):
            return picked_pictures(query, key, word_row=word_row) | searched
    # Words that mean a suggested search ("waiters" -> "waiter serving") show its pictures.
    query = SAME_AS_HINT.get(query, query)
    # A suggested search typed in ("dad holding a baby", "waiter serving") shows that word's
    # hand-picked pictures, or that hint's own pictures when the word lists them.
    phrases = dict.fromkeys([query, " ".join(singular_of(part) or part for part in query.split())])
    for phrase in phrases:
        for word_row in get_word_rows_by_phrase(phrase):
            if any(sense.get("pixabay_image_ids") for sense in word_row["senses"] or []):
                picked = picked_pictures(word_row["word"].casefold(), key, word_row=word_row)
                return only_this_hint(picked, word_row, phrase) | {"searched": phrase}
    if query not in FIRST_FOR_SEARCH and singular_of(query) in FIRST_FOR_SEARCH:
        query = singular_of(query)  # "families" -> family
    if query in FIRST_FOR_SEARCH:
        return without_hidden(first_pictures(query, key), query) | searched
    # A misspelling ("scorebord", "telling a frend") shows the closest word's or hint's pictures.
    # Real words that are not on the list ("horse", "night") are not changed to a look-alike.
    found = closest_word_or_hint(query)
    if found and not is_real_word(query, key, user_id):
        text, word_row = found
        picked = picked_pictures(word_row["word"].casefold(), key, word_row=word_row)
        return only_this_hint(picked, word_row, text) | {"searched": text, "corrected": True}
    raise HTTPException(status_code=404, detail="Pictures are only for our vocabulary words. Try one, such as dog or house.")


def is_real_word(query: str, key: str, user_id: str) -> bool:
    """Whether Pixabay knows the typed words: a misspelling ("scorebord") finds pictures that are
    not tagged with it. Only used to decide this; Pixabay's own pictures are never shown."""
    cache_key = f"mangos:images:real-word:v1:{hash_token(query)}"
    with get_session_store("check spelling") as store:
        cached = store.get(cache_key)
        if cached is not None:
            return cached == "1"
        with store.pipeline() as pipe:
            count, _ = pipe.incr(f"mangos:images:rate:{user_id}").expire(
                f"mangos:images:rate:{user_id}", 60, nx=True).execute()
        if count > 10:
            raise HTTPException(status_code=429, detail="Please wait a minute before searching again.")
        try:
            images = fetch_images(query, key)["images"]
        except ImageSearchError:
            return False  # the closest vocabulary word's checked pictures show instead
        tag_sets = [set(re.findall(r"[a-z]+", str(image.get("description", "")).casefold())) for image in images]
        real = bool(tag_sets) and all(
            len(word) < 3 or any({word, singular_of(word)} & tags for tags in tag_sets) for word in query.split())
        store.set(cache_key, "1" if real else "0", ex=86400)
        return real


SAME_AS_HINT = {word: "waiter serving" for word in ("waiter", "waiters", "waitress", "waitresses")}


def other_forms(word: str) -> list[tuple[str, set[str]]]:
    """Base forms to look up when a single word is not a vocabulary word: plurals and "-s"
    verbs ("dogs", "runs"), and "-ing" or "-ed" verbs ("waiting", "smiled", "running")."""
    if " " in word or len(word) < 4:
        return []
    forms = []
    if singular_of(word):
        forms.append((singular_of(word), {"noun", "verb"}))
    if word.endswith(("ses", "xes", "zes", "ches", "shes")):
        forms.append((word[:-2], {"noun", "verb"}))  # boxes -> box, but cares is not car
    for ending in ("ing", "ed"):
        stem = word[: -len(ending)]
        if word.endswith(ending) and len(stem) >= 2:
            forms += [(stem, {"verb"}), (stem + "e", {"verb"})]
            if len(stem) >= 3 and stem[-1] == stem[-2]:
                forms.append((stem[:-1], {"verb"}))  # running -> run
            if ending == "ed" and stem.endswith("i"):
                forms.append((stem[:-1] + "y", {"verb"}))  # tried -> try
    return forms


def first_pictures(query: str, key: str) -> dict[str, Any]:
    """The hand-checked pictures listed in FIRST_FOR_SEARCH (e.g. "mom", "fire")."""
    # Bump when FIRST_FOR_SEARCH changes.
    cache_key = f"mangos:images:first:v1:{hash_token(query)}"
    with get_session_store("load checked pictures") as store:
        cached = store.get(cache_key)
        if cached:
            return json.loads(cached)
        images = []
        for image_id in FIRST_FOR_SEARCH[query]:
            try:
                image = fetch_image_by_id(image_id, key)
            except ImageSearchError as error:
                if error.status != 400:
                    raise HTTPException(status_code=error.status, detail=error.message) from None
                image = None  # deleted from Pixabay
            if image:
                images.append(image)
        result = {"images": images}
        store.set(cache_key, json.dumps(result), ex=86400)
        return result


def picked_pictures(
    word: str,
    key: str,
    part_of_speech: str | None = None,
    word_row: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fetch curated pictures stored on a drawable word row."""
    # Bump the version when words.json pictures change, so learners do not see old picks for 24 hours.
    cache_key = f"mangos:images:picked:v29:{word}:{part_of_speech or (word_row or {}).get('part_of_speech', 'any')}"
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
                    if error.status != 400:
                        raise HTTPException(status_code=error.status, detail=error.message) from None
                    image = None  # deleted from Pixabay; the word's other pictures still show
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
            # Nouns first: they are the easiest words to search for and draw.
            "ORDER BY CASE w.part_of_speech WHEN 'noun' THEN 0 ELSE 1 END, RANDOM() "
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

    return {
        "word_id": str(row["word_id"]),
        "word": row["word"],
        "part_of_speech": row["part_of_speech"],
        "set_id": str(set_row["set_id"]),
        "set_name": set_row["name"],
        "set_card_number": card_count + 1,
        "set_card_limit": SET_CARD_LIMIT,
        "hints": word_hints(row),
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
        if card_count >= SET_CARD_LIMIT and set_row["status"] == "in_progress":
            cursor.execute(
                "UPDATE user_flashcard_sets SET status = 'in_review', is_active = FALSE "
                "WHERE set_id = %s AND user_id = %s",
                (set_row["set_id"], user_id),
            )
            set_row["status"] = "in_review"
        coins, coins_awarded = award_coins_once(
            cursor, user_id, CARD_CREATE_COIN_REWARD, f"card_created:{flashcard_id}")

    return {
        "coins": coins,
        "coinsAwarded": CARD_CREATE_COIN_REWARD if coins_awarded else 0,
        "id": str(flashcard_id),
        "name": word_row["word"],
        "drawing": body.drawing,
        "setId": str(set_row["set_id"]),
        "setName": set_row["name"],
        "setStatus": set_row["status"],
        "setCardNumber": card_count,
        "setCompleted": set_row["status"] == "in_review",
    }


@app.get("/api/flashcards/{flashcard_id}")
def get_flashcard(flashcard_id: UUID, request: Request) -> dict[str, Any]:
    """One of the learner's own cards with its word's meanings and suggested searches,
    so editing a drawing shows the same help as creating it."""
    user_id = verified_user_id(request)
    with get_connection("fetch flash card") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT f.flashcard_id, f.set_id, w.word_id, w.word, w.part_of_speech, w.senses, p.drawing_url "
            "FROM flashcard f JOIN word w ON w.word_id = f.word_id "
            "LEFT JOIN user_flashcard_progress p ON p.user_id = f.user_id AND p.flashcard_id = f.flashcard_id "
            "WHERE f.flashcard_id = %s AND f.user_id = %s",
            (str(flashcard_id), user_id),
        )
        row = cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="That flash card could not be found.")
    return {
        "id": str(row["flashcard_id"]),
        "name": row["word"],
        "drawing": row["drawing_url"],
        "setId": str(row["set_id"]),
        "word_id": str(row["word_id"]),
        "word": row["word"],
        "part_of_speech": row["part_of_speech"],
        "hints": word_hints(row),
    }


@app.post("/api/review/card")
def record_card_review(body: CardReviewRequest, request: Request) -> dict[str, Any]:
    """Pays CARD_REVIEW_COIN_REWARD the first time each day a learner reviews one of their cards."""
    user_id = verified_user_id(request)
    with get_connection("record card review") as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT 1 FROM flashcard WHERE flashcard_id = %s AND user_id = %s",
            (str(body.flashcard_id), user_id),
        )
        if cursor.fetchone() is None:
            raise HTTPException(status_code=404, detail="That flash card could not be found.")
        cursor.execute("SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS today")
        today = cursor.fetchone()["today"]
        coins, awarded = award_coins_once(
            cursor, user_id, CARD_REVIEW_COIN_REWARD, f"card_review:{body.flashcard_id}:{today}")
    if coins is None:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return {"coins": coins, "coins_awarded": awarded, "amount": CARD_REVIEW_COIN_REWARD if awarded else 0}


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


@app.put("/api/account/password")
def change_password(body: PasswordChangeRequest, request: Request) -> dict[str, bool]:
    """Change the password after checking the current one. Other devices are signed out."""
    user_id = authenticated_user_id(request)
    check_new_password(body.new_password)
    if body.new_password == body.current_password:
        raise HTTPException(status_code=400, detail="Choose a new password that is different from the current one.")
    check_password_attempt(user_id, body.current_password)
    password_hash = bcrypt.hashpw(body.new_password.encode(), bcrypt.gensalt()).decode()
    with get_connection("change password") as connection, connection.cursor() as cursor:
        cursor.execute("UPDATE users SET password_hash = %s WHERE user_id = %s", (password_hash, user_id))
    revoke_sessions(user_id, keep_token=request.cookies.get(SESSION_COOKIE))
    return {"ok": True}


@app.delete("/api/account")
def delete_account(body: DeleteAccountRequest, request: Request, response: Response) -> dict[str, bool]:
    """Permanently delete the account and everything saved with it, after checking the password.

    Cards, drawings, sets, coins, pets, email and codes go with it (their foreign keys
    cascade from users; store purchases do not, so they are deleted first).
    """
    user_id = authenticated_user_id(request)
    check_password_attempt(user_id, body.password)
    with get_connection("delete account") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s FOR UPDATE", (user_id,))
        cursor.execute("DELETE FROM user_store_purchases WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
    revoke_sessions(user_id)
    with get_session_store("clear password attempts") as store:
        store.delete(f"mangos:password-fail:{user_id}")
    clear_session_cookie(response, request)
    return {"ok": True}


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
