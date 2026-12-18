import asyncio

from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import connection
from redis.asyncio import Redis

from config.celery import app as celery_app

# One hung dependency cannot hang the endpoint.
CHECK_TIMEOUT = 2

OK = "ok"
ERROR = "error"


async def run_check(check) -> str:
    try:
        healthy = await asyncio.wait_for(check(), timeout=CHECK_TIMEOUT)
    except Exception:
        return ERROR
    return OK if healthy else ERROR


async def check_database() -> bool:
    # Django's database layer is synchronous, so the query runs in a thread.
    return await sync_to_async(select_one)()


def select_one() -> bool:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        return cursor.fetchone() == (1,)


async def check_redis() -> bool:
    # redis.asyncio waits on the event loop itself, without a thread.
    client = Redis.from_url(settings.CACHES["default"]["LOCATION"])
    try:
        return await client.ping()
    finally:
        await client.aclose()


async def check_worker() -> bool:
    # Celery's control API blocks, so it waits in its own thread.
    return await asyncio.to_thread(ping_worker)


def ping_worker() -> bool:
    # A fresh connection: pooled ones answer slowly after a Redis restart.
    # limit=1 returns at the first reply instead of waiting out the timeout.
    with celery_app.connection_for_write() as connection:
        replies = celery_app.control.ping(timeout=1, limit=1, connection=connection)
    return bool(replies)
