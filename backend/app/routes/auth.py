from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services.auth_service import create_access_token
from app.config import settings

router = APIRouter(
    prefix="/api",
    tags=["Authentication"]
)


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login", summary="Login to get JWT Token")
def login(request: LoginRequest):

    if (
        request.username != settings.ADMIN_USER
        or request.password != settings.ADMIN_PASS
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password"
        )

    access_token = create_access_token(
        data={"sub": request.username}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }