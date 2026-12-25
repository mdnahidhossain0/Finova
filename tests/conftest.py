import pytest


@pytest.fixture(autouse=True)
def _private_kyc_media(settings, tmp_path):
    """Keep encrypted KYC test files out of the repository's media folder."""
    settings.KYC_MEDIA_ROOT = tmp_path / "kyc"
