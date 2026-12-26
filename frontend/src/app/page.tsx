import * as stylex from "@stylexjs/stylex";
import type { Metadata } from "next";
import Link from "next/link";
import { HealthStatusContainer } from "@/features/health/HealthStatusContainer";
import { pageStyles as s } from "./page.styles";

export const metadata: Metadata = {
  title: "薬局ドメインシステム",
  description: "薬局の店舗業務、法人管理、ベンダー管理の入口です。",
};

export default function HomePage() {
  return (
    <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
      <section aria-labelledby="system-title" {...stylex.props(s.hero)}>
        <div {...stylex.props(s.intro)}>
          <h1 id="system-title" {...stylex.props(s.title)}>
            薬局ドメインシステム
          </h1>
          <p {...stylex.props(s.description)}>
            店舗の薬歴業務、研修・資格実績、法人の運営管理を行うシステムです。
          </p>
        </div>
        <div {...stylex.props(s.entrances)}>
          <section aria-labelledby="tenant-login-title" {...stylex.props(s.entrance, s.tenant)}>
            <h2 id="tenant-login-title" {...stylex.props(s.sectionTitle)}>
              薬局・法人の方
            </h2>
            <p {...stylex.props(s.description)}>
              所属する法人のアカウントで、店舗業務や法人管理を開きます。
            </p>
            <Link href="/login" {...stylex.props(s.login, s.loginPrimary)}>
              法人ログイン
            </Link>
          </section>
          <section aria-labelledby="vendor-login-title" {...stylex.props(s.entrance)}>
            <h2 id="vendor-login-title" {...stylex.props(s.sectionTitle)}>
              ベンダー担当者の方
            </h2>
            <p {...stylex.props(s.description)}>
              ベンダー用アカウントで、法人情報や運用設定を管理します。
            </p>
            <Link href="/vendor/login" {...stylex.props(s.login, s.loginSecondary)}>
              ベンダーログイン
            </Link>
          </section>
        </div>
      </section>

      <section aria-labelledby="system-status-title" {...stylex.props(s.status)}>
        <h2 id="system-status-title" {...stylex.props(s.sectionTitle)}>
          システム稼働状態
        </h2>
        <HealthStatusContainer />
      </section>
    </main>
  );
}
