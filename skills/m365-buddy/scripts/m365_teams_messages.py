"""m365_teams_messages.py — Microsoft Teams channel operations."""

from __future__ import annotations

from typing import Any

import m365_core_graph as graph


_MAX_PAGE_SIZE = 50


def list_joined_teams(token: str, *, limit: int | None = 50) -> list[dict]:
    """List teams where the signed-in user is a direct member."""
    items = graph.paged("/me/joinedTeams", token, limit=limit)
    return [_summarize_team(item) for item in items]


def list_channels(token: str, *, team_id: str, limit: int | None = 50) -> list[dict]:
    """List visible channels in a team."""
    params = {"$select": "id,displayName,description,membershipType,isArchived"}
    items = graph.paged(f"/teams/{team_id}/channels", token, params=params, limit=limit)
    return [_summarize_channel(item) for item in items]


def read_channel_messages(
    token: str,
    *,
    team_id: str,
    channel_id: str,
    limit: int | None = 20,
    include_replies: bool = False,
) -> list[dict]:
    """Read recent root messages from a Teams channel."""
    top = min(max(limit or 20, 1), _MAX_PAGE_SIZE)
    params: dict[str, Any] = {"$top": top}
    if include_replies:
        params["$expand"] = "replies"
    path = f"/teams/{team_id}/channels/{channel_id}/messages"
    items = graph.paged(path, token, params=params, limit=limit)
    return [_summarize_message(item, include_replies=include_replies) for item in items]


def post_channel_message(
    token: str,
    *,
    team_id: str,
    channel_id: str,
    content: str,
    html: bool = False,
) -> dict:
    """Post a new message to a Teams channel."""
    body: dict[str, Any] = {"body": {"content": content}}
    if html:
        body["body"]["contentType"] = "html"
    path = f"/teams/{team_id}/channels/{channel_id}/messages"
    message = graph.ok(graph.request("POST", path, token, json=body)).json()
    return _summarize_message(message, include_replies=False)


def _summarize_team(item: dict) -> dict:
    return {
        "id": item.get("id"),
        "displayName": item.get("displayName"),
        "description": item.get("description"),
        "isArchived": item.get("isArchived"),
        "tenantId": item.get("tenantId"),
    }


def _summarize_channel(item: dict) -> dict:
    return {
        "id": item.get("id"),
        "displayName": item.get("displayName"),
        "description": item.get("description"),
        "membershipType": item.get("membershipType"),
        "isArchived": item.get("isArchived"),
    }


def _summarize_message(item: dict, *, include_replies: bool) -> dict:
    body = item.get("body") or {}
    summary = {
        "id": item.get("id"),
        "replyToId": item.get("replyToId"),
        "etag": item.get("etag"),
        "messageType": item.get("messageType"),
        "createdDateTime": item.get("createdDateTime"),
        "lastModifiedDateTime": item.get("lastModifiedDateTime"),
        "deletedDateTime": item.get("deletedDateTime"),
        "subject": item.get("subject"),
        "importance": item.get("importance"),
        "locale": item.get("locale"),
        "webUrl": item.get("webUrl"),
        "from": _summarize_identity_set(item.get("from")),
        "body": {
            "contentType": body.get("contentType"),
            "content": body.get("content"),
        },
    }
    if include_replies and "replies" in item:
        summary["replies"] = [
            _summarize_message(reply, include_replies=False)
            for reply in item.get("replies") or []
        ]
    return summary


def _summarize_identity_set(identity_set: dict | None) -> dict | None:
    if not identity_set:
        return None
    for key in ("user", "application", "device"):
        identity = identity_set.get(key)
        if identity:
            return {
                "kind": key,
                "id": identity.get("id"),
                "displayName": identity.get("displayName"),
                "userIdentityType": identity.get("userIdentityType"),
            }
    return None
