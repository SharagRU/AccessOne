from dataclasses import dataclass
from fastapi import Header, HTTPException, status

DEV_TOKENS: dict[str, tuple[str, str, set[str]]] = {
    "dev-token-shopkeeper": ("user_shopkeeper_1", "operator", {"READ", "PREPARE", "EXECUTE"}),
    "dev-token-viewer": ("user_viewer_1", "viewer", {"READ"}),
    "dev-token-second-user": ("user_shopkeeper_2", "operator", {"READ", "PREPARE", "EXECUTE"}),
}


@dataclass
class Principal:
    user_id: str
    role: str
    scopes: set[str]


def get_current_principal(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> Principal:
    token: str | None = None
    if authorization:
        parts = authorization.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1].strip()
    elif x_api_key:
        token = x_api_key.strip()

    if not token or token not in DEV_TOKENS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication credentials",
        )

    user_id, role, scopes = DEV_TOKENS[token]
    return Principal(user_id=user_id, role=role, scopes=scopes)


def require_scope(principal: Principal, scope: str) -> None:
    if scope not in principal.scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing required permission scope: {scope}",
        )