import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { StoreList } from "./StoreList";

const meta = {
  title: "features/stores/店舗一覧",
  component: StoreList,
  args: {
    stores: [
      {
        id: "store-1",
        name: "ひかり薬局",
        corporation_id: "operator-1",
        business_status: "open",
        system_input_status: "enabled",
        created_at: "2025-01-01T00:00:00Z",
        updated_at: "2025-01-01T00:00:00Z",
      },
    ],
    total: 1,
    loading: false,
    error: null,
    onSearch: fn(),
    onRetry: fn(),
  },
} satisfies Meta<typeof StoreList>;
export default meta;
type Story = StoryObj<typeof meta>;

export const SearchByName: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("rowheader", { name: "ひかり薬局" })).toBeVisible();
    await userEvent.type(canvas.getByRole("searchbox", { name: "店舗名で検索" }), "ひかり");
    await userEvent.click(canvas.getByRole("button", { name: "検索" }));
    await expect(args.onSearch).toHaveBeenCalledWith("ひかり");
  },
};
