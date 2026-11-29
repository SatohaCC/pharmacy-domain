import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { StorePostingForm } from "./StoreOperationForms";

const meta = {
  title: "features/stores/店舗の掲示管理",
  component: StorePostingForm,
  args: {
    operations: { as_of: "2026-06-01", contact: null, schedule: null, postings: null },
    pending: false,
    onSave: fn(),
  },
} satisfies Meta<typeof StorePostingForm>;
export default meta;
type Story = StoryObj<typeof meta>;

export const PostingChannel: Story = {
  play: async ({ canvasElement }) => {
    const item = within(within(canvasElement).getByRole("group", { name: "開局時間" }));
    const website = item.getByRole("checkbox", { name: "自局ウェブサイトの掲載を確認" });
    await userEvent.click(website);
    await expect(website).toBeChecked();
    await expect(item.getByRole("checkbox", { name: "薬局内外の掲示を確認" })).not.toBeChecked();
  },
};
