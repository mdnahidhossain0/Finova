from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.assistant.models import Conversation
from apps.assistant.services import delete_conversation
from apps.audit.models import AuditEvent


pytestmark = pytest.mark.django_db


@pytest.fixture
def users():
    model = get_user_model()
    return (
        model.objects.create_user(email="chat-owner@example.com", password="Assistant-pass-9", is_verified=True),
        model.objects.create_user(email="chat-other@example.com", password="Assistant-pass-9", is_verified=True),
    )


@pytest.fixture
def conversation(users):
    return Conversation.objects.create(owner=users[0], title="Laptop under 500")


# ---------------------------------------------------------------- rename

def test_owner_can_rename_chat_without_reordering_it(client, users, conversation):
    owner, _ = users
    before = Conversation.objects.get(pk=conversation.pk).updated_at
    client.force_login(owner)

    response = client.post(
        reverse("assistant:rename_conversation", args=[conversation.pk]),
        {"title": "  Work   laptop  ", "next": reverse("assistant:index")},
    )

    conversation.refresh_from_db()
    assert response.status_code == 302
    assert response.url == reverse("assistant:index")
    assert conversation.title == "Work laptop"
    assert conversation.updated_at == before
    assert AuditEvent.objects.filter(actor=owner, action="assistant.conversation_renamed", object_id=str(conversation.pk)).exists()


def test_rename_page_renders_and_rejects_blank_or_long_names(client, users, conversation):
    client.force_login(users[0])
    url = reverse("assistant:rename_conversation", args=[conversation.pk])

    page = client.get(url)
    blank = client.post(url, {"title": "   "})
    too_long = client.post(url, {"title": "x" * 161})

    conversation.refresh_from_db()
    assert page.status_code == 200
    assert b'value="Laptop under 500"' in page.content
    assert blank.status_code == 400 and b"Enter a name for this chat." in blank.content
    assert too_long.status_code == 400
    assert conversation.title == "Laptop under 500"


def test_rename_ignores_off_site_next_url(client, users, conversation):
    client.force_login(users[0])

    response = client.post(
        reverse("assistant:rename_conversation", args=[conversation.pk]),
        {"title": "Renamed", "next": "https://evil.example/phish"},
    )

    assert response.url == reverse("assistant:detail", args=[conversation.pk])


def test_user_cannot_rename_another_users_or_deleted_chat(client, users, conversation):
    owner, other = users
    client.force_login(other)
    url = reverse("assistant:rename_conversation", args=[conversation.pk])

    assert client.post(url, {"title": "Mine now"}).status_code == 404
    assert client.get(url).status_code == 404

    delete_conversation(conversation=conversation, actor=owner)
    client.force_login(owner)
    assert client.post(url, {"title": "Back again"}).status_code == 404
    conversation.refresh_from_db()
    assert conversation.title == "Deleted conversation"


# ---------------------------------------------------------------- star

def test_owner_can_star_and_unstar_chat(client, users, conversation):
    client.force_login(users[0])
    url = reverse("assistant:star_conversation", args=[conversation.pk])

    starred = client.post(url, {"starred": "1"})
    conversation.refresh_from_db()
    assert starred.status_code == 302
    assert conversation.starred_at is not None

    client.post(url, {"starred": "0"})
    conversation.refresh_from_db()
    assert conversation.starred_at is None


def test_star_requires_post_and_ownership(client, users, conversation):
    client.force_login(users[1])
    url = reverse("assistant:star_conversation", args=[conversation.pk])

    assert client.post(url, {"starred": "1"}).status_code == 404
    client.force_login(users[0])
    assert client.get(url).status_code == 405
    conversation.refresh_from_db()
    assert conversation.starred_at is None


def test_chat_list_shows_starred_chats_in_their_own_group(client, users, conversation):
    owner, _ = users
    plain = Conversation.objects.create(owner=owner, title="Budget for a website")
    client.force_login(owner)
    client.post(reverse("assistant:star_conversation", args=[conversation.pk]), {"starred": "1"})

    response = client.get(reverse("assistant:index"))
    html = response.content.decode()

    assert list(response.context["starred_conversations"]) == [conversation]
    assert list(response.context["conversations"]) == [plain]
    assert "Starred" in html and "Recent" in html
    assert html.index("Laptop under 500") < html.index("Budget for a website")
    assert reverse("assistant:rename_conversation", args=[plain.pk]) in html
    assert reverse("assistant:delete_conversation", args=[plain.pk]) in html


def test_deleting_a_starred_chat_clears_the_star(users, conversation):
    owner, _ = users
    Conversation.objects.filter(pk=conversation.pk).update(starred_at="2026-11-21T10:00:00Z")

    delete_conversation(conversation=Conversation.objects.get(pk=conversation.pk), actor=owner)

    conversation.refresh_from_db()
    assert conversation.starred_at is None


# ---------------------------------------------------------------- voice

def test_microphone_is_allowed_only_on_chat_pages(client, users, conversation):
    client.force_login(users[0])

    for url in (reverse("assistant:new"), reverse("assistant:detail", args=[conversation.pk])):
        assert "microphone=(self)" in client.get(url).headers["Permissions-Policy"]

    for url in (reverse("assistant:index"), reverse("assistant:rename_conversation", args=[conversation.pk]), "/"):
        assert "microphone=()" in client.get(url).headers["Permissions-Policy"]


def test_chat_pages_offer_voice_input_and_chat_actions(client, users, conversation):
    client.force_login(users[0])

    detail = client.get(reverse("assistant:detail", args=[conversation.pk])).content.decode()
    new = client.get(reverse("assistant:new")).content.decode()

    for html in (detail, new):
        assert "data-voice-button" in html and "js/assistant-chat.js" in html
        assert '<form method="post" class="chat-input-bar">' in html
    assert reverse("assistant:star_conversation", args=[conversation.pk]) in detail
    assert reverse("assistant:rename_conversation", args=[conversation.pk]) in detail
    assert reverse("assistant:delete_conversation", args=[conversation.pk]) in detail


def test_voice_delete_command_only_opens_the_confirmation_page():
    js = (Path(settings.BASE_DIR) / "static/js/assistant-chat.js").read_text()

    assert "window.location.href = scope.dataset.deleteUrl" in js
    assert "postForm(scope.dataset.deleteUrl" not in js
    assert "webkitSpeechRecognition" in js and "button.hidden = false" in js
