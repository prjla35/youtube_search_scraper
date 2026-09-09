import secrets
from typing import Optional
from fastapi import Header, Query, HTTPException, status, Depends
from app.config import settings

class AuthenticatedClient:
    def __init__(self, api_key: str, user_id: Optional[str] = None, user_plan: Optional[str] = None):
        self.api_key = api_key
        self.user_id = user_id
        self.user_plan = user_plan

async def verify_api_key(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    api_key_query: Optional[str] = Query(None, alias="api_key"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_plan: Optional[str] = Header(None, alias="X-User-Plan"),
) -> AuthenticatedClient:
    allowed_keys = settings.get_allowed_keys()
    
    # If no keys configured, permit (e.g. initial dev setup)
    if not allowed_keys:
        return AuthenticatedClient(api_key="none", user_id=x_user_id, user_plan=x_user_plan)

    provided_key = None
    if x_api_key:
        provided_key = x_api_key.strip()
    elif authorization and authorization.lower().startswith("bearer "):
        provided_key = authorization[7:].strip()
    elif api_key_query:
        provided_key = api_key_query.strip()

    if not provided_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API Key. Provide via 'X-API-Key' header or 'Authorization: Bearer <key>'.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    is_valid = any(secrets.compare_digest(provided_key, key) for key in allowed_keys)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API Key.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthenticatedClient(api_key=provided_key, user_id=x_user_id, user_plan=x_user_plan)
