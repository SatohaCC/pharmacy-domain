---
name: deploy-to-vercel
description: Vercel へのデプロイを依頼されたときに使う。対話認証と CI トークン認証を扱い、対象プロジェクト・環境を確認してデプロイ結果を検証する。ローカル開発サーバー起動や通常コード変更には使わない。
---

# Vercel にデプロイする

## 1. 対象と認証を確認する

- デプロイするディレクトリ、チーム、Vercel プロジェクト、環境を特定する。環境の既定は Preview とし、Production は明示された場合に選ぶ。アップロード対象に機密ファイルが含まれないことと、デプロイ先の公開範囲を確認する。
- 対話認証では `vercel whoami` で現在の主体を確認し、必要なら `vercel login` で認証する。トークン認証では `VERCEL_TOKEN` をサポートする CLI を使い、認可された秘密管理元からデプロイ用プロセスの環境に注入する。同じ環境で `vercel whoami` を実行して意図した主体か確認する。[CLI の認証実装](https://github.com/vercel/vercel/blob/main/packages/cli/src/index.ts)
- トークンの確認は設定の有無にとどめる。値をチャット、コマンド引数、トレース、ログ、リポジトリに出力しない。認証に失敗したら、トークンの有効性と対象チームへの権限を確認する。
- `.vercel/project.json` または `.vercel/repo.json` があれば、対象ディレクトリが結び付くプロジェクトと組織を確認する。CI では `VERCEL_ORG_ID` と `VERCEL_PROJECT_ID` を揃えるとリンク操作を省ける。複数の指定方法を併用する場合は優先順位を確認し、意図するプロジェクトに揃える。未リンクで既存プロジェクトに結び付ける必要があれば、確定済みのプロジェクトとチームを指定して `vercel link` を使う。[プロジェクトの指定方法](https://vercel.com/docs/cli/global-options#project) · [vercel link](https://vercel.com/docs/cli/link)

## 2. 確認した環境へデプロイする

- 本リポジトリはルートの `vercel.json` で Vercel Services 構成（`frontend`＝Next.js、`backend`＝FastAPI）を使い、`/api/*` を backend へ、それ以外を frontend へ rewrite する。Root Directory はリポジトリルートとし、個別ディレクトリからデプロイしない。

対象が Git 連携済みで、対象コミットの push が承認され、ブランチと環境の対応を確認できている場合はリポジトリの Git 手順で対象ブランチを push する。対象コミットの GitHub チェックまたは Vercel ダッシュボードでデプロイ ID または URL を特定する。

CLI を使う場合は、リンク済みディレクトリまたは環境変数で対象を指定したディレクトリから、該当するコマンドを実行する。チームのプロジェクトには `--scope <team-slug>` を付ける。

| 確認した環境 | コマンド |
| --- | --- |
| Preview | `vercel deploy --no-wait` |
| 指定されたカスタム環境 | `vercel deploy --target=<environment-name> --no-wait` |
| 明示された Production | `vercel deploy --prod --no-wait` |

認証なしの一時デプロイは、公開可能と確認したサンプルを一時公開する依頼に限って選ぶ。認証エラーの復旧には対象プロジェクトで使える認証を確立する。[vercel deploy](https://vercel.com/docs/cli/deploy) · [認証なしの一時デプロイ](https://vercel.com/docs/deployments/deploy-without-logging-in)

## 3. 結果を確認する

- 今回返った ID または URL で `vercel inspect <deployment-id-or-url> --wait` を実行する。対象のプロジェクト、環境、ビルド結果を照合する。処理中なら同じ ID で確認を続け、失敗時は同じデプロイのビルドログを調べる。[vercel inspect](https://vercel.com/docs/cli/inspect)
- 報告には確認した環境、結果、共有が許されたデプロイ URL を記す。一時デプロイでは有効期限も記す。所有権取得用リンクやアクセス用の秘密は公開する報告に含めない。
- 環境変数やドメインの作業も依頼された場合は、対象環境・プロジェクトを確認して個別の CLI リファレンスを使う。[環境変数](https://vercel.com/docs/cli/env) · [ドメイン](https://vercel.com/docs/cli/domains)

## 4. 可観測性・段階リリース・ロールバック確認

- **フィーチャーフラグの原則**: 段階公開したい機能は環境変数／設定フラグで制御し、初期値・未設定時の既定値は安全側（無効・既存動作維持）にする。
- **段階リリース手順**:
  1. Preview デプロイで基本導線・`/api/health`・エラー時の JSON 構造化応答を確認する。
  2. Production へ反映後、ログの `request_id` 相関・5xx エラー率・起動時の DB リビジョン整合を確認する。
- **本番ログの衛生規約**: 構造化 JSON ログは `timestamp`（UTC）・`level`・`logger`・`request_id`・`message` を必須とし、`Authorization` トークン・パスワード・DB ドライバー例外の列値は出力しない（導入済みの OpenTelemetry でも `request_id` とトレース ID を相関させる）。
- **ロールバック基準**: Production 反映後に 5xx 増加・ヘルスチェック失敗・データ不整合を確認した場合は、原因修正を待たず直前の正常デプロイへ即時ロールバック（`vercel rollback` 等）し、フィーチャーフラグを無効化する。

