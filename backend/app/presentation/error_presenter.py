"""プレゼンテーション層における5要素エラーレスポンス変換。"""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

from app.application.foundation.errors import (
    ApplicationAuthenticationError,
    ApplicationAuthorizationError,
    ApplicationBadRequestError,
    ApplicationConflictError,
    ApplicationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
    StateImpact,
)
from app.presentation.dto.error import (
    ErrorAction,
    ErrorDetailScalar,
    ErrorResponse,
    ValidationErrorDetail,
)

_DEFAULT_WAY_OUT = "問題が解決しない場合は、管理薬剤師またはサポート窓口へお問い合わせください。"
_SUPPORT_WAY_OUT = "問題が繰り返し発生する場合は、サポート窓口へお問い合わせください。"
_DEFAULT_MESSAGE = "処理を実行できませんでした。"

_ERROR_CODE_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")
_DETAIL_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")

_REASSURANCE_BY_STATE_IMPACT: dict[StateImpact, str] = {
    "unchanged": "既存のデータは変更されていません。",
    "draft_preserved": "入力中の下書きデータは保持されています。",
    "unknown": "処理結果が確定できていない可能性があります。最新の状態をご確認ください。",
}


@dataclass(frozen=True, slots=True)
class ErrorPresentationSpec:
    """エラーコード単位の5要素表示仕様。"""

    title: str
    how_to_fix: str
    way_out: str = _DEFAULT_WAY_OUT
    reassurance: str | None = None
    actions: tuple[ErrorAction, ...] | None = None


_INPUT_ACTIONS = (
    ErrorAction(label="入力を修正する", action_type="fix_input"),
    ErrorAction(label="キャンセル", action_type="cancel"),
)
_CONFLICT_ACTIONS = (
    ErrorAction(label="最新データを再読み込み", action_type="reload"),
    ErrorAction(label="キャンセル", action_type="cancel"),
)
_NOT_FOUND_ACTIONS = (
    ErrorAction(label="一覧へ戻る", action_type="go_back"),
    ErrorAction(label="サポートへ問い合わせ", action_type="contact_support"),
)
_FORBIDDEN_ACTIONS = (
    ErrorAction(label="前の画面へ戻る", action_type="go_back"),
    ErrorAction(label="サポートへ問い合わせ", action_type="contact_support"),
)
_SYSTEM_ACTIONS = (
    ErrorAction(label="再試行", action_type="retry"),
    ErrorAction(label="サポートへ問い合わせ", action_type="contact_support"),
)

