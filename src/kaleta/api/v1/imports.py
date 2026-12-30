# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/imports`` — parse and import bank statements, list the imports.

The body of an upload is the raw file, never multipart: FastAPI parses form
data before the router's auth dependency runs, and Starlette spools large parts
to disk. Here the route reads nothing until ``require_api_auth`` has passed,
refuses an oversized ``Content-Length`` up front, and counts bytes as it
streams so a lying or absent header cannot get past ``settings.max_upload_bytes``
either. The body stays in memory only, and the parse keeps nothing (KAL-CSV-042).
"""

from __future__ import annotations

import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.body import read_body
from kaleta.api.deps import get_session
from kaleta.config import settings
from kaleta.exceptions import PayloadTooLargeError, ValidationError
from kaleta.schemas.imports import (
    ImportColumnMapping,
    ImportCsvInspection,
    ImportDryRunResponse,
    ImportFileReadiness,
    ImportLimitsResponse,
    ImportMatchedRule,
    ImportParsedRowPreview,
    ImportParseResponse,
    ImportProfile,
    ImportProfileResponse,
    ImportResponse,
    ImportRowCounts,
    ImportRowError,
    ImportRowPreview,
    ImportRunResponse,
    ImportSkippedRow,
    ImportStatementMatch,
    ImportStatementMetadata,
    TransferWindow,
)
from kaleta.services.import_pipeline import (
    ImportOptions,
    ImportPipeline,
    InspectedUpload,
    RememberRule,
    UploadParse,
)
from kaleta.services.import_preferences import MAX_TRANSFER_PAIRING_DAYS
from kaleta.services.import_profiles import (
    ACCEPTED_EXTENSIONS,
    BANK_PROFILES,
    MAX_QUEUE_FILES,
    METADATA_PROFILES,
)
from kaleta.services.import_service import ColumnMapping, ImportService
from kaleta.services.transaction_service import DEFAULT_TRANSFER_PAIRING_DAYS

router = APIRouter(prefix="/imports", tags=["Imports"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not authenticated"},
    404: {"description": "The account is not one of the family's"},
    409: {"description": "Ambiguous account number, or the same file already imported"},
    413: {"description": "Body over the byte cap, or more rows than the row cap"},
    422: {
        "description": "Not ready (no account, no categories, currency mismatch, unmapped CSV), "
        "or a file name the import does not read"
    },
    423: {"description": "The token owner's data is locked"},
}

_PARSE_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not authenticated"},
    404: {"description": "The account is not one of the family's"},
    413: {"description": "Body over the byte cap"},
    422: {"description": "Empty body, or a file name the import does not read"},
    423: {"description": "The data is locked"},
}

#: A mapping in the query string: its fields are query parameters of their own.
MappingQuery = Annotated[ImportColumnMapping, Query()]


def _window(window: tuple[datetime.date, datetime.date] | None) -> TransferWindow | None:
    return None if window is None else TransferWindow(date_from=window[0], date_to=window[1])


async def _read_upload(request: Request, filename: str) -> bytes:
    """The request body, refused with 413 as soon as it passes the byte cap.

    The name is checked first, so a file of the wrong type is not read at all.
    """
    ImportPipeline.check_upload_name(filename)
    limit_mb = settings.max_upload_bytes // (1024 * 1024)
    too_large = PayloadTooLargeError(
        f"The file is larger than the {settings.max_upload_bytes}-byte upload limit.",
        message_key="import.file_too_large",
        params={"limit_mb": limit_mb},
    )
    body = await read_body(request, settings.max_upload_bytes, too_large)
    if not body:
        raise ValidationError("The request body is empty: send the statement file as the body.")
    return body


def _mapping(sent: ImportColumnMapping) -> ColumnMapping | None:
    """The service's mapping, or ``None`` when the query names no column."""
    return ColumnMapping.from_dict(sent.model_dump()) if sent.names_a_column() else None


def _mapping_out(mapping: ColumnMapping | None) -> ImportColumnMapping | None:
    return None if mapping is None else ImportColumnMapping.model_validate(mapping.to_dict())


