import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { ActionConfirmation } from "./ActionConfirmation";

const meta = { component: ActionConfirmation } satisfies Meta<typeof ActionConfirmation>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Open: Story = {
  args: {
    action: {
      title: "変更を確定",
      description: "選択した項目の変更を確定します。",
      run: () => undefined,
    },
    onClose: () => undefined,
  },
};
