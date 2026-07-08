import os
from dotenv import load_dotenv

load_dotenv('.env', override=True)
client_id = os.getenv("CLIENT_ID")
client_secret = os.getenv("CLIENT_SECRET")
use_sso = os.getenv("USE_SSO").lower() == "true"
server_side_token_refersh = os.getenv("ENABLE_TOKEN_REFRESH_AT_SERVER_SIDE").lower() == "true"

def validate_client_credentials():
    if client_id == 'Insert_your_client_id_here' or client_id is None or client_secret == 'Insert_your_client_secret_here' or client_secret is None:
        print("*** Please set the CLIENT_ID & CLIENT_SECRET in environment variables or set Use_SSO to true. ***")
        raise Exception("Invalid client credentials")
    else:
        print("Using Client Credentials")

# If using Inidividual plan, set USE_SSO to true in .env
if use_sso:
    print("Using Single Sign-On (SSO)")
else:
    validate_client_credentials()

import authentication_provider 
import uuid
import httpx

def get_correlation_id():
    return str(uuid.uuid4())

def get_default_headers_based_on_authentication():
    default_headers = {
            "x-correlation-id": get_correlation_id(),
            'accept': '*/*',
            'Content-Type': 'application/json'
        }
    if use_sso:
        auth = authentication_provider.AuthenticationProvider()
        default_headers['Authorization'] = 'Bearer ' + auth.generate_auth_token()
    else:
        if server_side_token_refersh:
            auth = authentication_provider.AuthenticationProvider()
            default_headers['Authorization'] = 'Basic ' + auth.get_basic_credentials()

    return default_headers

def get_http_client_based_on_authentication(client_class):
    if use_sso:
        http_client=client_class(verify=certifi.where())
    else:
        if server_side_token_refersh:
            http_client=client_class(verify=certifi.where())
        else:
            auth = authentication_provider.AuthenticationProviderWithClientSideTokenRefresh()
            http_client=client_class(auth=auth,verify=certifi.where())
    return http_client
