"""Tests for interface/app.py — Supabase auth callback.

Only the auth callback is covered here. The Chainlit lifecycle handlers
(on_chat_start / on_chat_resume / on_message) depend on cl.user_session
and cl.context state that only exists at runtime inside a live Chainlit
server, so they are validated manually rather than unit-tested.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import chainlit as cl

from interface.app import auth_callback


def _fake_supabase_user(email: str = "lawyer@example.com", user_id: str = "abc-123"):
    user     = SimpleNamespace(email=email, id=user_id)
    response = SimpleNamespace(user=user)
    client   = MagicMock()
    client.auth.sign_in_with_password.return_value = response
    return client, user


class TestAuthCallback:
    def test_valid_credentials_returns_cl_user(self):
        client, user = _fake_supabase_user()

        with patch("interface.app.create_client", return_value=client):
            result = auth_callback("lawyer@example.com", "correct-password")

        assert isinstance(result, cl.User)
        assert result.identifier       == "lawyer@example.com"
        assert result.metadata["id"]   == "abc-123"

        client.auth.sign_in_with_password.assert_called_once_with(
            {"email": "lawyer@example.com", "password": "correct-password"}
        )

    def test_supabase_returns_no_user_returns_none(self):
        """Supabase responds but with user=None (should not happen, but defensive)."""
        client = MagicMock()
        client.auth.sign_in_with_password.return_value = SimpleNamespace(user=None)

        with patch("interface.app.create_client", return_value=client):
            result = auth_callback("lawyer@example.com", "whatever")

        assert result is None

    def test_supabase_raises_returns_none(self):
        """Bad credentials raise AuthApiError — callback must swallow and return None."""
        client = MagicMock()
        client.auth.sign_in_with_password.side_effect = Exception("Invalid login credentials")

        with patch("interface.app.create_client", return_value=client):
            result = auth_callback("lawyer@example.com", "wrong-password")

        assert result is None
