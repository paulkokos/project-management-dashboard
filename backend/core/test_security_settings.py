"""Startup and health-check security settings"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.test import Client

BACKEND_DIR = Path(__file__).resolve().parent.parent


def load_settings(**env):
    """Import the settings in a fresh interpreter with the given environment."""
    clean_env = {
        k: v for k, v in os.environ.items() if k not in ("SECRET_KEY", "DEBUG")
    }
    clean_env.update(env)
    return subprocess.run(
        [sys.executable, "-c", "import config.settings"],
        cwd=BACKEND_DIR,
        env=clean_env,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "secret_key", [None, "", "REPLACE_ME", "django-insecure-change-me"]
)
def test_production_refuses_missing_or_placeholder_secret_key(secret_key):
    env = {"DEBUG": "False"}
    if secret_key is not None:
        env["SECRET_KEY"] = secret_key
    result = load_settings(**env)
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr


def test_production_starts_with_a_real_secret_key():
    result = load_settings(DEBUG="False", SECRET_KEY="a-real-key-" + "x" * 40)
    assert result.returncode == 0, result.stderr


def test_debug_mode_starts_without_secret_key():
    result = load_settings(DEBUG="True")
    assert result.returncode == 0, result.stderr


@pytest.mark.django_db
def test_health_endpoint_needs_no_login_and_hides_internals(settings):
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
    }
    response = Client().get("/api/health/")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["services"]["database"]["message"] == "Database connected"


def test_health_path_is_exempt_from_https_redirect():
    """Only the health path may be served over plain HTTP in production."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import config.settings as s; print(s.SECURE_SSL_REDIRECT, s.SECURE_REDIRECT_EXEMPT)",
        ],
        cwd=BACKEND_DIR,
        env={**os.environ, "DEBUG": "False", "SECRET_KEY": "k" * 50},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True ['^api/health/$']"
