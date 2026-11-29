from fastapi import APIRouter, BackgroundTasks, Depends, status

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
def delete_me(
    background: BackgroundTasks,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> None:
    """Delete the caller's account here, with everything it owns, and refuse tokens issued before now. Their
    Microsoft sign-in, when that is configured, is deleted after the answer, so waiting for Microsoft never delays
    it (retried with the next deletion if it fails)."""
    container.auth.delete_account(user_id)
    background.add_task(container.auth.delete_waiting_sign_ins)
