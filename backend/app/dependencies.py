import logging
import httpx
from typing import Optional
from jose import jwt, JWTError
from fastapi import Depends, HTTPException, status, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)

# In-memory cache for Microsoft JWKS keys to avoid repeating network requests
_jwks_cache = None


async def get_jwks_keys():
    global _jwks_cache
    if _jwks_cache:
        return _jwks_cache

    if not settings.azure_tenant_id:
        return None

    try:
        config_url = f"https://login.microsoftonline.com/{settings.azure_tenant_id}/v2.0/.well-known/openid-configuration"
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(config_url)
            config = res.json()
            jwks_uri = config.get("jwks_uri")
            
            res_keys = await client.get(jwks_uri)
            _jwks_cache = res_keys.json()
            return _jwks_cache
    except Exception as e:
        logger.error(f"Failed to fetch Microsoft Entra ID OpenID configuration: {e}")
        return None


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    db: Session = Depends(get_db)
) -> User:
    # ── Offline / Dev Fallback ───────────────────────────────────────────────
    is_offline = not settings.azure_tenant_id or not settings.azure_client_id
    
    # If we are online and credentials are not provided, raise 401
    if not is_offline and not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # In offline fallback mode without credentials, return the dev user
    if is_offline and not credentials:
        dev_user = db.query(User).filter(User.id == "dev-user-001").first()
        if not dev_user:
            dev_user = User(
                id="dev-user-001",
                azure_oid="dev-oid-001",
                email="dev@infraplatform.local",
                display_name="Dev User",
                role="admin",  # Default to admin for offline development
            )
            db.add(dev_user)
            db.commit()
            db.refresh(dev_user)
        return dev_user

    token = credentials.credentials
    
    # Check if the token is a development/mock override token
    if token == "mock-dev-token":
        if settings.environment == "development" or is_offline:
            dev_user = db.query(User).filter(User.id == "dev-user-001").first()
            if not dev_user:
                dev_user = User(
                    id="dev-user-001",
                    azure_oid="dev-oid-001",
                    email="dev@infraplatform.local",
                    display_name="Dev User",
                    role="admin",
                )
                db.add(dev_user)
                db.commit()
                db.refresh(dev_user)
            return dev_user
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Mock credentials are not allowed in production.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # ── JWT Validation ────────────────────────────────────────────────────────
    try:
        jwks = await get_jwks_keys()
        if not jwks:
            raise JWTError("Could not retrieve JWKS keys.")

        # Decode token header to find Key ID (kid)
        unverified_header = jwt.get_unverified_header(token)
        kid = unverified_header.get("kid")
        if not kid:
            raise JWTError("Token missing 'kid' header.")

        # Find matching key in JWKS keys
        rsa_key = {}
        for key in jwks.get("keys", []):
            if key.get("kid") == kid:
                rsa_key = {
                    "kty": key.get("kty"),
                    "kid": key.get("kid"),
                    "use": key.get("use"),
                    "n": key.get("n"),
                    "e": key.get("e"),
                }
                break

        if not rsa_key:
            raise JWTError("No matching JWKS key found.")

        # Decode and validate token claims
        payload = jwt.decode(
            token,
            rsa_key,
            algorithms=["RS256"],
            audience=settings.azure_client_id,
            issuer=f"https://login.microsoftonline.com/{settings.azure_tenant_id}/v2.0",
        )

        # Extract Entra ID claims
        azure_oid = payload.get("oid")
        email = payload.get("email") or payload.get("preferred_username")
        display_name = payload.get("name") or "Entra User"

        if not azure_oid or not email:
            raise JWTError("Missing essential claims (oid, email) in JWT.")

    except JWTError as e:
        logger.warning(f"JWT Validation failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication credentials: {e}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # ── Database User Sync ──────────────────────────────────────────────────
    user = db.query(User).filter(User.azure_oid == azure_oid).first()
    
    # Determine role based on configured admin emails
    admin_list = [email.strip().lower() for email in settings.admin_emails.split(",") if email.strip()]
    role = "admin" if email.lower() in admin_list else "user"

    if not user:
        user = User(
            id=azure_oid,
            azure_oid=azure_oid,
            email=email,
            display_name=display_name,
            role=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        logger.info(f"Registered new user: {email} with role {role}")
    else:
        updated = False
        if user.role != role:
            user.role = role
            updated = True
        if user.display_name != display_name:
            user.display_name = display_name
            updated = True
        if updated:
            db.commit()
            db.refresh(user)

    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Enforces admin authorization. Endpoint raises 403 Forbidden for regular users."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operation restricted to administrators only."
        )
    return current_user
