"""Prompt editing lives on its own page (/admin/assistants/<id>/prompts), not nested in a table."""

from __future__ import annotations

import base64

from tests.helpers import make_assistant

BASIC_AUTH = {
    "Authorization": "Basic " + base64.b64encode(b"admin:test-token").decode()
}


def test_prompts_page_renders_and_links_from_assistants_list(client, auth):
    assistant_id = make_assistant(client, auth)

    listing = client.get("/admin/assistants", headers=BASIC_AUTH).text
    assert f"/admin/assistants/{assistant_id}/prompts" in listing

    page = client.get(f"/admin/assistants/{assistant_id}/prompts", headers=BASIC_AUTH)
    assert page.status_code == 200
    text = page.text
    assert "You are a test assistant" in text


def test_add_edit_delete_prompt_round_trip(client, auth):
    assistant_id = make_assistant(client, auth)
    base = f"/admin/assistants/{assistant_id}/prompts"

    add = client.post(
        f"{base}", data={"language": "fr", "text": "Bonjour"}, headers=BASIC_AUTH
    )
    assert add.status_code == 302
    page = client.get(base, headers=BASIC_AUTH).text
    assert "Bonjour" in page

    # the edit form's action (holding prompt_id) is written just before its own textarea content
    action_prefix = f"{base}/"
    start = page.rindex(action_prefix, 0, page.index("Bonjour")) + len(action_prefix)
    prompt_id = page[start:].split('"')[0]
    edited = client.post(
        f"{base}/{prompt_id}",
        data={"language": "fr", "text": "Salut"},
        headers=BASIC_AUTH,
    )
    assert edited.status_code == 302
    page = client.get(base, headers=BASIC_AUTH).text
    assert "Salut" in page and "Bonjour" not in page

    deleted = client.post(f"{base}/{prompt_id}/delete", headers=BASIC_AUTH)
    assert deleted.status_code == 302
    page = client.get(base, headers=BASIC_AUTH).text
    assert "Salut" not in page
