"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useId } from "react";
import { vendorConsoleLayoutStyles as layout } from "@/features/auth/VendorConsoleLayout.styles";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { storesStyles as s } from "./Stores.styles";
import { businessStatusLabels, type Store } from "./store-model";

interface StoreListProps {
  embedded?: boolean;
  stores: readonly Store[];
  total: number;
  loading: boolean;
  error: string | null;
  onSearch: (q: string) => void;
  onRetry: () => void;
}

export function StoreList({
  embedded = false,
  stores,
  total,
  loading,
  error,
  onSearch,
  onRetry,
}: StoreListProps) {
  const headingId = useId();
  const Heading = embedded ? "h3" : "h2";
  return (
    <section aria-labelledby={headingId} {...stylex.props(embedded ? s.form : layout.panel)}>
      <Heading id={headingId} {...stylex.props(embedded ? s.heading : layout.panelHeading)}>
        店舗一覧
      </Heading>
      <form
        {...stylex.props(s.row)}
        onSubmit={(event) => {
          event.preventDefault();
          onSearch(String(new FormData(event.currentTarget).get("q") ?? "").trim());
        }}
      >
        <TextField name="q" label="店舗名で検索" type="search" style={formFieldWidths.name} />
        <Button type="submit" variant="outlined">
          検索
        </Button>
      </form>
      <div aria-busy={loading} {...stylex.props(s.form)}>
        {loading && <Spinner label="店舗一覧を読み込み中…" showLabel />}
        {error && (
          <Alert tone="error" action={<Button onClick={onRetry}>再試行</Button>}>
            {error}
          </Alert>
        )}
        {!error && !loading && (
          <p role="status" {...stylex.props(s.summary)}>
            {total}件
          </p>
        )}
        {!error && !loading && stores.length === 0 && <p>条件に一致する店舗がありません。</p>}
        {!error && stores.length > 0 && (
          <div {...stylex.props(s.tableRegion)}>
            <table aria-label="店舗一覧" {...stylex.props(s.table)}>
              <thead>
                <tr>
                  {["店舗名", "営業状態", "システム入力状態", "操作"].map((title) => (
                    <th key={title} scope="col" {...stylex.props(s.cell)}>
                      {title}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {stores.map((store) => (
                  <tr key={store.id}>
                    <th scope="row" {...stylex.props(s.cell)}>
                      {store.pharmacy_name ?? store.name}
                    </th>
                    <td {...stylex.props(s.cell)}>{businessStatusLabels[store.business_status]}</td>
                    <td {...stylex.props(s.cell)}>
                      {store.system_input_status === "enabled" ? "入力可" : "参照のみ"}
                    </td>
                    <td {...stylex.props(s.cell)}>
                      <Link
                        href={`/vendor/stores/${encodeURIComponent(store.id)}/edit`}
                        aria-label={`${store.name}を編集`}
                        {...stylex.props(s.link)}
                      >
                        編集
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
