"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { Badge } from "@/shared/ui/badge/Badge";
import { type AccessibleStore, STORE_STATUS_LABELS } from "./api";
import { isPlainPrimaryClick } from "./patientTabs";
import { tenantHomeStyles as s } from "./TenantHome.styles";

export function TenantStoreCards({ stores }: { stores: readonly AccessibleStore[] }) {
  const tenantConsole = useTenantConsoleContext();
  return (
    <ul {...stylex.props(s.list)}>
      {stores.map((store) => (
        <li key={store.id} {...stylex.props(s.card)}>
          <div {...stylex.props(s.cardInfo)}>
            <strong>{store.pharmacy_name ?? store.name}</strong>
            <div {...stylex.props(s.badgeRow)}>
              <Badge tone={store.access_mode === "full" ? "success" : "neutral"}>
                {STORE_STATUS_LABELS[store.business_status]}
              </Badge>
              {store.access_mode === "read_only" && <Badge tone="neutral">閲覧専用</Badge>}
              {store.is_store_admin && <Badge tone="neutral">店舗管理者</Badge>}
            </div>
          </div>
          <Link
            href={`/tenant/stores/${store.id}`}
            onClick={(event) => {
              if (!isPlainPrimaryClick(event)) return;
              const href = `/tenant/stores/${store.id}`;
              if (tenantConsole?.onRequestStoreSwitch) {
                const proceed = tenantConsole.onRequestStoreSwitch(store.id, href);
                if (!proceed) {
                  event.preventDefault();
                  return;
                }
              }
              tenantConsole?.onSelectStore(store.id);
            }}
            {...stylex.props(s.primaryLink)}
          >
            店舗画面を開く
          </Link>
        </li>
      ))}
    </ul>
  );
}