_ERROR_SPECS: dict[str, ErrorPresentationSpec] = {
    "CORPORATION_NOT_FOUND": ErrorPresentationSpec(
        title="法人情報が見つかりませんでした",
        how_to_fix="対象が削除または変更されていないか一覧画面で確認のうえ、再度選択してください。",
        actions=_NOT_FOUND_ACTIONS,
    ),
    "DUPLICATE_CORPORATE_NUMBER": ErrorPresentationSpec(
        title="法人情報を登録・更新できませんでした",
        how_to_fix="法人番号に誤りがないか確認し、既存の法人情報と重複していないかご確認ください。",
        actions=_INPUT_ACTIONS,
    ),
    "EMPTY_UPDATE": ErrorPresentationSpec(
        title="法人情報を更新できませんでした",
        how_to_fix="変更したい項目を 1 つ以上入力または選択してから、再度保存してください。",
        actions=_INPUT_ACTIONS,
    ),
    "INVALID_UPDATE": ErrorPresentationSpec(
        title="法人情報を更新できませんでした",
        how_to_fix="更新対象と入力値、および法人の現在の存続状態をご確認のうえ再度お試しください。",
        actions=_INPUT_ACTIONS,
    ),
    "INVALID_CORPORATION_TRANSITION": ErrorPresentationSpec(
        title="法人の存続状態を変更できませんでした",
        how_to_fix="現在の存続状態から遷移可能な状態をご確認のうえ、再度選択してください。",
        actions=_CONFLICT_ACTIONS,
    ),
    "CORPORATION_CONFLICT": ErrorPresentationSpec(
        title="法人データの更新が競合しました",
        how_to_fix="他の操作と同時に更新された可能性があります。最新の状態を再読み込みしてから再度お試しください。",
        actions=_CONFLICT_ACTIONS,
    ),
    "INVALID_CREDENTIALS": ErrorPresentationSpec(
        title="ログインできませんでした",
        how_to_fix=(
            "入力した識別情報（メールアドレス、または法人ID・ユーザーID）と"
            "パスワードをご確認のうえ、もう一度お試しください。"
        ),
        actions=_INPUT_ACTIONS,
    ),
    "AUTH_TOKEN_EXPIRED": ErrorPresentationSpec(
        title="ログインの有効期限が切れました",
        how_to_fix="再度ログイン画面からログインしてください。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "AUTH_TOKEN_INVALID": ErrorPresentationSpec(
        title="認証情報を確認できませんでした",
        how_to_fix="再度ログイン画面からログインしてください。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "REFRESH_TOKEN_REVOKED": ErrorPresentationSpec(
        title="セッションが無効化されました",
        how_to_fix="セキュリティ保護のためセッションを終了しました。再度ログインしてください。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "DUPLICATE_VENDOR_EMAIL": ErrorPresentationSpec(
        title="ベンダーアカウントを発行できませんでした",
        how_to_fix="入力したメールアドレスは既に登録されています。別のメールアドレスを指定してください。",
        actions=_INPUT_ACTIONS,
    ),
    "DUPLICATE_USER_EMAIL": ErrorPresentationSpec(
        title="アカウントを発行できませんでした",
        how_to_fix="入力したメールアドレスは既に登録されています。別のメールアドレスを指定してください。",
        actions=_INPUT_ACTIONS,
    ),
    "DUPLICATE_USER_LOGIN_ID": ErrorPresentationSpec(
        title="アカウントを発行できませんでした",
        how_to_fix="入力したユーザーIDは既に登録されています。別のユーザーIDを指定してください。",
        actions=_INPUT_ACTIONS,
    ),
    "VENDOR_ADMIN_REQUIRED": ErrorPresentationSpec(
        title="管理者権限が必要です",
        how_to_fix="システムベンダー管理者アカウントでログインしているかご確認ください。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "INSUFFICIENT_ROLE": ErrorPresentationSpec(
        title="操作を実行する権限がありません",
        how_to_fix="必要なロールを持つアカウントでログインしているかご確認ください。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "INVALID_ROLE_SCOPE": ErrorPresentationSpec(
        title="スコープまたはロールの指定が不正です",
        how_to_fix="所属スコープと一致するロールを指定して再度お試しください。",
        actions=_INPUT_ACTIONS,
    ),
    "BOOTSTRAP_ADMIN_ALREADY_EXISTS": ErrorPresentationSpec(
        title="初期管理者は既に登録されています",
        how_to_fix=(
            "コンソールからの初期管理者発行は初回のみ実行できます。"
            "既存の管理者アカウントで Web からログインしてください。"
        ),
        actions=_FORBIDDEN_ACTIONS,
    ),
    "CSRF_VALIDATION_FAILED": ErrorPresentationSpec(
        title="リクエストの送信元を確認できませんでした",
        how_to_fix="ページを再読み込みしてから、もう一度操作をお試しください。",
        actions=_CONFLICT_ACTIONS,
    ),
    "DUPLICATE_JOB_TITLE_NAME": ErrorPresentationSpec(
        title="職種を登録・更新できませんでした",
        how_to_fix="同じ名前の職種が既に登録されています。別の職種名を指定してください。",
        actions=_INPUT_ACTIONS,
    ),
    "JOB_TITLE_NOT_FOUND": ErrorPresentationSpec(
        title="指定された職種が見つかりませんでした",
        how_to_fix="職種一覧を再読み込みして、存在する職種を選択してください。",
        actions=_NOT_FOUND_ACTIONS,
    ),
    "INSUFFICIENT_PERMISSION_SCOPE": ErrorPresentationSpec(
        title="この範囲の権限操作は許可されていません",
        how_to_fix="自法人または管理対象店舗の範囲と、ご自身の管理者権限をご確認ください。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "INVALID_PERMISSION_TARGET": ErrorPresentationSpec(
        title="権限の対象・条件指定を確認してください",
        how_to_fix="操作種別・対象範囲（店舗または本人）・対象店舗の指定を見直してください。",
        actions=_INPUT_ACTIONS,
    ),
    "STORE_ACCESS_DENIED": ErrorPresentationSpec(
        title="指定された店舗にアクセスできません",
        how_to_fix="店舗の営業状態・利用権限・閲覧オプションの契約状況をご確認ください。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "STORE_READ_ONLY": ErrorPresentationSpec(
        title="この店舗は閲覧専用のため変更できません",
        how_to_fix="閉店・休止店舗の閲覧オプションでは閲覧操作のみ許可されています。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "INVALID_STORE_OPTION": ErrorPresentationSpec(
        title="この店舗には閲覧オプションを設定できません",
        how_to_fix="店舗の営業状態をご確認のうえ、対象となる店舗を選択してください。",
        actions=_INPUT_ACTIONS,
    ),
    "LAST_CORPORATION_ADMIN_PROTECTED": ErrorPresentationSpec(
        title="最後の法人管理者は期限切れにできません",
        how_to_fix="別の有効な法人管理者を指定してから、このアカウントの利用終了日を設定してください。",
        actions=_CONFLICT_ACTIONS,
    ),
    "PASSWORD_CHANGE_REQUIRED": ErrorPresentationSpec(
        title="初回パスワードの変更が必要です",
        how_to_fix="新しいパスワードを設定してから、操作をやり直してください。",
        actions=_FORBIDDEN_ACTIONS,
    ),
    "INVALID_CURRENT_PASSWORD": ErrorPresentationSpec(
        title="現在のパスワードを確認できませんでした",
        how_to_fix="入力した現在のパスワードをご確認のうえ、もう一度お試しください。",
        actions=_INPUT_ACTIONS,
    ),
    "PASSWORD_REUSE_NOT_ALLOWED": ErrorPresentationSpec(
        title="新しいパスワードを変更してください",
        how_to_fix="現在のパスワードとは異なる新しいパスワードを入力してください。",
        actions=_INPUT_ACTIONS,
    ),
}

