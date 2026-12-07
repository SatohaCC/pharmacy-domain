"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Button } from "@/shared/ui/button/Button";
import { TextField } from "@/shared/ui/text-field/TextField";
import { generateSecurePassword } from "./passwordGenerator";
import { securePasswordFieldStyles as s } from "./SecurePasswordField.styles";

export interface SecurePasswordFieldProps {
  /** フォーム送信用のフィールド名。 */
  name?: string;
  /** 入力欄ラベル。 */
  label: string;
  /** 入力欄下の補足説明。 */
  description?: string;
  /** 入力値（制御コンポーネント）。 */
  value: string;
  /** 入力値変更コールバック。 */
  onValueChange: (value: string) => void;
  /** バリデーションエラーメッセージ。 */
  errorMessage?: string;
  /** 無効状態。 */
  disabled?: boolean;
  /** 必須入力。 */
  required?: boolean;
  /** 入力欄に適用する StyleX スタイル。 */
  style?: stylex.StyleXStyles;
}

/**
 * 安全なパスワードの自動生成・表示切替・クリップボードコピー補助付きのパスワード入力欄。
 */
export function SecurePasswordField({
  name,
  label,
  description,
  value,
  onValueChange,
  errorMessage,
  disabled = false,
  required = false,
  style = formFieldWidths.name,
}: SecurePasswordFieldProps) {
  const [showPassword, setShowPassword] = useState(false);
  const [copiedValue, setCopiedValue] = useState<string | null>(null);

  const isVisible = showPassword && value.length > 0;
  const isCopied = value.length > 0 && copiedValue === value;

  function handleGenerate() {
    const generated = generateSecurePassword(16);
    onValueChange(generated);
    setShowPassword(true);
    setCopiedValue(null);
  }

  async function handleCopy() {
    if (!value || disabled) return;
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(value);
        setCopiedValue(value);
      } catch {
        // クリップボード権限拒否時は画面操作を阻害しない
      }
    }
  }

  return (
    <div {...stylex.props(s.root)}>
      <TextField
        name={name}
        label={label}
        type={isVisible ? "text" : "password"}
        style={style}
        autoComplete="new-password"
        maxLength={128}
        description={description}
        value={value}
        onValueChange={(next) => {
          onValueChange(next);
          if (copiedValue !== null) {
            setCopiedValue(null);
          }
        }}
        errorMessage={errorMessage}
        required={required}
        disabled={disabled}
        trailing={
          <Button
            type="button"
            variant="text"
            size="sm"
            onClick={() => setShowPassword((prev) => !prev)}
            aria-label={isVisible ? "入力内容を隠す" : "入力内容を表示"}
            disabled={disabled}
          >
            {isVisible ? "隠す" : "表示"}
          </Button>
        }
      />
      <div {...stylex.props(s.actions)}>
        <Button
          type="button"
          variant="tonal"
          size="sm"
          onClick={handleGenerate}
          disabled={disabled}
        >
          安全なパスワードを自動生成
        </Button>
        <Button
          type="button"
          variant="text"
          size="sm"
          onClick={handleCopy}
          disabled={disabled || value.length === 0}
        >
          {isCopied ? "コピーしました" : "コピー"}
        </Button>
      </div>
    </div>
  );
}
