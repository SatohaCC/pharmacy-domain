import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { ManagementShell } from "./ManagementShell";

const meta: Meta<typeof ManagementShell> = {
  title: "Shared/Components/ManagementShell",
  component: ManagementShell,
  args: {
    title: "法人管理",
    scopeLabel: "法人管理",
    userDisplayName: "法人 管理者",
    userSubLabel: "admin",
    roleBadges: [{ label: "法人管理者", tone: "success" }],
    navLabel: "管理メニュー",
    navItems: [
      { id: "home", label: "管理ホーム", href: "/tenant", active: true },
      { id: "stores", label: "店舗管理", href: "/tenant/manage/stores" },
      { id: "staff", label: "全社ユーザー管理", href: "/tenant/staff" },
    ],
    breadcrumbs: [{ label: "管理ホーム", href: "/tenant" }, { label: "店舗管理" }],
    headerActions: (
      <>
        <Badge tone="neutral">管理シェル</Badge>
        <Button type="button" variant="outlined" size="sm">
          ログアウト
        </Button>
      </>
    ),
    children: <p>メインコンテンツ領域</p>,
  },
};

export default meta;
type Story = StoryObj<typeof ManagementShell>;

export const Default: Story = {};

export const Collapsed: Story = {
  args: {
    defaultCollapsed: true,
  },
};
