"use client";

import { Button } from "@/shared/ui/button/Button";
import { Dialog, DialogCloseButton } from "@/shared/ui/dialog/Dialog";

import { actionConfirmationStyles } from "./ActionConfirmation.styles";

export interface PendingAction {
  title: string;
  description: string;
  run: () => void;
}

/** 重要操作の対象を提示し、明示的な確認後にだけ操作を実行する。 */
export function ActionConfirmation({
  action,
  onClose,
}: {
  action: PendingAction | null;
  onClose: () => void;
}) {
  return (
    <Dialog
      style={actionConfirmationStyles.dialog}
      open={action !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title={action?.title ?? ""}
      description={action?.description}
      actions={
        <>
          <DialogCloseButton variant="text">キャンセル</DialogCloseButton>
          <Button
            type="button"
            onClick={() => {
              onClose();
              action?.run();
            }}
          >
            確認して進む
          </Button>
        </>
      }
    />
  );
}
