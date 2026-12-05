from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Query,
    Response,
    UploadFile,
    status,
)

from app.api.container import Container
from app.api.dependencies import get_container, get_current_user_id
from app.api.receipts.schemas import (
    ConfirmBody,
    PhotoLinkOut,
    ReceiptOut,
    ReceiptSearchOut,
    ReceiptSummaryOut,
)
from app.application.receipts.dtos import UploadReceiptRequest
from app.domain.receipts.files import MAX_FILE_BYTES
from app.domain.receipts.search import MAX_QUERY_LENGTH

router = APIRouter(prefix="/receipts", tags=["receipts"])


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=ReceiptSummaryOut)
def upload(
    file: UploadFile,
    background: BackgroundTasks,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> ReceiptSummaryOut:
    """Store the file and return straight away. The receipt is read in the background:
    poll `GET /receipts/{id}` until its status is `needs_review` or `failed`."""
    # Read one byte past the limit at most: enough for the service to see the file is too
    # large, without loading an arbitrarily big upload into memory.
    content = file.file.read(MAX_FILE_BYTES + 1)
    view = container.receipts.upload(user_id, UploadReceiptRequest(content=content, content_type=file.content_type))
    background.add_task(container.receipts.process, user_id, view.receipt.id)
    return ReceiptSummaryOut.from_receipt(view.receipt)


@router.post("/manual", status_code=status.HTTP_201_CREATED, response_model=ReceiptOut)
def create_manual(
    body: ConfirmBody,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> ReceiptOut:
    return ReceiptOut.from_view(container.receipts.create_manual(user_id, body.to_request()))


@router.get("", response_model=list[ReceiptSummaryOut])
def list_receipts(
    user_id: int = Depends(get_current_user_id), container: Container = Depends(get_container)
) -> list[ReceiptSummaryOut]:
    return [ReceiptSummaryOut.from_receipt(receipt) for receipt in container.receipts.list_all(user_id)]


# Before /{receipt_id}, so "search" is never read as a receipt id.
@router.get("/search", response_model=ReceiptSearchOut)
def search(
    q: str = Query(min_length=1, max_length=MAX_QUERY_LENGTH),
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> ReceiptSearchOut:
    """The confirmed receipts matching `q` in every month: shop, category and items. See `domain.receipts.search`."""
    return ReceiptSearchOut.from_search(container.receipts.search(user_id, q))


@router.get("/{receipt_id}", response_model=ReceiptOut)
def get_receipt(
    receipt_id: int,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> ReceiptOut:
    return ReceiptOut.from_view(container.receipts.get(user_id, receipt_id))


@router.get(
    "/{receipt_id}/photo",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}}},
)
def get_photo(
    receipt_id: int,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> Response:
    """The photo the receipt was read from. 404 when the receipt has none (`has_photo` is false)."""
    photo = container.receipts.photo(user_id, receipt_id)
    # A receipt's photo never changes, so the phone may keep it; `private` keeps shared caches from storing it.
    return Response(photo.content, media_type=photo.content_type, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/{receipt_id}/photo-link", response_model=PhotoLinkOut)
def get_photo_link(
    receipt_id: int,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> PhotoLinkOut:
    """A private, time-limited link to the photo's cloud copy, which the phone loads directly (D083). 404 as for
    GET /receipts/{id}/photo when the receipt has no photo; `url` null when the photo is not in the cloud."""
    link = container.receipts.photo_link(user_id, receipt_id)
    return PhotoLinkOut(url=link.url if link else None, expires_at=link.expires_at if link else None)


@router.post("/{receipt_id}/confirm", response_model=ReceiptOut)
def confirm(
    receipt_id: int,
    body: ConfirmBody,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> ReceiptOut:
    """Save the reviewed values. Also used to correct a receipt that is already confirmed."""
    return ReceiptOut.from_view(container.receipts.confirm(user_id, receipt_id, body.to_request()))


@router.delete("/{receipt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    receipt_id: int,
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> Response:
    container.receipts.delete(user_id, receipt_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
