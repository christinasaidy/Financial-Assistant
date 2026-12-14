import logging
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.application.notifications.budget_alerts import BudgetAlerts
from app.application.notifications.receipt_insights import notify_after_first_confirmation
from app.application.receipts.dtos import (
    ConfirmReceiptRequest,
    ReceiptPhoto,
    ReceiptSearch,
    ReceiptView,
    UploadReceiptRequest,
    to_view,
)
from app.application.receipts.interfaces import (
    FileArchive,
    FileLink,
    FileStorage,
    ReceiptExtractor,
)
from app.application.shared.unit_of_work import UnitOfWork, UnitOfWorkFactory
from app.domain.notifications.notification import (
    receipt_failed_notification,
    receipt_notification_keys,
    receipt_ready_notification,
)
from app.domain.receipts.errors import (
    DuplicateReceipt,
    ExtractionFailed,
    InvalidReceipt,
    PhotoNotFound,
    ReceiptNotFound,
)
from app.domain.receipts.extraction import (
    ExtractedReceipt,
    rounded_for_storage,
    to_draft_lines,
)
from app.domain.receipts.files import (
    content_type_for,
    extension_for,
    file_hash,
    is_photo,
    validate_size,
)
from app.domain.receipts.flags import NOT_A_RECEIPT
from app.domain.receipts.normalization import (
    MAX_NAME_WORDS,
    clean_extracted_name,
    match_known_name,
    name_key,
    names_for_prompt,
    normalize_brand,
    normalize_kind,
    normalize_printed_latin,
    normalize_product_name,
    normalize_search_words,
    shorten_name,
)
from app.domain.receipts.receipt import Receipt, validate_confirmation, validate_draft
from app.domain.receipts.search import find, search_words, suggestion, total_usd
from app.domain.receipts.status import ReceiptStatus, can_transition, transition
from app.domain.shared.exchange_rate import validate_rate

logger = logging.getLogger(__name__)

MAX_EXTRACTION_ATTEMPTS = 2  # one retry, then the receipt is marked failed and manual entry is offered
# A stored file younger than this may belong to an upload whose receipt is still being saved.
ORPHAN_MIN_AGE = timedelta(hours=24)
# The statuses a receipt may be claimed for reading from, as the state machine allows (only `uploaded` today).
_CLAIMABLE = tuple(status for status in ReceiptStatus if can_transition(status, ReceiptStatus.PROCESSING))
# How many of the user's item names the model is given to reuse (decision approved 2026-10-16; a judgment that keeps
# the prompt short, not measured).
KNOWN_NAMES_LIMIT = 200
MAX_SEARCH_RESULTS = 100  # matches shown; the count and the total cover them all
SEARCH_NAME_LIMIT = 5_000  # of each kind of name looked through for a suggestion


