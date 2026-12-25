"""Bounded JSON requests with public DNS pinning and no redirects or proxy reuse."""

import http.client
import ipaddress
import json
import socket
from urllib.parse import urlencode, urlsplit

from django.core.exceptions import ValidationError


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, hostname, address, timeout):
        super().__init__(hostname, timeout=timeout)
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except Exception:
            sock.close()
            raise


def post_json(url, *, payload, headers, allowed_hosts, timeout, max_bytes):
    status, result = post_json_with_status(
        url, payload=payload, headers=headers, allowed_hosts=allowed_hosts, timeout=timeout, max_bytes=max_bytes,
    )
    if status != 200:
        raise RuntimeError("The configured AI provider is temporarily unavailable.")
    if not isinstance(result, dict):
        raise ValueError("Provider response must be an object.")
    return result


def post_json_with_status(url, *, payload, headers, allowed_hosts, timeout, max_bytes):
    """Like post_json, but returns (status, parsed JSON or None) and accepts JSON arrays."""
    return request_json_with_status(
        "POST", url, body=json.dumps(payload).encode(), headers=headers,
        allowed_hosts=allowed_hosts, timeout=timeout, max_bytes=max_bytes,
    )


def request_json_with_status(method, url, *, body=None, headers, allowed_hosts, timeout, max_bytes, params=None):
    """Send exact body bytes and return (status, parsed JSON or None).

    The URL itself may not carry a query; pass query values as `params` so they are encoded
    here, after the endpoint has been checked.
    """
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https" or parsed.hostname not in allowed_hosts
        or parsed.username or parsed.password or parsed.query or parsed.fragment
        or parsed.port not in (None, 443)
    ):
        raise ValidationError("Provider endpoint is not permitted.")
    records = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    addresses = {record[4][0] for record in records}
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValidationError("Provider must resolve to a public address.")
    connection = PinnedHTTPSConnection(parsed.hostname, sorted(addresses)[0], timeout)
    target = parsed.path or "/"
    if params:
        target += "?" + urlencode(params, doseq=True)
    try:
        connection.request(
            method, target, body=body,
            headers={"Content-Type": "application/json", "Accept": "application/json", **headers},
        )
        response = connection.getresponse()
        body = response.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise ValueError("Provider response exceeds the size limit.")
        if response.status != 200:
            try:
                return response.status, json.loads(body)
            except ValueError:
                return response.status, None
        return response.status, json.loads(body)
    finally:
        connection.close()
