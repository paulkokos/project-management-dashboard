"""Access tests for websocket_service consumers.

These consumers are not in the live ASGI routing (config/asgi.py only
loads core.routing), so they are tested through a small router of their
own, with the user set in the scope as AuthMiddlewareStack would do.
"""

import pytest
from channels.db import database_sync_to_async
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser, User
from django.urls import re_path

from projects.models import Project
from websocket_service.consumers import NotificationConsumer, ProjectUpdateConsumer

pytestmark = [pytest.mark.asyncio, pytest.mark.django_db(transaction=True)]

router = URLRouter(
    [
        re_path(r"ws/projects/(?P<project_id>\w+)/$", ProjectUpdateConsumer.as_asgi()),
        re_path(r"ws/notifications/$", NotificationConsumer.as_asgi()),
    ]
)


@pytest.fixture(autouse=True)
def in_memory_channel_layer(settings):
    settings.CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }


@database_sync_to_async
def make_user_and_project(username):
    owner = User.objects.create_user(username=f"{username}-owner", password="x")
    other = User.objects.create_user(username=f"{username}-other", password="x")
    project = Project.objects.create(title="P", owner=owner)
    return owner, other, project


async def try_connect(path, user):
    communicator = WebsocketCommunicator(router, path)
    communicator.scope["user"] = user
    connected, _ = await communicator.connect()
    if connected:
        await communicator.disconnect()
    return connected


async def test_project_updates_owner_connects():
    owner, _, project = await make_user_and_project("a")
    assert await try_connect(f"/ws/projects/{project.id}/", owner)


async def test_project_updates_outsider_refused():
    _, other, project = await make_user_and_project("b")
    assert not await try_connect(f"/ws/projects/{project.id}/", other)


async def test_project_updates_anonymous_refused():
    _, _, project = await make_user_and_project("c")
    assert not await try_connect(f"/ws/projects/{project.id}/", AnonymousUser())


async def test_project_updates_non_numeric_id_refused():
    owner, _, _ = await make_user_and_project("d")
    assert not await try_connect("/ws/projects/abc/", owner)


async def test_notifications_anonymous_refused():
    assert not await try_connect("/ws/notifications/", AnonymousUser())
