import re

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.assistant.models import Conversation, Message


pytestmark = pytest.mark.django_db


def static_text(relative_path):
    return (settings.BASE_DIR / "static" / relative_path).read_text()


@pytest.fixture
def owner():
    return get_user_model().objects.create_user(email="particles@example.com", password="Particles-pass-9", is_verified=True)


@pytest.fixture
def conversation(owner):
    conversation = Conversation.objects.create(owner=owner, title="Laptop budget")
    Message.objects.create(conversation=conversation, role=Message.Role.USER, content="Find me a laptop")
    Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content="Here are three laptops to compare")
    return conversation


def assistant_pages(conversation):
    return (
        reverse("assistant:index"),
        reverse("assistant:new"),
        reverse("assistant:detail", args=[conversation.pk]),
    )


def test_assistant_pages_load_particle_assets_from_self_only(client, owner, conversation):
    client.force_login(owner)
    for url in assistant_pages(conversation):
        response = client.get(url)
        html = response.content.decode()

        assert response.status_code == 200
        assert "script-src 'self';" in response["Content-Security-Policy"]
        assert re.search(r'<script src="/static/js/assistant-particles\.js\?v=[\w-]+" defer></script>', html)
        assert re.search(r'<link rel="stylesheet" href="/static/css/assistant-particles\.css\?v=[\w-]+">', html)
        scripts = re.findall(r"<script\b[^>]*>", html)
        assert scripts and all('src="/static/' in tag for tag in scripts)
        assert not re.search(r"<[a-z][^>]*\son[a-z]+=", html)
        for host in ("googleapis", "bootstrap-icons", "jsdelivr", "cdnjs", "unpkg"):
            assert host not in html
        assert "NeuroCampus" not in html


def test_particles_only_load_on_assistant_pages(client, owner):
    client.force_login(owner)
    html = client.get(reverse("dashboard")).content.decode()

    assert "assistant-particles" not in html


def test_detail_marks_assistant_replies_for_the_reply_effect(client, owner, conversation):
    client.force_login(owner)
    html = client.get(reverse("assistant:detail", args=[conversation.pk])).content.decode()
    reply = conversation.messages.get(role=Message.Role.ASSISTANT)
    question = conversation.messages.get(role=Message.Role.USER)

    assert f'data-message-id="{reply.pk}"' in html
    assert f'data-message-id="{question.pk}"' in html
    assert html.count("data-reply-text") == 1
    assert re.search(r"<div data-reply-text>Here are three laptops to compare</div>", html)


def test_existing_chat_form_contract_is_unchanged(client, owner, conversation):
    client.force_login(owner)
    for url in assistant_pages(conversation)[1:]:
        html = client.get(url).content.decode()
        assert '<form method="post" class="chat-input-bar">' in html
        assert 'id="id_content" name="content"' in html
        assert "csrfmiddlewaretoken" in html

    response = client.post(reverse("assistant:detail", args=[conversation.pk]), {"content": "Which one is lightest?"})
    assert response.status_code == 302
    assert conversation.messages.filter(role=Message.Role.USER, content="Which one is lightest?").exists()


def test_index_keeps_workspace_section(client, owner):
    client.force_login(owner)
    html = client.get(reverse("assistant:index")).content.decode()

    assert "Your workspace" in html
    for label in ("Budgets", "Plans", "Tasks", "Shopping"):
        assert f"<strong>{label}</strong>" in html


def test_particle_script_is_contained_and_respects_device_and_motion():
    js = static_text("js/assistant-particles.js")

    # Nothing is fetched or sent; only on-page text is drawn.
    for call in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "eval(", "new Function"):
        assert call not in js
    assert "prefers-reduced-motion: reduce" in js
    assert "prefers-color-scheme: dark" in js
    assert "visibilitychange" in js and "cancelAnimationFrame" in js
    assert "hardwareConcurrency" in js
    assert re.search(r"Math\.min\(window\.devicePixelRatio \|\| 1, cap\)", js)
    assert "destination-out" in js  # theme-neutral trail, no dark wash
    assert "passive: true" in js
    assert "particles active" in js
    assert ".chat-input-bar textarea" in js and "data-reply-text" in js


def test_particle_canvas_never_blocks_the_page():
    css = static_text("css/assistant-particles.css")
    canvas_rule = re.search(r"\.pw-canvas \{([^}]*)\}", css).group(1)

    assert "position: fixed" in canvas_rule
    assert "z-index: -1" in canvas_rule
    assert "pointer-events: none" in canvas_rule
    assert "prefers-reduced-motion: reduce" in css
    assert "prefers-color-scheme: dark" in css
    assert "@import" not in css and "url(" not in css


def test_prompt_chips_notify_listeners_when_they_fill_the_box():
    js = static_text("js/app.js")
    chips = js[js.index("function setupPromptChips"):js.index("function setupCopyButtons")]

    assert 'dispatchEvent(new Event("input", { bubbles: true }))' in chips
