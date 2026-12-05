import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { Button } from "@/shared/ui/button/Button";
import { WorkShell } from "./WorkShell";

const meta: Meta<typeof WorkShell> = {
  title: "Shared/Components/WorkShell",
  component: WorkShell,
  args: {
    title: "さくら薬局 鎌倉店",
    roleBadges: [{ label: "営業中", tone: "success" }],
    headerActions: (
      <>
        <a href="/tenant/stores">店舗切替</a>
        <Button type="button" variant="outlined" size="sm">
          ログアウト
        </Button>
      </>
    ),
    children: <p>薬歴業務コンテンツ</p>,
  },
};

export default meta;
type Story = StoryObj<typeof WorkShell>;

export const Default: Story = {};
