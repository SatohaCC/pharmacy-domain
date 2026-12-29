# Backend 設計ルール

`backend/app/` は DDD・オニオンアーキテクチャ構成（`domain` / `application` / `infrastructure` / `presentation` + Composition Root `main.py`）を採用し、業務ルールと整合性境界を内層に閉じ込める。

## 1. ディレクトリと責務

- `app/main.py`: Composition Root。FastAPI アプリの生成・ミドルウェア・`lifespan`（共有資源の登録・解放とユースケース配線）・ルーター登録のみを行う。
- `app/domain/`: Domain Primitive・Value Object・Entity / Aggregate Root・Domain 例外・Repository 抽象（Protocol）。標準ライブラリと `app.domain` 内の許可されたモジュールのみに依存する。
- `app/application/`: 共通基盤（`foundation/errors.py`・`foundation/error_mappers.py`・`foundation/ports.py`・`foundation/audit.py`）とコンテキスト別のユースケース（`commands.py` / `queries.py`）・公開入出力契約および Inbound Port（`contracts.py`）・Outbound Port（`ports.py`）・内部変換（`mappers.py`）。`app.domain` と標準ライブラリのみに依存し、Pydantic・FastAPI・SQLAlchemy に依存しない。
- `app/infrastructure/`: Repository / QueryPort / UnitOfWork の具体実装、設定（`config.py`）、構造化ログ（`logging.py`）、共有資源管理（`resources.py`）、DB 接続と Alembic 用メタデータ。
- `app/presentation/`: HTTP / WebSocket ルーター（`routes/`）、Pydantic DTO（`dto/`）、明示的変換（`mappers/`）、DI プロバイダー（`dependencies.py`）、例外変換（`error_handlers.py` / `error_presenter.py`）、ミドルウェア（`middleware.py`）。`app.domain` と `app.infrastructure` を直接 import せず、`app.application` からは公開契約（`app.application.foundation.errors` と `app.application.*.contracts`）のみを import する。

## 2. 依存方向と資源寿命

- 層間依存方向と禁止 API（`datetime.now` / `date.today` / `uuid.uuid4` 等）は `backend/pyproject.toml` の `import-linter` 契約群（基盤契約、Domain・Application のコンテキスト間契約を含む）・Ruff `TID251`（`pnpm check`）で強制する。コンテキスト間参照の詳細は §3 を参照する。
- Engine 等の共有資源は起動時に `app.state.resources`（`ResourceRegistry`）へ登録し、終了時の `lifespan` で `aclose_all()` により逆順で解放する。
- DB 接続・トランザクション（`UnitOfWork`）は操作単位で生成し、並行操作間で共有しない。

## 3. 集約・履歴・コンテキスト境界の規約

