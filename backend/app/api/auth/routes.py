from fastapi import APIRouter, Depends, status

from app.api.auth.schemas import UserOut
from app.api.container import Container
from app.api.dependencies import get_container, get_current_user_id

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=UserOut)
def me(
    user_id: int = Depends(get_current_user_id), container: Container = Depends(get_container)
) -> UserOut:
    user = container.auth.get_current_user(user_id)
    return UserOut.from_user(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(user_id: int = Depends(get_current_user_id), container: Container = Depends(get_container)) -> None:
    """Delete the caller's account here, with everything it owns, and refuse tokens issued before now. Their
    Microsoft sign-in stays."""
    container.auth.delete_account(user_id)
