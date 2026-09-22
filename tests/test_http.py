"""Retry and download behaviour of the polite HTTP client."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from body_burden.http import PoliteClient


def client_for(responses: list[httpx.Response]) -> tuple[PoliteClient, list[int]]:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return responses[min(len(calls), len(responses)) - 1]

    return PoliteClient(min_interval_s=0, transport=httpx.MockTransport(handler)), calls


@pytest.fixture(autouse=True)
def _no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda _s: None)


def test_retries_transient_errors() -> None:
    client, calls = client_for(
        [httpx.Response(503), httpx.Response(429), httpx.Response(200, text="ok")]
    )
    assert client.get("https://example.org").text == "ok"
    assert len(calls) == 3


def test_does_not_retry_client_errors() -> None:
    client, calls = client_for([httpx.Response(404)])
    with pytest.raises(httpx.HTTPStatusError):
        client.get("https://example.org")
    assert len(calls) == 1


def test_download_is_atomic(tmp_path: Path) -> None:
    client, _ = client_for([httpx.Response(200, content=b"x" * 10)])
    dest = client.download("https://example.org/f.bin", tmp_path / "f.bin")
    assert dest.read_bytes() == b"x" * 10
    assert not (tmp_path / "f.bin.part").exists()
