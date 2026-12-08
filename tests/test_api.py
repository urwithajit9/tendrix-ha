"""The client against a real TLS server: the certificate pin (HUB-060) and the token (HUB-061)."""

import datetime
import hashlib
import ssl

import aiohttp
import pytest
from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from custom_components.tendrix.api import (
    TendrixApi,
    TendrixAuthError,
    TendrixFingerprintError,
    TendrixRequestError,
    parse_fingerprint,
)

from .conftest import SITE, SITE_BODY, TOKEN


def _self_signed(tmp_path):
    """A certificate like the one the hub makes on first boot: self-signed, no CA."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Tendrix hub {SITE}")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    der = cert.public_bytes(serialization.Encoding.DER)
    return cert_path, key_path, hashlib.sha256(der).hexdigest()


@pytest.fixture
async def hub(tmp_path, socket_enabled):
    """A stand-in hub on 127.0.0.1 that checks the bearer token like hub-api does."""
    seen: list[tuple[str, object]] = []

    @web.middleware
    async def require_token(request, handler):
        if request.headers.get("Authorization") != f"Bearer {TOKEN}":
            return web.json_response(
                {"type": "about:blank", "title": "Unauthorized", "status": 401},
                status=401,
            )
        return await handler(request)

    async def site(request):
        if request.match_info["site"] != SITE:
            return web.json_response({"title": "Not Found", "status": 404}, status=404)
        return web.json_response(SITE_BODY)

    async def water(request):
        body = await request.json()
        seen.append((request.path, body))
        if not 60 <= body["duration_s"] <= 900:
            return web.json_response(
                {"title": "Bad Request", "status": 400, "detail": "duration_s out of range"},
                status=400,
            )
        return web.json_response({"command_id": "c-1", "at": 1}, status=202)

    app = web.Application(middlewares=[require_token])
    app.router.add_get("/local/v1/sites/{site}", site)
    app.router.add_post("/local/v1/sites/{site}/zones/{zone}/water", water)

    cert_path, key_path, fingerprint = _self_signed(tmp_path)
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.load_cert_chain(cert_path, key_path)
    runner = web.AppRunner(app)
    await runner.setup()
    site_ = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=ctx)
    await site_.start()
    port = site_._server.sockets[0].getsockname()[1]
    yield port, fingerprint, seen
    await runner.cleanup()


def test_fingerprint_accepts_the_forms_people_paste():
    hexd = "ab" * 32
    assert parse_fingerprint(hexd) == bytes.fromhex(hexd)
    assert parse_fingerprint(":".join(["AB"] * 32)) == bytes.fromhex(hexd)
    assert parse_fingerprint(f"SHA256 Fingerprint={':'.join(['ab'] * 32)}\n") == bytes.fromhex(hexd)


@pytest.mark.parametrize("bad", ["", "ab" * 31, "ab" * 33, "zz" * 32, "ab" * 20])
def test_fingerprint_rejects_anything_but_a_sha256(bad):
    with pytest.raises(ValueError):
        parse_fingerprint(bad)


async def test_pinned_hub_with_the_right_token_answers(hub):
    port, fingerprint, _ = hub
    async with aiohttp.ClientSession() as session:
        api = TendrixApi(session, "127.0.0.1", port, SITE, TOKEN, fingerprint)
        assert (await api.site())["id"] == SITE


async def test_a_different_certificate_is_refused_even_with_a_good_token(hub):
    """A different certificate means a different hub (serve.rs): never send it the token's answer."""
    port, _, _ = hub
    async with aiohttp.ClientSession() as session:
        api = TendrixApi(session, "127.0.0.1", port, SITE, TOKEN, "00" * 32)
        with pytest.raises(TendrixFingerprintError):
            await api.site()


async def test_a_wrong_token_is_an_auth_error(hub):
    port, fingerprint, _ = hub
    async with aiohttp.ClientSession() as session:
        api = TendrixApi(session, "127.0.0.1", port, SITE, "wrong", fingerprint)
        with pytest.raises(TendrixAuthError):
            await api.site()


async def test_water_now_posts_the_zone_and_duration_to_the_hub(hub):
    """The hub hands this to Cambium, which asks Heartwood (SAF-033); the client only asks."""
    port, fingerprint, seen = hub
    async with aiohttp.ClientSession() as session:
        api = TendrixApi(session, "127.0.0.1", port, SITE, TOKEN, fingerprint)
        await api.water_now(2, 120)
    assert seen == [(f"/local/v1/sites/{SITE}/zones/2/water", {"duration_s": 120})]


async def test_a_refused_command_carries_the_hubs_reason(hub):
    port, fingerprint, _ = hub
    async with aiohttp.ClientSession() as session:
        api = TendrixApi(session, "127.0.0.1", port, SITE, TOKEN, fingerprint)
        with pytest.raises(TendrixRequestError, match="out of range"):
            await api.water_now(2, 5)