- **履歴を持つ集約**: 集約は変更の可否と状態遷移を所有する。履歴を正本とし、集約が履歴列を持つ方式と、必要な時点の状態や直近の変更日を取得して判断する方式を選べる。後者では通常取得に現在投影を使う。バイテンポラル管理では効力日と記録日時を指定して時点照会できるようにする。
- **追記専用（append-only）の業務モデリング**: SQL レベルの更新・削除禁止はランタイムガードで機械強制する。設計・レビューでは期間終了や訂正を過去行の上書きではなく新規行の追記で表現するモデリングに集中する。
- **有効期間と基準日（`as_of`）の評価一貫性**: 有効期間（`valid_from` / `valid_to`）を持つレコードの有効判定・所属フィルタ・要件チェックは、`ended_at is None` や最新改訂のキー存在だけで判定せず、リクエストの基準日 `as_of` に対して `period.contains(as_of)` で評価する。未来日開始の予約交代を扱わない操作では未来日指定を明示的に拒否する。
- **集約単位の永続化**: Repository は集約単位で操作し、現在投影の更新と未保存履歴の追記を同じ UnitOfWork トランザクションで行う。競合時にはロックまたは更新前の版の照合により、変更判断と保存を通じて整合性を守る。
- **コンテキスト間参照**: 他コンテキストの `domain` からは所有元の公開 ID（`identifiers.py`、例: `store` → `app.domain.corporate.identifiers.CorporationId`）のみ直接参照可とし、エンティティ・リポジトリ・VO 等への直接依存は禁止する。別概念として切り離す場合（例: `auth` の `TenantId`）のみ自コンテキスト固有の ID 型を定義し、データ照会・連携は Application 層 Port を介して行う。Application 層のコンテキスト間参照は次のとおりとし、本節を正本とする（#851 決定事項 1〜7。Skill 側は本節を参照のみとし、二重定義しない）。
  - 許可する直接 import: 自コンテキスト内の全モジュール、他コンテキストの `domain/<ctx>/identifiers.py`（公開 ID）、他コンテキストの `application/<ctx>/contracts.py`（公開契約。将来パッケージ化した場合はその配下のモジュールに限る）のみ。
  - 禁止する直接 import: 他コンテキスト Domain の `identifiers.py` 以外（`entities` / `value_objects` / `primitives` / `repositories` / `services` / `exceptions` 等）および他コンテキスト Application の内部モジュール（`ports` / `service` / `mappers` 等）。必要なデータ照会・連携は自コンテキストの Port を定義し、Infrastructure 側で実装・接続する。
  - 他コンテキスト Application の内部モジュールからの私的関数（`_` 始まり）の直接 import を含め禁止し、公開契約（`contracts.py`）から私的名を import することも禁止する。モジュール粒度の検出は `import-linter` が担い、私的名の禁止は独立レビューで確認する。
  - 共有基底: `domain/foundation` 全体と `application/foundation` 全体は共有語彙・共有基盤として全コンテキストから import 可とする。逆に `domain/foundation` および `application/foundation` から他コンテキストを import することは禁止する。
  - 機械強制: `backend/pyproject.toml` のコンテキスト別 `import-linter` 契約で禁止を表現し、`pnpm check` 経由で落とす。既存の基盤契約・Domain 契約の意味は弱めない。契約が全コンテキストを網羅していることは契約網羅検査で突合し、使われなくなった免除（stale exemption）は `unmatched_ignore_imports_alerting` 等による検査失敗で検出する。
  - 既存違反の一時免除: 既存の違反経路のみを `ignore_imports` に正確なモジュール対（import 元 → import 先）で列挙し、グループごとに追跡 Issue 番号付きコメントを必須とする。ワイルドカードによる免除で将来の経路まで通すことは禁止し、是正した場合は対応する免除を同じ変更で必ず削除する。
- **監査メタデータの分離**: 根拠メモ（`evidence`）や記録者（`recorded_by`）などの横断的な監査メタデータは、ドメイン不変条件が直接依存しない限り `app/domain/`（Entity・イベント・改訂・スナップショット・`*Evidence` Primitive）に持たせない。書き込み時は Application の `AuditMetadata` を `UnitOfWork.set_audit(...)` 経由で Infrastructure の `AuditContext` へ渡して履歴テーブルへ透過的に記録し、読み取り時は `AuditedAggregate`（UTC 正規化した `recorded_at` で照合）経由で復元する。
- **Alembic マイグレーション（SQLite `batch_alter_table` と往復検証）**: SQLite で `recreate="always"` と `table_args` により `CheckConstraint` を再付与・復元する `downgrade()` では、ブロック終了時（`__exit__`）に新制約で全行コピーが走るため、カラム追加と既存行のバックフィル `UPDATE` を `batch_alter_table` の**前**に実行する。スキーマ・制約変更を含むマイグレーションは `test_auth_migration.py` で制約対象データ入りの往復（`upgrade` → `downgrade` → `head`）を検証する。PostgreSQL 分岐の `downgrade()` で後続リビジョンにより置換・削除され得る CHECK 制約を外す場合は、`DROP CONSTRAINT IF EXISTS` で冪等化する。
- **初期マスタデータの冪等シード**: 初期状態で存在すべき標準マスタデータ（例: ベンダーデフォルト職種など）は、Alembic マイグレーションの `bulk_insert` のみに依存すると既存 DB・別 DB・`create_all` 環境で空のままになることがある。Application 層の初回取得時にも 0 件であれば冪等に標準テンプレートを投入する。

## 4. テスト配置

`backend/tests/` 配下は `backend/app/` の層・コンテキスト構造をミラーし、層をまたぐ結合検証用に `integration/` を設ける。