class ReceiptService:
    """The receipt flow: upload -> read with the vision model -> review -> confirm.

    Every method that touches user data opens one unit of work, so its changes are saved
    together or not at all, and always as the given user.

    Files are saved on the laptop first and read from there. With an `archive` (D083), each file is then copied to
    the cloud once its reading is over (write-behind: saving in the cloud first was measured 2.2 s slower per scan);
    the phone loads archived photos from the cloud, and a photo whose laptop copy is gone is read from the cloud.
    """

    def __init__(
        self,
        uow: UnitOfWorkFactory,
        storage: FileStorage,
        extractor: ReceiptExtractor,
        default_lbp_per_usd: Decimal,
        alerts: BudgetAlerts,
        today: Callable[[], date] = date.today,
        archive: FileArchive | None = None,
    ) -> None:
        self._uow = uow
        self._storage = storage
        self._archive = archive  # the cloud copy of the files (D083); None: files stay on the laptop only
        self._extractor = extractor
        self._default_lbp_per_usd = default_lbp_per_usd  # saved on receipts confirmed without a rate
        self._alerts = alerts  # budget notifications, checked after anything that changes spending
        self._today = today  # for the future-date review flag

    # --- upload and background reading ---

    def upload(self, user_id: int, request: UploadReceiptRequest) -> ReceiptView:
        """Store an uploaded receipt file. Reading it happens afterwards, in `process`."""
        extension = extension_for(request.content_type)
        validate_size(len(request.content))
        content_hash = file_hash(request.content)

        with self._uow(user_id) as work:
            existing_id = work.receipts.find_id_by_hash(content_hash)
            if existing_id is not None:
                raise DuplicateReceipt(existing_id)

            path = self._storage.save(user_id, request.content, extension)
            try:
                receipt_id = work.receipts.create(ReceiptStatus.UPLOADED, path, content_hash)
                receipt = work.receipts.get(receipt_id)
            except Exception:
                # Raised before the commit, so the transaction rolls back and no receipt points at this file.
                self._remove_file(path)
                raise
        # If the commit itself fails, the file is kept: the receipt may in fact be saved (a connection lost while
        # committing), and deleting its image would lose it. If not, the orphan clean-up finds the file later.
        assert receipt is not None
        return to_view(receipt, self._today())

    def process(self, user_id: int, receipt_id: int) -> None:
        """Read an uploaded receipt with the vision model and save the result as a draft for review. Then, with an
        archive, copy its file to the cloud: only after the reading, so the copy never shares the upload with it."""
        file_path = self._read(user_id, receipt_id)
        if file_path is not None:
            self._archive_file(user_id, receipt_id, file_path)

    def _read(self, user_id: int, receipt_id: int) -> str | None:
        """The reading itself. Returns the file it claimed (whatever came of the reading), or None when there was
        nothing to claim."""
        with self._uow(user_id) as work:
            # Checked and claimed in one step, so two calls for the same receipt cannot both read it. The claim
            # is an attempt number: only this attempt may save a result (second code review, finding 10).
            claim = work.receipts.claim_for_processing(receipt_id, _CLAIMABLE)
            if claim is None:
                return None
            categories = work.categories.list_all()
            recent = work.receipts.known_item_names(KNOWN_NAMES_LIMIT, MAX_NAME_WORDS)
            known_names = names_for_prompt(recent, KNOWN_NAMES_LIMIT)  # the domain rule stays the authority

        # The model call is slow, so it runs outside any database transaction.
        extracted = self._extract(
            receipt_id, claim.file_path, [category.name for category in categories], known_names
        )
        if extracted is None:
            self._mark_failed(user_id, receipt_id, claim.attempt)
            return claim.file_path
        if not extracted.is_receipt:
            # An answer, not an error, so it is not retried: the user retakes it or fills it in by hand.
            logger.info("Receipt %s is not a receipt, the reader says", receipt_id)
            self._mark_failed(user_id, receipt_id, claim.attempt, NOT_A_RECEIPT)
            return claim.file_path

        # From here the receipt is `processing`. Any error building or saving the draft is caught and the receipt is
        # marked `failed`, so the user can enter it by hand. That is a best effort, not a guarantee: if the database
        # is unreachable or the failure's own commit fails, or the process dies, the receipt stays `processing`. No
        # recovery job exists yet (deferred, third code review); the attempt number makes one safe to add later.
        try:
            extracted = rounded_for_storage(extracted)
            with self._uow(user_id) as work:
                names = [shorten_name(clean_extracted_name(line.normalized_name)) for line in extracted.lines]
                names += [normalize_kind(line.kind) for line in extracted.lines]  # category memory by kind too
                keys = [name_key(name) for name in names if name]
                lines = to_draft_lines(
                    extracted,
                    category_history=work.receipts.category_history(keys),
                    category_ids_by_name={category.name.lower(): category.id for category in categories},
                    known_names=known_names,
                )
                validate_draft(extracted.total, lines)  # e.g. an absurd amount the model invented
                vendor_id = work.vendors.find_by_name(extracted.vendor_name) if extracted.vendor_name else None
                if not work.receipts.save_extraction(receipt_id, claim.attempt, extracted, vendor_id, lines):
                    # Deleted, finished another way, or claimed by a later attempt while the model was reading.
                    logger.info("Receipt %s changed while it was being read; this result was discarded", receipt_id)
                    return claim.file_path
                work.notifications.add(receipt_ready_notification(receipt_id, extracted.vendor_name))
        except Exception:
            logger.exception("Could not save the draft for receipt %s; marking it failed", receipt_id)
            self._mark_failed(user_id, receipt_id, claim.attempt)
        return claim.file_path

    # --- review ---

    def confirm(self, user_id: int, receipt_id: int, request: ConfirmReceiptRequest) -> ReceiptView:
        """Save the reviewed receipt: vendor, receipt values and lines together, or nothing.
        Also used to correct a receipt that is already confirmed."""
        with self._uow(user_id, serialized=True) as work:  # moves budgets: see UnitOfWorkFactory
            receipt = work.receipts.get(receipt_id)
            if receipt is None:
                raise ReceiptNotFound
            self._apply_confirmation(work, receipt, request)
            confirmed = work.receipts.get(receipt_id)
        assert confirmed is not None
        return to_view(confirmed, self._today())

    def create_manual(
        self,
        user_id: int,
        request: ConfirmReceiptRequest,
        then: Callable[[UnitOfWork, int], None] | None = None,
    ) -> ReceiptView:
        """Fully manual entry: a receipt with no file, typed in and confirmed in one step.

        `then(work, receipt_id)` runs in the same transaction once the receipt is saved, so what it records (a
        subscription's payment) is saved with the receipt or not at all.

        With `request.name_untitled_lines`, a line typed without an item name gets the user's existing spelling for its
        description ("Ride" becomes "ride" when they already have "ride"), as a scanned line does. A name the caller
        gives is kept as typed, and without the flag a line with no name stays without one.

        With `request.request_key`, a Save that already went through (its answer lost on a bad connection) returns
        that receipt as it is, and `then` does not run again: one Save, one receipt."""
        with self._uow(user_id, serialized=True) as work:  # moves budgets: see UnitOfWorkFactory
            if request.request_key is not None:
                saved_id = work.receipts.find_id_by_request_key(request.request_key)
                if saved_id is not None:
                    saved = work.receipts.get(saved_id)
                    assert saved is not None
                    return to_view(saved, self._today())
            if request.name_untitled_lines and any(line.normalized_name is None for line in request.lines):
                known_names = work.receipts.known_item_names(KNOWN_NAMES_LIMIT, MAX_NAME_WORDS)
                request = replace(
                    request,
                    lines=[
                        line
                        if line.normalized_name is not None
                        else replace(line, normalized_name=match_known_name(normalize_product_name(line.description), known_names))
                        for line in request.lines
                    ],
                )
            receipt_id = work.receipts.create(ReceiptStatus.NEEDS_REVIEW, request_key=request.request_key)
            draft = work.receipts.get(receipt_id)
            assert draft is not None
            self._apply_confirmation(work, draft, request)
            if then is not None:
                then(work, receipt_id)
            confirmed = work.receipts.get(receipt_id)
        assert confirmed is not None
        return to_view(confirmed, self._today())

    # --- reading and deleting ---

    def get(self, user_id: int, receipt_id: int) -> ReceiptView:
        with self._uow(user_id) as work:
            receipt = work.receipts.get(receipt_id)
        if receipt is None:
            raise ReceiptNotFound
        return to_view(receipt, self._today())

    def photo(self, user_id: int, receipt_id: int) -> ReceiptPhoto:
        """The receipt's photo as it was uploaded. Only the receipt's owner reaches it: the lookup runs as that user."""
        with self._uow(user_id) as work:
            receipt = work.receipts.get(receipt_id)
        if receipt is None:
            raise ReceiptNotFound
        if not is_photo(receipt.file_path):
            raise PhotoNotFound
        assert receipt.file_path is not None
        try:
            content = self._read_file(receipt.file_path, receipt.file_archived)
        except FileNotFoundError:
            logger.warning("Receipt %s points at a photo that is not stored", receipt_id)
            raise PhotoNotFound from None
        return ReceiptPhoto(content, content_type_for(receipt.file_path))

    def photo_link(self, user_id: int, receipt_id: int) -> FileLink | None:
        """A private, time-limited cloud link to the receipt's photo, for the phone to load it directly. None when
        the photo is not archived (the archive is off, or the copy is not made yet): the phone then loads it through
        `photo`. Only the receipt's owner gets one: the lookup runs as that user."""
        with self._uow(user_id) as work:
            receipt = work.receipts.get(receipt_id)
        if receipt is None:
            raise ReceiptNotFound
        if not is_photo(receipt.file_path):
            raise PhotoNotFound
        assert receipt.file_path is not None
        if self._archive is None or not receipt.file_archived:
            return None
        return self._archive.link(receipt.file_path)

    def search(self, user_id: int, query: str) -> ReceiptSearch:
        """The confirmed receipts matching `query` in every month, newest first (see `domain.receipts.search`)."""
        words = search_words(query)
        if not words:
            return ReceiptSearch(query.strip(), (), 0, Decimal(0), None)
        with self._uow(user_id) as work:
            names = {category.id: category.name for category in work.categories.list_all()}
            matching = [id_ for id_, name in names.items() if any(word in name.casefold() for word in words)]
            hits = find(work.receipts.search_confirmed(words, matching), words, names)
            known = [] if hits else [*work.receipts.search_names(SEARCH_NAME_LIMIT), *names.values()]
        return ReceiptSearch(
            query=query.strip(),
            hits=hits[:MAX_SEARCH_RESULTS],
            count=len(hits),
            spent_usd=total_usd(hits, self._default_lbp_per_usd),
            suggestion=suggestion(query, known) if not hits else None,
        )

    def list_all(self, user_id: int) -> list[Receipt]:
        """The user's receipts, newest first, without their lines."""
        with self._uow(user_id) as work:
            return work.receipts.list_all()

    def delete(self, user_id: int, receipt_id: int) -> None:
        with self._uow(user_id, serialized=True) as work:  # moves budgets: see UnitOfWorkFactory
            receipt = work.receipts.get(receipt_id)
            if receipt is None:
                raise ReceiptNotFound
            work.receipts.delete(receipt_id)
            work.notifications.remove(receipt_notification_keys(receipt_id))  # "ready" / "could not read" are moot now
            self._alerts.check(work)
        # Only after the row is really gone, so a failed delete never loses the image. The receipt is deleted
        # either way; a file that cannot be removed now is left for the orphan clean-up, not reported as an error.
        if receipt.file_path:
            self._remove_file(receipt.file_path)

    # --- files no receipt points at ---

    def find_orphaned_files(self) -> dict[int, list[str]]:
        """Stored files that no receipt points at, by user: left by an upload whose save failed, a file that could
        not be removed when its receipt was deleted, or a half-written file. A receipt committed before the check
        always points at its file, so its image is not listed (second code review, finding 11).

        Limitation (third code review): only files older than ORPHAN_MIN_AGE count. That makes it very unlikely, but
        does not guarantee, that a file belongs to no upload still being saved: an upload whose transaction stays
        open past that age is not visible yet and its file would be listed. Nothing coordinates uploads with this
        check; run the clean-up by hand, at a quiet time, and look at the dry run first."""
        cutoff = datetime.now(UTC) - ORPHAN_MIN_AGE
        orphans: dict[int, list[str]] = {}
        stores: list[FileStorage | FileArchive] = [self._storage, *([self._archive] if self._archive else [])]
        for user_id in sorted({user_id for store in stores for user_id in store.user_ids()}):
            # A path names the same file on the laptop and in the archive: listed once, removed from both.
            old_files = sorted(
                {file.path for store in stores for file in store.list_files(user_id) if file.modified_at <= cutoff}
            )
            if not old_files:
                continue
            with self._uow(user_id) as work:  # as that user, so row-level security shows exactly their receipts
                referenced = work.receipts.file_paths()
            if found := [path for path in old_files if path not in referenced]:
                orphans[user_id] = found
        return orphans

    def remove_orphaned_files(self) -> dict[int, list[str]]:
        """Remove what `find_orphaned_files` finds, with the same limitation (an upload still uncommitted after
        ORPHAN_MIN_AGE). A file is never given to a later receipt (every upload gets a new random name), so a file
        that was a true orphan when checked stays one. Returns what was actually removed."""
        removed: dict[int, list[str]] = {}
        for user_id, paths in self.find_orphaned_files().items():
            if done := [path for path in paths if self._remove_file(path)]:
                removed[user_id] = done
        return removed

    # --- the cloud copy (D083) ---

    def archive_missing_files(self, copy: bool) -> dict[int, list[str]]:
        """The files with no cloud copy yet, by user: every file from before the archive, and any copy that failed
        after a reading. With `copy`, copies them and returns those copied; without, only lists them. Nothing to do
        without an archive."""
        if self._archive is None:
            return {}
        found: dict[int, list[str]] = {}
        for user_id in self._storage.user_ids():
            with self._uow(user_id) as work:  # as that user, so row-level security shows exactly their receipts
                missing = work.receipts.files_to_archive()
            paths = [path for receipt_id, path in missing if not copy or self._archive_file(user_id, receipt_id, path)]
            if paths:
                found[user_id] = paths
        return found

    def _archive_file(self, user_id: int, receipt_id: int, file_path: str) -> bool:
        """Copy the receipt's file to the archive and record it. A failure is logged, not raised: the laptop's copy
        is untouched, and `archive_missing_files` copies it later."""
        if self._archive is None:
            return False
        try:
            self._archive.save(file_path, self._storage.read(file_path), content_type_for(file_path))
            with self._uow(user_id) as work:
                marked = work.receipts.mark_file_archived(receipt_id, file_path)
        except Exception:
            logger.exception("Could not copy the file of receipt %s to the archive; it stays on the laptop", receipt_id)
            return False
        if not marked:
            # Deleted while it was copied: its removal may have run before the copy existed, so remove the copy now.
            self._remove_archived(file_path)
        return marked

    # --- helpers ---

    def _read_file(self, path: str, archived: bool) -> bytes:
        """The file from the laptop, or from the archive when the laptop's copy is gone. Raises FileNotFoundError
        when neither has it."""
        try:
            return self._storage.read(path)
        except FileNotFoundError:
            if self._archive is None or not archived:
                raise
            logger.warning("The file %s is not on the laptop; reading the archived copy", path)
            return self._archive.read(path)

    def _apply_confirmation(self, work: UnitOfWork, receipt: Receipt, request: ConfirmReceiptRequest) -> None:
        """Apply the user's reviewed values to a receipt, inside the caller's transaction."""
        currency = validate_confirmation(request.currency, request.total, request.lines, request.vendor_name)

        # Correcting an already confirmed receipt keeps it confirmed. Otherwise the move must be allowed.
        first_confirmation = receipt.status is not ReceiptStatus.CONFIRMED
        if first_confirmation:
            status = receipt.status
            if status is ReceiptStatus.FAILED:  # extraction failed, the user typed the values in
                status = transition(status, ReceiptStatus.NEEDS_REVIEW)
            transition(status, ReceiptStatus.CONFIRMED)

        allowed = {category.id for category in work.categories.list_all()}
        used = {request.primary_category_id, *(line.category_id for line in request.lines)} - {None}
        if not used <= allowed:
            raise InvalidReceipt("Unknown category")

        lines = [
            replace(
                line,
                description=line.description.strip(),
                normalized_name=normalize_product_name(line.normalized_name),  # kept as typed, only tidied
                brand=normalize_brand(line.brand),
                kind=normalize_kind(line.kind),
                search_words=normalize_search_words(line.search_words),
                printed_latin=normalize_printed_latin(line.printed_latin, line.description),
            )
            for line in request.lines
        ]
        # The rate is saved on the receipt so it is always converted at the rate of its own time.
        if request.lbp_per_usd is not None:
            rate, rate_source = request.lbp_per_usd, "user"
        elif receipt.lbp_per_usd is not None:  # a correction keeps the rate saved the first time
            rate, rate_source = receipt.lbp_per_usd, None
        else:
            rate, rate_source = self._default_lbp_per_usd, "default"
        validate_rate(rate)

        vendor_name = (request.vendor_name or "").strip()
        vendor_id = work.vendors.find_or_create(vendor_name) if vendor_name else None
        work.receipts.save_confirmed(
            receipt.id,
            vendor_id,
            request.receipt_date,
            currency,
            request.total,
            request.primary_category_id,
            lines,
            rate,
            rate_source,
        )
        self._alerts.check(work)  # covers confirming, correcting and manual entry
        if first_confirmation:  # D093: only the first confirmation, never a later correction
            work.notifications.remove(receipt_notification_keys(receipt.id))  # no longer waiting or failed
            notify_after_first_confirmation(work, receipt.id)

    def _remove_file(self, path: str) -> bool:
        """Remove the file from the laptop and from the archive. False when either copy is left behind."""
        try:
            self._storage.delete(path)
        except Exception:
            logger.exception("Could not remove the receipt file %s; it is left for the orphan clean-up", path)
            self._remove_archived(path)
            return False
        return self._remove_archived(path)

    def _remove_archived(self, path: str) -> bool:
        if self._archive is None:
            return True
        try:
            self._archive.delete(path)
            return True
        except Exception:
            logger.exception("Could not remove the archived file %s; it is left for the orphan clean-up", path)
            return False

    def _mark_failed(self, user_id: int, receipt_id: int, attempt: int, reason: str | None = None) -> None:
        with self._uow(user_id) as work:
            if not work.receipts.fail_processing(receipt_id, attempt, reason):
                return  # no longer this attempt's receipt: never mark a confirmed or deleted receipt failed
            receipt = work.receipts.get(receipt_id)
            assert receipt is not None
            work.notifications.add(receipt_failed_notification(receipt_id, receipt.created_at.date()))

    def _extract(
        self, receipt_id: int, file_path: str, category_names: Sequence[str], known_names: Sequence[str]
    ) -> ExtractedReceipt | None:
        # Any failure here returns None, and the caller marks the receipt `failed` (best effort, see `process`).
        try:
            content = self._storage.read(file_path)  # an upload being read has no cloud copy yet
            content_type = content_type_for(file_path)
        except Exception:
            logger.exception("Could not read the stored file for receipt %s", receipt_id)
            return None
        for attempt in range(1, MAX_EXTRACTION_ATTEMPTS + 1):
            try:
                return self._extractor.extract(content, content_type, category_names, known_names)
            except Exception as exc:
                # An ExtractionFailed already says what went wrong; anything else is a bug worth a traceback.
                logger.warning(
                    "Extraction attempt %s of %s failed for receipt %s: %s",
                    attempt,
                    MAX_EXTRACTION_ATTEMPTS,
                    receipt_id,
                    exc,
                    exc_info=not isinstance(exc, ExtractionFailed),
                )
        return None
