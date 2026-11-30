# Backend 設計ルール

`backend/app/` は DDD・オニオンアーキテクチャ構成（`domain` / `application` / `infrastructure` / `presentation` + Composition Root `main.py`）を採用し、業務ルールと整合性境界を内層に閉じ込める。

## 1. ディレクトリと責務

- `app/main.py`: Composition Root。FastAPI アプリの生成・ミドルウェア・`lifespan`（共有資源の登録・解放とユースケース配線）・ルーター登録のみを行う。
- `app/domain/`: Domain Primitive・Value Object・Entity / Aggregate Root・Domain 例外・Repository 抽象（Protocol）。標準ライブラリと `app.domain` 内の許可されたモジュールのみに依存する。
- `app/application/`: 共通基盤（`foundation/errors.py`・`foundation/error_mappers.py`・`foundation/ports.py`・`foundation/audit.py`）とコンテキスト別のユースケース（`commands.py` / `queries.py`）・公開入出力契約および Inbound Port（`contracts.py`）・Outbound Port（`ports.py`）・内部変換（`mappers.py`）。`app.domain` と標準ライブラリのみに依存し、Pydantic・FastAPI・SQLAlchemy に依存しない。
- `app/infrastructure/`: Repository / QueryPort / UnitOfWork の具体実装、設定（`config.py`）、構造化ログ（`logging.py`）、共有資源管理（`resources.py`）、DB 接続と Alembic 用メタデータ。
- `app/presentation/`: HTTP / WebSocket ルーター（`routes/`）、Pydantic DTO（`dto/`）、明示的変換（`mappers/`）、DI プロバイダー（`dependencies.py`）、例外変換（`error_handlers.py` / `error_presenter.py`）、ミドルウェア（`middleware.py`）。`app.domain` と `app.infrastructure` を直接 import せず、`app.application` からは公開契約（`app.application.foundation.errors` と `app.application.*.contracts`）のみを import する。

## 2. 依存方向と資源寿命

- `presentation` → `application` の公開契約（`foundation.errors` / `*.contracts`）のみ（`domain` / `infrastructure` / `main` / `application` 内部実装は禁止）
- `application` → `domain`（`infrastructure` / `presentation` / `main` / Web・DB フレームワークは禁止）
- `domain` → `domain` 内のみ（外層・フレームワークは禁止）
- `infrastructure` → `application` / `domain`（`presentation` / `main` / `fastapi` は禁止）
- Engine 等の共有資源は起動時に `app.state.resources`（`ResourceRegistry`）へ登録し、終了時の `lifespan` で `aclose_all()` により逆順で解放する。
- DB 接続・トランザクション（`UnitOfWork`）は操作単位で生成し、並行操作間で共有しない。

## 3. 集約・履歴・コンテキスト境界の規約

- **履歴を持つ集約**: 集約は変更の可否と状態遷移を所有する。履歴を正本とし、集約が履歴列を持つ方式と、必要な時点の状態や直近の変更日を取得して判断する方式を選べる。後者では通常取得に現在投影を使う。バイテンポラル管理では効力日と記録日時を指定して時点照会できるようにする。
- **追記専用（append-only）の徹底**: 履歴・改訂テーブルの過去行（`valid_to`・`recorded_at` 等）を上書き更新しない。期間終了や訂正も新規行の追記で表現する。
- **集約単位の永続化**: Repository は集約単位で操作し、現在投影の更新と未保存履歴の追記を同じ UnitOfWork トランザクションで行う。競合時にはロックまたは更新前の版の照合により、変更判断と保存を通じて整合性を守る。
- **コンテキスト間参照**: 他コンテキストの `domain` からは所有元の公開 ID（`identifiers.py`、例: `store` → `app.domain.corporate.identifiers.CorporationId`）のみ直接参照可とし、エンティティ・リポジトリ・VO 等への直接依存は禁止する。別概念として切り離す場合（例: `auth` の `TenantId`）のみ自コンテキスト固有の ID 型を定義し、データ照会・連携は Application 層 Port を介して行う。
- **時刻・ID 生成**: `app/domain/**`・`app/application/**` では `datetime.now` / `date.today` / `uuid.uuid4` を直接呼ばず、`Clock` / `IdGenerator` Port または明示引数を使う（Ruff `TID251` 準拠）。
- **監査メタデータの分離**: 根拠メモ（`evidence`）や記録者（`recorded_by`）などの横断的な監査メタデータは、ドメイン不変条件が直接依存しない限り `app/domain/`（Entity・イベント・改訂・スナップショット・`*Evidence` Primitive）に持たせない。書き込み時は Application の `AuditMetadata` を `UnitOfWork.set_audit(...)` 経由で Infrastructure の `AuditContext` へ渡して履歴テーブルへ透過的に記録し、読み取り時は `AuditedAggregate`（UTC 正規化した `recorded_at` で照合）経由で復元する。

## 4. テスト配置

`backend/tests/` 配下は `backend/app/` の層・コンテキスト構造をミラーし、層をまたぐ結合検証用に `integration/` を設ける。

- `tests/domain/<context>/`: `app/domain/<context>/` の単体テスト（DB・フレームワーク非依存）
- `tests/application/<context>/`: `app/application/<context>/` のユースケース単体テスト（Fake ポート等で検証）
- `tests/infrastructure/`: `app/infrastructure/` の単体・永続化テスト（設定・ログ・資源管理・`persistence/` の DB / Repository / QueryPort）
- `tests/presentation/`: `app/presentation/` の単体・ハンドラテスト（プレゼンター・例外ハンドラ・マッパー等）
- `tests/integration/`: Composition Root（`create_app()`）経由の HTTP API フロー、並行制御、lifespan / DI、可観測性、層境界チェックなど複数層をまたぐ統合テスト

`tests/` 配下の各サブディレクトリには `__init__.py` を配置し、`pytest` / `mypy` のモジュール名衝突を防ぐ。

## 5. 検証

変更後は以下を実行して通過を確認する。

- `pnpm check`（Ruff lint / format check + import-linter + mypy + OpenAPI 型整合）
- `pnpm test`（pytest）
