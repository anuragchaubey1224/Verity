import pytest
from pydantic import ValidationError

from backend.api.schemas.research import IngestRequest
from backend.core.url_safety import validate_public_url


@pytest.mark.parametrize("source", [
    "/etc/passwd",
    ".env",
    "file:///etc/passwd",
    "http://127.0.0.1:8000/health",
    "http://localhost/",
    "http://10.0.0.5/",
    "http://169.254.169.254/latest/meta-data/",
    "http://[::1]/",
])
def test_rejects_local_and_private_sources(source):
    with pytest.raises(ValueError):
        validate_public_url(source)
    with pytest.raises(ValidationError):
        IngestRequest(source=source, title="x")


def test_accepts_public_address():
    assert validate_public_url("https://93.184.216.34/paper") == "https://93.184.216.34/paper"