_HTTP_STATUS_TITLES: dict[int, str] = {
    400: "リクエストを処理できませんでした",
    401: "認証が必要です",
    403: "操作を実行する権限がありません",
    404: "対象のデータまたはページが見つかりませんでした",
    405: "許可されていない操作です",
    409: "データの競合が発生しました",
    422: "入力内容を確認してください",
    429: "リクエストが集中しています",
}


def _sanitize_code(code: str, fallback: str) -> str:
    if isinstance(code, str) and _ERROR_CODE_PATTERN.fullmatch(code):
        return code
    return fallback


def _sanitize_text(text: str, fallback: str = _DEFAULT_MESSAGE) -> str:
    if not isinstance(text, str):
        return fallback
    cleaned = _CONTROL_CHAR_PATTERN.sub("", text).strip()
    return cleaned if cleaned else fallback


def _sanitize_details(
    details: Mapping[str, ErrorDetailScalar],
) -> dict[str, ErrorDetailScalar] | None:
    if not details:
        return None
    normalized: dict[str, ErrorDetailScalar] = {}
    for key, value in details.items():
        if not isinstance(key, str) or not _DETAIL_KEY_PATTERN.fullmatch(key):
            continue
        if value is None or isinstance(value, bool | int):
            normalized[key] = value
        elif isinstance(value, float):
            if math.isfinite(value):
                normalized[key] = value
        elif isinstance(value, str):
            normalized[key] = _CONTROL_CHAR_PATTERN.sub("", value)
    return normalized or None


