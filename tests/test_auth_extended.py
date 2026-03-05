import pytest
from dnaf.auth.extended import ExtendedAuth

def test_extended_auth_headers():
    api_key = "test_ext_api_key"
    auth = ExtendedAuth(api_key=api_key)
    
    headers = auth.get_auth_headers()
    assert headers["x-api-key"] == api_key

def test_extended_auth_missing_key():
    auth = ExtendedAuth(api_key=None)
    with pytest.raises(ValueError, match="API Key is missing"):
        auth.get_auth_headers()
