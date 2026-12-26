"""Tests for Django Channels WebSocket consumers"""

import pytest
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from rest_framework_simplejwt.tokens import RefreshToken

from config.asgi import application
from projects.models import Project, Role, TeamMember

pytestmark = [pytest.mark.asyncio, pytest.mark.django_db(transaction=True)]


@pytest.fixture(autouse=True)
def in_memory_channel_layer(settings):
    """Use an in-memory channel layer, so the tests need no Redis."""
    settings.CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }


@database_sync_to_async
def create_user(username="testuser"):
    """Create a test user"""
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password="testpass123"
    )


@database_sync_to_async
def create_project(owner, members=()):
    """Create a project owned by owner, with the given team members"""
    project = Project.objects.create(title="Realtime Project", owner=owner)
    role, _ = Role.objects.get_or_create(
        key="developer", defaults={"display_name": "Developer", "color": "blue"}
    )
    for member in members:
        TeamMember.objects.create(project=project, user=member, role=role)
    return project


async def connect(user):
    """Open an authenticated notifications socket for user"""
    token = str(RefreshToken.for_user(user).access_token)
    communicator = WebsocketCommunicator(
        application, f"/ws/notifications/?token={token}"
    )
    connected, _ = await communicator.connect()
    assert connected
    return communicator


async def receives_project_event(communicator, project_id):
    """Send an event to project_<id> and report whether the socket got it"""
    # Let the consumer handle the messages sent before this call
    assert await communicator.receive_nothing(timeout=0.1)
    await get_channel_layer().group_send(
        f"project_{project_id}",
        {"type": "project_updated", "project_id": project_id},
    )
    if await communicator.receive_nothing(timeout=0.2):
        return False
    message = await communicator.receive_json_from()
    return message["type"] == "project_updated"


class TestNotificationConsumer:
    """Test NotificationConsumer WebSocket consumer"""

    async def test_consumer_connect_with_valid_token(self):
        """Test consumer accepts valid JWT token"""
        user = await create_user("validuser")
        communicator = await connect(user)
        await communicator.disconnect()

    async def test_consumer_rejects_invalid_token(self):
        """Test consumer rejects invalid JWT token"""
        communicator = WebsocketCommunicator(
            application, "/ws/notifications/?token=invalid-token"
        )

        connected, subprotocol = await communicator.connect()
        assert not connected

    async def test_consumer_rejects_no_token(self):
        """Test consumer rejects connection without token (unauthenticated)"""
        communicator = WebsocketCommunicator(application, "/ws/notifications/")

        connected, subprotocol = await communicator.connect()
        assert not connected

    async def test_consumer_unsubscribe_from_project(self):
        """After unsubscribing, project events are no longer delivered"""
        owner = await create_user("unsubuser")
        project = await create_project(owner)
        communicator = await connect(owner)

        await communicator.send_json_to(
            {"type": "subscribe_project", "project_id": project.id}
        )
        await communicator.send_json_to(
            {"type": "unsubscribe_project", "project_id": project.id}
        )
        assert not await receives_project_event(communicator, project.id)

        await communicator.disconnect()

    async def test_consumer_handles_disconnect(self):
        """Test consumer properly handles disconnection"""
        user = await create_user("discuser")
        communicator = await connect(user)

        await communicator.disconnect()

        # Try to send after disconnect should not raise
        await communicator.send_json_to({"type": "test"})

    async def test_consumer_receives_notification(self):
        """Notifications sent to the user's group reach the socket.

        Notifications come from the server through the channel layer, not
        from the client, so the test sends them that way.
        """
        user = await create_user("notifuser")
        communicator = await connect(user)

        await get_channel_layer().group_send(
            f"user_{user.id}",
            {
                "type": "notification_received",
                "title": "Test Notification",
                "message": "This is a test",
            },
        )

        response = await communicator.receive_json_from()
        assert response["type"] == "notification_received"
        assert response["title"] == "Test Notification"

        await communicator.disconnect()


class TestProjectSubscriptionAccess:
    """subscribe_project must apply the same access rule as the REST API"""

    async def test_owner_can_subscribe(self):
        owner = await create_user("owner")
        project = await create_project(owner)
        communicator = await connect(owner)

        await communicator.send_json_to(
            {"type": "subscribe_project", "project_id": project.id}
        )
        assert await receives_project_event(communicator, project.id)

        await communicator.disconnect()

    async def test_team_member_can_subscribe(self):
        owner = await create_user("owner")
        member = await create_user("member")
        project = await create_project(owner, members=[member])
        communicator = await connect(member)

        # The id may arrive as a string from JavaScript clients
        await communicator.send_json_to(
            {"type": "subscribe_project", "project_id": str(project.id)}
        )
        assert await receives_project_event(communicator, project.id)

        await communicator.disconnect()

    async def test_unrelated_user_cannot_subscribe(self):
        owner = await create_user("owner")
        outsider = await create_user("outsider")
        project = await create_project(owner)
        communicator = await connect(outsider)

        await communicator.send_json_to(
            {"type": "subscribe_project", "project_id": project.id}
        )
        assert not await receives_project_event(communicator, project.id)

        await communicator.disconnect()

    async def test_nonexistent_project_is_refused(self):
        user = await create_user("someone")
        communicator = await connect(user)

        await communicator.send_json_to(
            {"type": "subscribe_project", "project_id": 999999}
        )
        assert not await receives_project_event(communicator, 999999)

        await communicator.disconnect()

    @pytest.mark.parametrize("bad_id", ["abc", "1; DROP", None, -1, 0, 1.5, True, [1]])
    async def test_invalid_project_id_is_refused(self, bad_id):
        user = await create_user("someone")
        await create_project(user)
        communicator = await connect(user)

        await communicator.send_json_to(
            {"type": "subscribe_project", "project_id": bad_id}
        )
        # The connection stays usable and no group was joined
        assert await communicator.receive_nothing(timeout=0.2)

        await communicator.disconnect()
