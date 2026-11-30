"""Signing a test user in: a token signed by the test key, and a first request, which creates the account."""

from tests import tokens


def sign_up(client, email: str, first_name: str = "Sam", gender: str = "male") -> dict:
    """Returns {"access_token": ..., "user": the profile the API holds}."""
    token = tokens.token(email=email, given_name=first_name, gender=gender)
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    return {"access_token": token, "user": me.json()}
