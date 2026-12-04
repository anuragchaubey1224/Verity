from backend.db.postgres import _normalize


def test_sslmode_disable_overrides_remote_host_tls_default():
    url, connect_args = _normalize(
        "postgresql+asyncpg://postgres:password@postgres:5432/verity?sslmode=disable"
    )

    assert url == "postgresql+asyncpg://postgres:password@postgres:5432/verity"
    assert "ssl" not in connect_args