def _strings(params: dict[str, Any]) -> dict[str, str]:
    return {name: str(value) for name, value in params.items()}


def _parse_response(filename: str, found: InspectedUpload) -> ImportParseResponse:
    parsed = found.parsed
    metadata = parsed.metadata
    inspection = parsed.inspection
    rule = found.rule
    match = found.statement_match
    return ImportParseResponse(
        filename=filename,
        profile=ImportProfile(parsed.profile),
        status=parsed.status,
        encoding=found.encoding,
        error_key=parsed.error_key,
        error_params=_strings(parsed.error_params),
        file_errors=parsed.file_errors,
        row_errors=[
            ImportRowError(
                line=e.line, message_key=e.message_key, params=_strings(e.params), message=e.message
            )
            for e in parsed.row_errors
        ],
        has_mapping_step=ImportService.has_mapping_step(parsed.profile),
        inspection=(
            None
            if inspection is None
            else ImportCsvInspection(
                delimiter=inspection.delimiter,
                headers=inspection.headers,
                sample_rows=inspection.sample_rows,
                total_rows=inspection.total_rows,
            )
        ),
        column_mapping=_mapping_out(parsed.column_mapping),
        detected_mapping=_mapping_out(parsed.detected_mapping),
        auto_mapping=_mapping_out(found.auto_mapping),
        metadata=(
            None
            if metadata is None
            else ImportStatementMetadata(
                client_name=metadata.client_name,
                account_type=metadata.account_type,
                currency=metadata.currency,
                account_number=metadata.account_number,
                date_from=metadata.date_from,
                date_to=metadata.date_to,
            )
        ),
        row_count=len(parsed.rows),
        preview=[
            ImportParsedRowPreview(
                row_index=row.row_index,
                date=row.date,
                amount=row.amount,
                description=row.description,
                kind=row.kind,
            )
            for row in found.preview
        ],
        counts=ImportRowCounts(
            expense=found.counts.expense,
            income=found.counts.income,
            transfer=found.counts.transfer,
        ),
        rule=(
            None
            if rule is None
            else ImportMatchedRule(
                id=rule.rule_id,
                filename_pattern=rule.pattern,
                account_id=rule.account_id,
                column_mapping=_mapping_out(rule.column_mapping),
            )
        ),
        filename_pattern=found.filename_pattern,
        account_id=found.account_id,
        statement_match=(
            ImportStatementMatch(auto_matched=match.auto_matched, ambiguous=False)
            if match is not None
            else ImportStatementMatch(auto_matched=False, ambiguous=True)
            if found.number_ambiguous
            else None
        ),
        remember_mapping=found.remember_mapping,
        readiness=ImportFileReadiness(
            stage=found.readiness.stage,
            reason_key=found.readiness.reason_key,
            reason_params=_strings(found.readiness.reason_params),
        ),
        currency_warning=found.currency_warning,
    )


@router.post(
    "/parse",
    response_model=ImportParseResponse,
    summary="Parse a statement for the import page",
    description=(
        "Reads one statement file and says what the import page needs to show it: the "
        "parse (status, headers and sample rows, the mapping used and the one detected, "
        "the encoding, the statement's own details, row and file errors), the first "
        "rows with their kinds and the counts, the filename rule that matched and the "
        "pattern Remember would save, the account found by the statement's number, where "
        "Remember starts, the file's readiness and the currency warning.\n\n"
        "Nothing is written and nothing is kept: a change of format or mapping sends the "
        "file again. Send the file itself as the body, not multipart. Bodies over "
        "`KALETA_MAX_UPLOAD_BYTES` get `413`; a name without one of the accepted "
        "extensions (`GET /imports/profiles`) gets `422`.\n\n"
        "With `new_file=true` (the upload) the filename rule's account and mapping win "
        "over the ones sent, and an mBank statement's number may name the account; with "
        "`new_file=false` (a re-parse) the settings sent are taken as they are. A mapping "
        "is sent when its query parameters name at least one column."
    ),
    responses=_PARSE_ERRORS,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"text/csv": {}, "application/octet-stream": {}},
        }
    },
)
async def parse_import(
    request: Request,
    mapping: MappingQuery,
    filename: str = Query(..., min_length=1, max_length=255),
    profile: ImportProfile = Query(ImportProfile.GENERIC, description="The format chosen"),
    account_id: int | None = Query(None, description="The account chosen for the file"),
    expense_category_id: int | None = Query(None, description="For the readiness only"),
    income_category_id: int | None = Query(None, description="For the readiness only"),
    new_file: bool = Query(True, description="The upload itself, not a re-parse"),
    session: AsyncSession = Depends(get_session),
) -> ImportParseResponse:
    raw = await _read_upload(request, filename)
    found = await ImportPipeline(session).inspect_upload(
        raw,
        UploadParse(
            filename=filename,
            profile=profile.value,
            account_id=account_id,
            expense_category_id=expense_category_id,
            income_category_id=income_category_id,
            mapping=_mapping(mapping),
            new_file=new_file,
        ),
    )
    return _parse_response(filename, found)


