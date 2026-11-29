"use client";

import * as stylex from "@stylexjs/stylex";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { corporationsWorkspaceStyles as s } from "./CorporationsWorkspace.styles";
import {
  useCorporationStoreBrands,
  useRegisterCorporationStoreBrand,
} from "./useCorporationStoreBrands";

export function CorporationStoreBrands({
  corporationId,
  userId,
}: {
  corporationId: string;
  userId: string;
}) {
  const list = useCorporationStoreBrands(userId, corporationId);
  const register = useRegisterCorporationStoreBrand(userId, corporationId);
  return (
    <div {...stylex.props(s.formStack)}>
      {list.isLoading && <Spinner label="屋号を読み込み中…" showLabel />}
      {list.errorMessage && (
        <Alert tone="error" action={<Button onClick={list.refetch}>再試行</Button>}>
          {list.errorMessage}
        </Alert>
      )}
      {list.data &&
        (list.data.length ? (
          <ul aria-label="登録済みの屋号">
            {list.data.map((item) => (
              <li key={item.id}>{item.name}</li>
            ))}
          </ul>
        ) : (
          <p>屋号は未登録です。</p>
        ))}
      {register.errorMessage && <Alert tone="error">{register.errorMessage}</Alert>}
      <form
        aria-label="屋号登録"
        {...stylex.props(s.formStack)}
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const name = String(new FormData(form).get("name") ?? "").trim();
          if (!name || register.isPending) return;
          try {
            await register.mutateAsync(name);
            form.reset();
          } catch {
            // エラーを表示し、入力を残す。
          }
        }}
      >
        <TextField
          style={formFieldWidths.name}
          name="name"
          label="屋号"
          maxLength={120}
          required
          disabled={register.isPending}
        />
        <Button type="submit" disabled={register.isPending}>
          屋号を登録
        </Button>
      </form>
    </div>
  );
}
