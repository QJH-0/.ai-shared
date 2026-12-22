"""Outlook mail operations backed by Microsoft Graph."""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from urllib.parse import quote

import m365_core_graph as graph

_MAX_SIMPLE_ATTACHMENT_BYTES = 3 * 1024 * 1024
_MESSAGE_SELECT = ",".join([
    "id",
    "subject",
    "from",
    "receivedDateTime",
    "sentDateTime",
    "isRead",
    "hasAttachments",
    "importance",
    "webLink",
    "bodyPreview",
])
_READ_SELECT = _MESSAGE_SELECT + ",body,toRecipients,ccRecipients,bccRecipients,replyTo,internetMessageId"


def parse_addresses(values: list[str] | None) -> list[str]:
    """Accept repeated flags and comma-separated address lists."""
    addresses: list[str] = []
    for value in values or []:
        addresses.extend(part.strip() for part in value.split(",") if part.strip())
    return addresses


def list_messages(
    token: str,
    *,
    limit: int = 25,
    folder: str | None = None,
    unread: bool = False,
    from_address: str | None = None,
) -> list[dict]:
    if limit <= 0:
        raise ValueError("--limit must be positive.")
    url = _messages_url(folder)
    params: dict[str, str | int] = {
        "$top": min(limit, 100),
        "$select": _MESSAGE_SELECT,
        "$orderby": "receivedDateTime desc",
    }
    filters = []
    if unread:
        filters.append("isRead eq false")
    if from_address:
        safe_from = from_address.replace("'", "''")
        filters.append(f"from/emailAddress/address eq '{safe_from}'")
    if filters:
        params["$filter"] = " and ".join(filters)
    items = graph.paged(url, token, params=params, limit=limit)
    return [_summarize_message(item) for item in items]


def read_message(
    token: str,
    message_id: str,
    *,
    body_content_type: str = "text",
    include_attachments: bool = False,
) -> dict:
    headers = {"Prefer": f'outlook.body-content-type="{body_content_type}"'}
    msg = graph.ok(graph.request(
        "GET",
        f"/me/messages/{quote(message_id, safe='')}",
        token,
        params={"$select": _READ_SELECT},
        headers=headers,
    )).json()
    data = _summarize_message(msg)
    body = msg.get("body") or {}
    data.update({
        "body": {
            "contentType": body.get("contentType"),
            "content": body.get("content"),
        },
        "toRecipients": _recipients_summary(msg.get("toRecipients")),
        "ccRecipients": _recipients_summary(msg.get("ccRecipients")),
        "bccRecipients": _recipients_summary(msg.get("bccRecipients")),
        "replyTo": _recipients_summary(msg.get("replyTo")),
        "internetMessageId": msg.get("internetMessageId"),
    })
    if include_attachments:
        data["attachments"] = list_attachments(token, message_id)
    return data


def list_attachments(token: str, message_id: str) -> list[dict]:
    url = f"/me/messages/{quote(message_id, safe='')}/attachments"
    items = graph.paged(
        url,
        token,
        params={"$select": "id,name,contentType,size,isInline,lastModifiedDateTime"},
    )
    return [{
        "id": item.get("id"),
        "name": item.get("name"),
        "contentType": item.get("contentType"),
        "size": item.get("size"),
        "isInline": item.get("isInline"),
        "lastModifiedDateTime": item.get("lastModifiedDateTime"),
    } for item in items]


def send_message(
    token: str,
    *,
    to: list[str],
    subject: str,
    body: str,
    content_type: str = "Text",
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    attachments: list[str] | None = None,
    save_to_sent: bool = True,
) -> dict:
    message = _build_message(
        to=to,
        subject=subject,
        body=body,
        content_type=content_type,
        cc=cc,
        bcc=bcc,
        attachments=attachments,
    )
    payload = {"message": message, "saveToSentItems": save_to_sent}
    resp = graph.ok(graph.request("POST", "/me/sendMail", token, json=payload))
    return {"sent": True, "status": resp.status_code, "saveToSentItems": save_to_sent}