@router.get(
    "/runs",
    response_model=list[ImportRunResponse],
    summary="The latest imports",
    description="The import history, newest first.",
)
async def list_import_runs(
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
) -> list[ImportRunResponse]:
    runs = await ImportService(session).list_recent_runs(limit=limit)
    return [
        ImportRunResponse(
            id=run.id,
            created_at=run.created_at,
            filename=run.filename,
            profile=run.profile,
            account_id=run.account_id,
            account_name=run.account.name,
            imported_count=run.imported_count,
            skipped_count=run.skipped_count,
        )
        for run in runs
    ]


@router.get(
    "/profiles",
    response_model=ImportLimitsResponse,
    summary="Statement formats and upload limits",
    description=(
        "The formats the import reads, the file extensions it accepts, and the limits "
        "every upload is checked against on the server: bytes per file, rows per import, "
        "and files per queue of the import page (the queue is the browser's, so that one "
        "is the page's to keep)."
    ),
)
async def import_profiles(
    # Reads nothing: taken so the route sits behind the family's session like every other.
    _session: AsyncSession = Depends(get_session),
) -> ImportLimitsResponse:
    return ImportLimitsResponse(
        profiles=[
            ImportProfileResponse(
                key=ImportProfile(spec.key),
                label_key=spec.label_key,
                icon=spec.icon,
                enabled=spec.enabled,
                has_mapping_step=ImportService.has_mapping_step(spec.key),
                has_metadata=spec.key in METADATA_PROFILES,
            )
            for spec in BANK_PROFILES
        ],
        accepted_extensions=list(ACCEPTED_EXTENSIONS),
        max_upload_bytes=settings.max_upload_bytes,
        max_rows=settings.api_import_max_rows,
        max_files=MAX_QUEUE_FILES,
    )


