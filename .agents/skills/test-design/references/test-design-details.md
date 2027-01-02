# テスト設計の詳細指針・モック追随・AAA 例

## テスト設計とレビューで確認する詳細

1. **合意済み仕様との対応**: テスト名に振る舞いと結果を書く。正本と合意済み AC が食い違う場合は下位設計やテストに合わせて仕様を変えず、矛盾箇所を依頼者・精査担当へ返して保留する。同じ操作で選択値とフォーカスが維持される場合は一つのテストで確認してよい。
2. **実際の利用経路**: 利用者操作が必要な条件は公開 API や画面操作から結果（画面表示・返り値・保存状態・応答）まで通す。サービス直接呼び出しだけで公開経路まで合格にしない。UI は役割と名前で探し、CSS 計算値や位置が仕様なら実ブラウザで測る。
3. **AAA の書き方**:
   - **Arrange（準備）**: データ・モック・描画・操作対象を用意し、操作前の状態が再現条件なら確認する。
   - **Act（操作）**: 対象を呼び出すか、利用者と同じ操作を行う。
   - **Assert（検証）**: 期待結果を明示する。前提崩れはアサーションで失敗させ、実行時条件で検証を飛ばさない。
   - 短いテストは空行で区切る。長い Playwright テストは `test.step` で区切る。既存テストの書式だけをそろえる一括変更は避ける。

## 実装移動・削除・呼び出し経路切替時の既存モック・fixture・DI 確認

Red 分離や新規 Red 追加の有無によらず、責務・関数・モジュールの移動・削除や呼び出し経路切替を含む変更（公開契約不変の内部変更含む）では Green 前に必ず確認・追随する。

1. **照合と不足補完**: 事前調査パックと設計メモを確認し、不足・変更先確定・省略時は旧経路と文字列指定・属性指定 patch（`monkeypatch.setattr`、`unittest.mock.patch`、`patch.object`、`mocker.patch`、`vi.mock`、`vi.spyOn`、`jest.mock` 等）、fixture（`conftest` 上書き含む）、DI・通信差し替え（`dependency_overrides`・MSW 等）を `git grep` で照合する。
2. **要追随の特定と Green 前更新**: 対象テスト（`<path>:<line>`）・差し替え先・到達可否と影響理由を確認し、旧経路にしか効かない差し替えは期待値を緩和・削除せず Green 前に更新する。更新不能なら放置せず「未確認（理由）」として設計・上位へ返す。別用途で有効なテストは区別して残す。
3. **変更記録・停止条件**: 更新時は対象ファイル・テスト名・変更理由・根拠（変更前が通過中ならその旨、失敗確認済みなら [project-context.md の「Red の変更」](../../../project-context.md#red-の変更) に従う失敗証跡）を Issue に記録する。移動・削除・経路切替を伴わない変更は「該当なし」。Green 工程で見つかった漏れも Green 担当は直さず停止・上位へ返す。

## テストコード例（AAA）

```tsx
it("エラーを表示してもチェック状態とフォーカスを保つ", async () => {
  const user = userEvent.setup();
  const { rerender } = render(<Checkbox aria-label="行を選択" />);
  const checkbox = screen.getByRole("checkbox", { name: "行を選択" });
  await user.click(checkbox);
  expect(checkbox).toBeChecked();
  expect(checkbox).toHaveFocus();

  rerender(<Checkbox aria-label="行を選択" errorMessage="選択を確認してください。" />);

  const updatedCheckbox = screen.getByRole("checkbox", { name: "行を選択" });
  expect(updatedCheckbox).toBeChecked();
  expect(updatedCheckbox).toHaveFocus();
  expect(updatedCheckbox).toHaveAccessibleDescription("選択を確認してください。");
});
```