def _resolve_application_category_defaults(
    exc: ApplicationError,
) -> tuple[int, str, str, tuple[ErrorAction, ...]]:
    if isinstance(exc, ApplicationAuthenticationError):
        return (
            401,
            "認証が必要です",
            "ログイン状態をご確認のうえ、再度ログインしてください。",
            _FORBIDDEN_ACTIONS,
        )
    if isinstance(exc, ApplicationBadRequestError):
        return (
            400,
            "リクエストを処理できませんでした",
            "指定内容をご確認のうえ、もう一度お試しください。",
            _INPUT_ACTIONS,
        )
    if isinstance(exc, ApplicationAuthorizationError):
        return (
            403,
            "操作を実行する権限がありません",
            "必要な権限を持つアカウントでログインしているかご確認ください。",
            _FORBIDDEN_ACTIONS,
        )
    if isinstance(exc, ApplicationNotFoundError):
        return (
            404,
            "対象のデータが見つかりませんでした",
            "対象が削除または変更されていないかご確認のうえ、一覧から再度お選びください。",
            _NOT_FOUND_ACTIONS,
        )
    if isinstance(exc, ApplicationConflictError):
        return (
            409,
            "データの競合が発生しました",
            "最新の状態を再読み込みしてから、もう一度お試しください。",
            _CONFLICT_ACTIONS,
        )
    if isinstance(exc, ApplicationValidationError):
        if exc.code == "NSIPS_INVALID_FILENAME":
            return (
                400,
                "入力内容を確認してください",
                "ファイル名の形式をご確認のうえ、修正して再度お試しください。",
                _INPUT_ACTIONS,
            )
        return (
            422,
            "入力内容を確認してください",
            "入力項目の形式や必須項目をご確認のうえ、修正して再度お試しください。",
            _INPUT_ACTIONS,
        )
    return (
        400,
        "処理を完了できませんでした",
        "入力内容や操作手順をご確認のうえ、もう一度お試しください。",
        _INPUT_ACTIONS,
    )


def present_application_error(exc: ApplicationError) -> tuple[int, ErrorResponse]:
    """ApplicationError を HTTP ステータスと 5要素 ErrorResponse へ変換する。"""
    if isinstance(exc, ApplicationAuthorizationError) and exc.conceal_as_not_found:
        reason = "指定されたリソースが見つかりません。"
        return (
            404,
            ErrorResponse(
                code="NOT_FOUND",
                detail=reason,
                title="対象のデータが見つかりませんでした",
                reassurance=_REASSURANCE_BY_STATE_IMPACT["unchanged"],
                reason=reason,
                how_to_fix="URL や対象が正しいかご確認のうえ、一覧から再度お選びください。",
                way_out=_DEFAULT_WAY_OUT,
                actions=list(_NOT_FOUND_ACTIONS),
                details=None,
            ),
        )

    status_code, default_title, default_fix, default_actions = (
        _resolve_application_category_defaults(exc)
    )
    row_errors: list[ValidationErrorDetail] | None = None
    candidates = getattr(exc, "row_errors", ())
    if isinstance(candidates, tuple) and candidates:
        mapped: list[ValidationErrorDetail] = []
        for item in candidates:
            row_no = getattr(item, "row", None)
            column_name = getattr(item, "column", None)
            reason_text = getattr(item, "reason", None)
            if (
                isinstance(row_no, int)
                and isinstance(column_name, str)
                and isinstance(reason_text, str)
            ):
                mapped.append(
                    ValidationErrorDetail(loc=[row_no, column_name], msg=reason_text, type=exc.code)
                )
        if mapped:
            row_errors = mapped
    safe_code = _sanitize_code(exc.code, exc.default_code)
    safe_message = _sanitize_text(exc.message)
    spec = _ERROR_SPECS.get(safe_code)
    reassurance = (
        spec.reassurance
        if spec is not None and spec.reassurance is not None
        else _REASSURANCE_BY_STATE_IMPACT.get(
            exc.state_impact, _REASSURANCE_BY_STATE_IMPACT["unchanged"]
        )
    )
    how_to_fix = spec.how_to_fix if spec is not None else default_fix
    actions = spec.actions if spec is not None and spec.actions is not None else default_actions

    return (
        status_code,
        ErrorResponse(
            code=safe_code,
            detail=safe_message,
            title=spec.title if spec is not None else default_title,
            reassurance=reassurance,
            reason=safe_message,
            how_to_fix=how_to_fix,
            way_out=spec.way_out if spec is not None else _DEFAULT_WAY_OUT,
            actions=list(actions),
            details=_sanitize_details(exc.details),
            errors=row_errors,
        ),
    )