- `tests/domain/<context>/`: `app/domain/<context>/` の単体テスト（DB・フレームワーク非依存）
- `tests/application/<context>/`: `app/application/<context>/` のユースケース単体テスト（Fake ポート等で検証）
- `tests/infrastructure/`: `app/infrastructure/` の単体・永続化テスト（設定・ログ・資源管理・`persistence/` の DB / Repository / QueryPort）
- `tests/presentation/`: `app/presentation/` の単体・ハンドラテスト（プレゼンター・例外ハンドラ・マッパー等）
- `tests/integration/`: Composition Root（`create_app()`）経由の HTTP API フロー、並行制御、lifespan / DI、可観測性、層境界チェックなど複数層をまたぐ統合テスト

`tests/` 配下の各サブディレクトリには `__init__.py` を配置し、`pytest` / `mypy` のモジュール名衝突を防ぐ。

## 5. ドメイン層の標準ファイル構成（正本）

`backend/app/domain/<context>/` 配下のファイル構成は、**本節を唯一の正本**とし、各 Skill は本節を参照する。

### 標準 8 ファイル（＋ `__init__.py`）

コンテキストに必要な役割のファイルのみを配置する（標準名を揃えるためだけの空ファイルは作成しない）。

1. `identifiers.py` — 公開 ID（`Identifier`）。**他コンテキストから参照可能な公開 ID は必ずここに配置する。**
2. `exceptions.py` — ドメイン例外。
3. `primitives.py` — 単一値に制約を持つ Domain Primitive。
4. `value_objects.py` — 複数の値・期間・列挙を束ねた不変 Value Object。
5. `entities.py` — ID で識別され状態遷移する Entity / Aggregate Root。
6. `history.py` — 履歴・改訂・スナップショットなど追記専用の履歴モデル。
7. `repositories.py` — Repository 抽象（`Protocol`）。
8. `services.py` — 単一集約に属さないドメインサービス。

### 内部依存順

`identifiers` / `exceptions` → `primitives` → `value_objects` → `entities` → `history` → `repositories` / `services`

### 例外不許可ルール（2026-12-29 決定・#833）

- **標準構成以外のファイルは認めない。** 話題名ファイルおよび集約単位サブパッケージの新規追加は認めない。
- 機械強制は子②（#834）で全コンテキストへ拡大し、下記 19 件は**一時免除**として段階的是正でゼロにする（新規追加は即ブロックし、移設完了ごとに免除リストから外す）。

### 既存標準外 19 件の扱い（一時免除・段階的是正対象）

| コンテキスト | ファイル（`backend/app/domain/` 相対） | 扱い | 備考 |
| --- | --- | --- | --- |
| `corporate` | `corporate/reimbursement_master.py` | 一時免除（子 Issue 送り） | #844 で標準 8 ファイルへ移設（#834 一時免除） |
| `corporate` | `corporate/retention_export.py` | 一時免除（子 Issue 送り） | #844 で標準 8 ファイルへ移設（#834 一時免除） |
| `corporate` | `corporate/succession.py` | 一時免除（子 Issue 送り） | #844 で標準 8 ファイルへ移設（#834 一時免除） |
| `facility_compliance` | `facility_compliance/periodic.py` | 一時免除（子 Issue 送り） | #843 で標準 8 ファイルへ移設（#834 一時免除） |
| `facility_compliance` | `facility_compliance/standards.py` | 一時免除（子 Issue 送り） | #843 で標準 8 ファイルへ移設（#834 一時免除） |
| `medication_history` | `medication_history/model.py` | 一時免除（子 Issue 送り） | 公開 ID は `identifiers.py` へ移設済み（#836）、再配置方針は #837 |
| `medication_history` | `medication_history/revisions.py` | 一時免除（子 Issue 送り） | #837 の方針決定後に再配置判断 |
| `medication_history` | `medication_history/text_search.py` | 一時免除（子 Issue 送り） | #837 の方針決定後に再配置判断 |
| `staff` | `staff/appointment_assessment.py` | 一時免除（子 Issue 送り） | #845 で責務仕分け後に段階移設（#834 一時免除） |
| `staff` | `staff/appointments.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/attendance.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/family_pharmacist_assessment.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/leave.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/professional_development.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/qualifications.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/regulatory_notices.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/relations.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/statutory_posts.py` | 一時免除（子 Issue 送り） | 同上 |
| `staff` | `staff/work_fte.py` | 一時免除（子 Issue 送り） | 同上 |

- 薬歴コンテキスト（`medication_history`）の患者集約・Primitive 導入・Service 分割・標準 8 ファイル再配置方針は [薬歴コンテキスト DDD 是正方針（#837）](../../../references/medication-history-ddd-plan.md) を参照。