@router.post(
    "/",
    response_model=ImportResponse | ImportDryRunResponse,
    status_code=201,
    summary="Import a bank statement",
    description=(
        "Imports one bank statement the way the import page does: the bank profile is "
        "detected (or `profile` is taken), the account is resolved (`account_id`, else a "
        "saved filename rule, else the mBank statement's account number), descriptions "
        "take the importer's format, own-account transfers are detected, duplicates are "
        "skipped and categorisation rules are applied. Everything is written in one "
        "transaction, with an import run that shows in *Account coverage and recent "
        "imports*.\n\n"
        "Send the file itself as the body (`Content-Type: text/csv` or "
        "`application/octet-stream`), not multipart. Bodies over `KALETA_MAX_UPLOAD_BYTES` "
        "and files with more rows than `KALETA_API_IMPORT_MAX_ROWS` get `413`; a name "
        "without an accepted extension gets `422`.\n\n"
        "- `dry_run=true` returns the rows as they would be stored and writes nothing (`200`).\n"
        "- An `Idempotency-Key` header makes a repeat return the first result (`200`, "
        "`replayed: true`) without importing again.\n"
        "- The same file again for the same account is refused with `409` naming the earlier "
        "import run, unless `allow_reimport=true`.\n"
        "- A generic CSV is read with the mapping in the query when it names a column, else "
        "with one saved for its filename, else by its headers; without any the `422` lists "
        "the headers found.\n"
        "- `remember=true` saves a filename rule for `filename_pattern` (or a suggested one) "
        "with the account and the mapping used, replacing a rule with the same pattern. The "
        "rule the name matches, or the one saved, is marked used. A failure there leaves "
        "the import standing and comes back as `rule_error`.\n"
        "- `pairing_days` widens the returned `transfer_window`.\n\n"
        "With encryption enabled, a bearer token imports only while its owner has an unlocked "
        "browser session; otherwise `423`."
    ),
    responses=_ERRORS,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"text/csv": {}, "application/octet-stream": {}},
        }
    },
)
async def create_import(
    request: Request,
    response: Response,
    mapping: MappingQuery,
    filename: str = Query(
        ..., min_length=1, max_length=255, description="Used for rules and the import run"
    ),
    account_id: int | None = Query(None, description="Target account; resolved when omitted"),
    default_expense_category_id: int = Query(...),
    default_income_category_id: int = Query(...),
    skip_duplicates: bool = Query(True),
    dry_run: bool = Query(False),
    allow_reimport: bool = Query(False, description="Import a file already imported here"),
    profile: ImportProfile = Query(ImportProfile.GENERIC, description="The format chosen"),
    pairing_days: int = Query(
        DEFAULT_TRANSFER_PAIRING_DAYS,
        ge=0,
        le=MAX_TRANSFER_PAIRING_DAYS,
        description="Days either side of the file's rows in `transfer_window`",
    ),
    remember: bool = Query(False, description="Save a filename rule for this file"),
    filename_pattern: str | None = Query(
        None, min_length=1, max_length=255, description="The rule's pattern for `remember`"
    ),
    idempotency_key: str | None = Header(
        None, alias="Idempotency-Key", min_length=1, max_length=200
    ),
    session: AsyncSession = Depends(get_session),
) -> ImportResponse | ImportDryRunResponse:
    raw = await _read_upload(request, filename)
    pipeline = ImportPipeline(session)
    await pipeline.require_account(account_id)
    options = ImportOptions(
        filename=filename,
        account_id=account_id,
        expense_category_id=default_expense_category_id,
        income_category_id=default_income_category_id,
        skip_duplicates=skip_duplicates,
        pairing_days=pairing_days,
    )
    column_mapping = _mapping(mapping)
    if dry_run:
        plan = await pipeline.preview_upload(
            raw, options, profile=profile.value, mapping=column_mapping
        )
        response.status_code = 200
        return ImportDryRunResponse(
            account_id=plan.account_id,
            profile=plan.profile,
            rows=[
                ImportRowPreview(
                    row_index=r.row_index,
                    date=r.date,
                    amount=r.amount,
                    type=r.type,
                    description=r.description,
                    category_id=r.category_id,
                    payee_name=r.payee_name,
                    duplicate=r.duplicate,
                )
                for r in await pipeline.preview_rows(plan)
            ],
            new_payee_names=plan.new_payee_names,
            transfer_window=_window(plan.transfer_window),
        )
    result = await pipeline.import_upload(
        raw,
        options,
        idempotency_key=idempotency_key,
        allow_reimport=allow_reimport,
        profile=profile.value,
        mapping=column_mapping,
        remember=(
            RememberRule(filename_pattern=filename_pattern, column_mapping=column_mapping)
            if remember
            else None
        ),
    )
    outcome = result.outcome
    if outcome.replayed:
        response.status_code = 200
    return ImportResponse(
        import_run_id=outcome.import_run_id,
        account_id=outcome.account_id,
        imported_count=outcome.imported_count,
        skipped_count=outcome.skipped_count,
        skipped=[
            ImportSkippedRow(
                row_index=s.row_index,
                reason=s.reason,
                date=s.create.date,
                amount=s.create.amount,
                type=s.create.type,
                description=s.create.description,
            )
            for s in outcome.skipped
        ],
        transfer_window=_window(outcome.transfer_window),
        replayed=outcome.replayed,
        saved_rule_id=result.saved_rule_id,
        saved_rule_pattern=result.saved_rule_pattern,
        rule_error=result.rule_error,
    )
