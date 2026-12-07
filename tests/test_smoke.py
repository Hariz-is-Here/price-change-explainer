"""Smoke tests: the app answers and the launcher picks a free port."""

import socket

from fastapi.testclient import TestClient

from pce import __version__
from pce.launcher import HOST, find_free_port
from pce.web.app import app

client = TestClient(app, base_url=f"http://{HOST}:8765")


def test_home_page_loads():
    response = client.get("/")
    assert response.status_code == 200
    assert "Price change explainer" in response.text


def test_health_reports_version():
    response = client.get("/health")
    assert response.json() == {"status": "ok", "version": __version__}


def test_busy_port_is_skipped():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind((HOST, 0))
        busy.listen()
        taken = busy.getsockname()[1]
        assert find_free_port(preferred=taken) != taken
