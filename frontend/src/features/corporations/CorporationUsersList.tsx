"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { fetchVendorStaff } from "@/features/staff/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { corporationsWorkspaceStyles as s } from "./CorporationsWorkspace.styles";

/** 法人詳細（ユーザータブ）に表示する法人内ユーザー一覧（Route 2）。 */
export function CorporationUsersList({
  corporationId,
  refreshToken = 0,
}: {
  corporationId: string;
  refreshToken?: number;
}) {
  const staffList = useAppQuery({
    queryKey: ["vendor", "corporation-staff", corporationId, refreshToken],
    queryFn: ({ signal }) => fetchVendorStaff(corporationId, signal),
    retainPreviousData: true,
    retry: false,
  });

  return (
    <section aria-labelledby="corp-users-list-heading" {...stylex.props(s.editPanel)}>
      <h2 id="corp-users-list-heading">この法人のユーザー一覧</h2>
      {staffList.isLoading && <p role="status">ユーザーを読み込み中…</p>}
      {staffList.errorMessage && <Alert tone="error">{staffList.errorMessage}</Alert>}
      {staffList.data && staffList.data.length === 0 && (
        <p>この法人にはまだユーザーが登録されていません。</p>
      )}
      {staffList.data && staffList.data.length > 0 && (
        <ul>
          {staffList.data.map((person) => (
            <li key={person.id}>
              <Link
                href={`/vendor/corporations/${encodeURIComponent(corporationId)}/users/${encodeURIComponent(person.id)}?from=corporation`}
              >
                {person.family_name} {person.given_name}（{person.active ? "有効" : "停止"}）
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
