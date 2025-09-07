import json
import httpx
import secrets
from fastapi import Request, HTTPException
from fastapi.responses import HTMLResponse
import redis.asyncio as redis
from integrations.integration_item import IntegrationItem  # adjust path if needed

# Redis connection
REDIS_URL = "rediss://default:AVNS_1LHGvnJ7Hlo4BSnOwML@valkey-107b9973-bibluroychowdhury-3ef8.j.aivencloud.com:16088"
redis_client = redis.from_url(REDIS_URL, decode_responses=True)

CLIENT_ID = "9d23c7ef-68e3-4e60-a61f-bc90cca5c44a"
CLIENT_SECRET = "29524ca9-e726-48f7-a6de-5d4b89300036"
REDIRECT_URI = "http://localhost:8000/integrations/oauth2callback/hubspot"
SCOPES = (
    "crm.objects.contacts.read "
    "crm.objects.contacts.write "
    "crm.objects.deals.read "
    "crm.schemas.contacts.read"
)

async def authorize_hubspot(user_id, org_id):
    """Returns the HubSpot OAuth authorization URL, storing state in Redis."""
    state = secrets.token_urlsafe(32)
    state_data = {
        "state": state,
        "user_id": user_id,
        "org_id": org_id,
    }
    redis_key = f"hubspot:oauth:state:{state}"
    await redis_client.setex(redis_key, 600, json.dumps(state_data))

    auth_url = (
        f"https://app.hubspot.com/oauth/authorize"
        f"?client_id={CLIENT_ID}"
        f"&redirect_uri={REDIRECT_URI}"
        f"&scope={SCOPES}"
        f"&state={state}"
    )
    return auth_url

async def handle_hubspot_oauth_callback(request: Request, *, debug_json=False):
    """
    Handles the callback from HubSpot OAuth flow, stores access token,
    and returns either a JSON (for debugging) or popup closer HTML (for production).
    """
    if request.query_params.get("error"):
        raise HTTPException(status_code=400, detail=request.query_params.get("error"))

    code = request.query_params.get("code")
    state = request.query_params.get("state")

    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing code or state.")

    redis_key = f"hubspot:oauth:state:{state}"
    stored_state_raw = await redis_client.get(redis_key)
    if not stored_state_raw:
        raise HTTPException(status_code=400, detail="Invalid OAuth state: not found")
    state_data = json.loads(stored_state_raw)
    user_id = state_data["user_id"]
    org_id = state_data["org_id"]
    await redis_client.delete(redis_key)

    # Exchange the code for tokens
    token_url = "https://api.hubapi.com/oauth/v1/token"
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    data = {
        "grant_type": "authorization_code",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
        "code": code,
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(token_url, data=data, headers=headers)
        if response.status_code != 200:
            raise HTTPException(status_code=400, detail="Token exchange failed")

        tokens = response.json()

    await redis_client.set(f"hubspot:tokens:{org_id}:{user_id}", json.dumps(tokens))

    if debug_json:
        # For debugging: return JSON info instead of closing popup
        return JSONResponse({
            "status": "success",
            "code": code,
            "user_id": user_id,
            "org_id": org_id,
            "tokens": tokens,
        })
    else:
        # Return popup closer for production
        return HTMLResponse(
            content="""<html><body><script>window.close();</script></body></html>""",
            status_code=200,
        )
    
async def get_hubspot_credentials(user_id: str, org_id: str):
    """Fetches stored credentials from Redis."""
    key = f"hubspot:tokens:{org_id}:{user_id}"
    credentials_json = await redis_client.get(key)
    if not credentials_json:
        raise HTTPException(status_code=404, detail="No credentials found")

    try:
        credentials = json.loads(credentials_json)
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="Corrupted credential data")

    return credentials

async def store_hubspot_credentials(user_id: str, org_id: str, credentials: dict):
    key = f"hubspot:tokens:{org_id}:{user_id}"
    await redis_client.set(key, json.dumps(credentials))

async def create_integration_item_metadata_object(response_json):
    """Converts HubSpot contact data into IntegrationItem objects."""
    items = []
    for contact in response_json.get("results", []):
        props = contact.get("properties", {})
        items.append(
            IntegrationItem(
                id=contact["id"],
                name=f"{props.get('firstname', '')} {props.get('lastname', '')}".strip(),
                email=props.get("email", ""),
                source="hubspot",
            )
        )
    return items

async def refresh_hubspot_token(credentials, user_id, org_id):
    refresh_token = credentials.get("refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh token missing")

    token_url = "https://api.hubapi.com/oauth/v1/token"
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    data = {
        "grant_type": "refresh_token",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
        "refresh_token": refresh_token,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(token_url, data=data, headers=headers)
        if resp.status_code != 200:
            raise HTTPException(status_code=401, detail=f"Failed to refresh token: {resp.text}")
        tokens = resp.json()

    # Persist new tokens
    await store_hubspot_credentials(user_id, org_id, tokens)
    return tokens

async def get_items_hubspot(credentials, user_id=None, org_id=None):
    # credentials may be str or dict
    if isinstance(credentials, str):
        credentials = json.loads(credentials)
    access_token = credentials.get("access_token")
    refresh_token = credentials.get("refresh_token")
    url = "https://api.hubapi.com/crm/v3/objects/contacts"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers=headers)
        # HubSpot returns 401 for expired token, but also may return 403 for bad tokens
        if response.status_code == 401 or (
            response.status_code == 403 and "EXPIRED_AUTHENTICATION" in response.text
        ):
            if not (user_id and org_id):
                raise HTTPException(status_code=401, detail="Token expired, user/org id required for refresh")
            # Attempt to refresh the token
            tokens = await refresh_hubspot_token(credentials, user_id, org_id)
            new_access_token = tokens.get("access_token")
            if not new_access_token:
                raise HTTPException(status_code=401, detail="Failed to refresh access token")
            # Retry with new access token
            headers["Authorization"] = f"Bearer {new_access_token}"
            response = await client.get(url, headers=headers)
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"HubSpot API error after refresh: {response.text}",
                )
        elif response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"HubSpot API error: {response.text}",
            )
        data = response.json()

    items = await create_integration_item_metadata_object(data)
    print("Integration Items:", items)
    return items