def present_request_validation_error(errors: list[ValidationErrorDetail]) -> ErrorResponse:
    """リクエスト検証エラー（422）を安全な 5要素 ErrorResponse へ変換する。"""
    reason = "入力内容に誤りがあります。"
    return ErrorResponse(
        code="VALIDATION_ERROR",
        detail=reason,
        title="入力内容を確認してください",
        reassurance=_REASSURANCE_BY_STATE_IMPACT["unchanged"],
        reason=reason,
        how_to_fix="エラーが指摘された項目の入力形式や必須項目をご確認のうえ、修正して再度お試しください。",
        way_out=_DEFAULT_WAY_OUT,
        actions=list(_INPUT_ACTIONS),
        errors=errors,
    )


def present_http_error(
    status_code: int,
    *,
    code: str,
    detail: str | None = None,
) -> ErrorResponse:
    """HTTP 例外を 5要素 ErrorResponse へ変換する（5xx は内部詳細をサニタイズする）。"""
    safe_code = _sanitize_code(code, f"HTTP_{status_code}")
    if status_code >= 500:
        reason = "サーバー側の一時的な問題により処理を完了できませんでした。"
        return ErrorResponse(
            code=safe_code,
            detail=reason,
            title="処理を完了できませんでした",
            reassurance=_REASSURANCE_BY_STATE_IMPACT["unknown"],
            reason=reason,
            how_to_fix="しばらく時間をおいてから、最新の状態を確認のうえ再度お試しください。",
            way_out=_SUPPORT_WAY_OUT,
            actions=list(_SYSTEM_ACTIONS),
        )

    safe_reason = _sanitize_text(detail or "", "リクエストを処理できませんでした。")
    title = _HTTP_STATUS_TITLES.get(status_code, "リクエストを処理できませんでした")
    if status_code == 404:
        how_to_fix = "URL や指定した対象が正しいかご確認のうえ、前の画面へお戻りください。"
        actions = _NOT_FOUND_ACTIONS
    elif status_code in (401, 403):
        how_to_fix = (
            "ログイン状態やアクセス権限をご確認のうえ、必要に応じて再ログインしてください。"
        )
        actions = _FORBIDDEN_ACTIONS
    elif status_code == 409:
        how_to_fix = "最新の状態を再読み込みしてから、もう一度お試しください。"
        actions = _CONFLICT_ACTIONS
    elif status_code == 429:
        how_to_fix = "しばらく時間をおいてから、もう一度お試しください。"
        actions = _SYSTEM_ACTIONS
    else:
        how_to_fix = "入力内容や操作手順をご確認のうえ、もう一度お試しください。"
        actions = _INPUT_ACTIONS

    return ErrorResponse(
        code=safe_code,
        detail=safe_reason,
        title=title,
        reassurance=_REASSURANCE_BY_STATE_IMPACT["unchanged"],
        reason=safe_reason,
        how_to_fix=how_to_fix,
        way_out=_DEFAULT_WAY_OUT,
        actions=list(actions),
    )


def present_unexpected_error() -> ErrorResponse:
    """予期しないシステム例外（500）を安全な 5要素 ErrorResponse へ変換する。"""
    reason = "サーバー内部の一時的な問題により処理を完了できませんでした。"
    return ErrorResponse(
        code="INTERNAL_SERVER_ERROR",
        detail=reason,
        title="処理を完了できませんでした",
        reassurance=_REASSURANCE_BY_STATE_IMPACT["unknown"],
        reason=reason,
        how_to_fix="しばらく時間をおいてから、最新の状態を確認のうえ再度お試しください。",
        way_out=_SUPPORT_WAY_OUT,
        actions=list(_SYSTEM_ACTIONS),
    )