def create_draft(
    token: str,
    *,
    to: list[str],
    subject: str,
    body: str,
    content_type: str = "Text",
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    attachments: list[str] | None = None,
) -> dict:
    message = _build_message(
        to=to,
        subject=subject,
        body=body,
        content_type=content_type,
        cc=cc,
        bcc=bcc,
        attachments=attachments,
    )
    created = graph.ok(graph.request("POST", "/me/messages", token, json=message)).json()
    return _summarize_message(created)


def summarize_recent(
    token: str,
    *,
    limit: int = 20,
    folder: str | None = None,
    unread: bool = False,
) -> dict:
    messages = list_messages(token, limit=limit, folder=folder, unread=unread)
    unread_count = sum(1 for item in messages if item.get("isRead") is False)
    lines = []
    for item in messages[:limit]:
        sender = (item.get("from") or {}).get("address") or "unknown sender"
        subject = item.get("subject") or "(no subject)"
        preview = (item.get("bodyPreview") or "").replace("\n", " ").strip()
        state = "unread" if item.get("isRead") is False else "read"
        line = f"[{state}] {sender}: {subject}"
        if preview:
            line += f" — {preview[:180]}"
        lines.append(line)
    return {
        "count": len(messages),
        "unread": unread_count,
        "folder": folder or "default",
        "summary": lines,
        "messages": messages,
    }


def _messages_url(folder: str | None) -> str:
    if not folder:
        return "/me/messages"
    return f"/me/mailFolders/{quote(folder, safe='')}/messages"


def _build_message(
    *,
    to: list[str],
    subject: str,
    body: str,
    content_type: str,
    cc: list[str] | None,
    bcc: list[str] | None,
    attachments: list[str] | None,
) -> dict:
    if not to:
        raise ValueError("At least one --to recipient is required.")
    message: dict = {
        "subject": subject,
        "body": {"contentType": content_type, "content": body},
        "toRecipients": _recipient_payload(to),
    }
    if cc:
        message["ccRecipients"] = _recipient_payload(cc)
    if bcc:
        message["bccRecipients"] = _recipient_payload(bcc)
    if attachments:
        message["attachments"] = [_file_attachment(path) for path in attachments]
    return message


def _file_attachment(path_value: str) -> dict:
    path = Path(path_value).expanduser()
    size = path.stat().st_size
    if size > _MAX_SIMPLE_ATTACHMENT_BYTES:
        raise ValueError(
            f"Attachment is too large for simple mail send ({path}: {size} bytes). "
            "Share large files with `m365 files share` instead."
        )
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return {
        "@odata.type": "#microsoft.graph.fileAttachment",
        "name": path.name,
        "contentType": content_type,
        "contentBytes": base64.b64encode(path.read_bytes()).decode("ascii"),
    }


def _recipient_payload(addresses: list[str]) -> list[dict]:
    return [{"emailAddress": {"address": address}} for address in addresses]


def _recipients_summary(items: list[dict] | None) -> list[dict]:
    return [_email_summary(item.get("emailAddress") or {}) for item in items or []]


def _email_summary(email: dict) -> dict:
    return {"name": email.get("name"), "address": email.get("address")}


def _summarize_message(msg: dict) -> dict:
    sender = msg.get("from") or {}
    return {
        "id": msg.get("id"),
        "subject": msg.get("subject"),
        "from": _email_summary(sender.get("emailAddress") or {}),
        "receivedDateTime": msg.get("receivedDateTime"),
        "sentDateTime": msg.get("sentDateTime"),
        "isRead": msg.get("isRead"),
        "hasAttachments": msg.get("hasAttachments"),
        "importance": msg.get("importance"),
        "webLink": msg.get("webLink"),
        "bodyPreview": msg.get("bodyPreview"),
    }
