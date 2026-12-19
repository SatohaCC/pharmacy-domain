import path from "node:path";
import type { StorybookConfig } from "@storybook/nextjs-vite";
import { stylexVitePlugin } from "../config/stylexVitePlugin.mts";

const config: StorybookConfig = {
  stories: ["../src/{shared,features}/**/*.stories.@(ts|tsx)"],
  framework: {
    name: "@storybook/nextjs-vite",
    options: {},
  },
  viteFinal(viteConfig) {
    return {
      ...viteConfig,
      plugins: [
        ...(viteConfig.plugins ?? []),
        stylexVitePlugin({ rootDir: path.resolve(import.meta.dirname, "..") }),
      ],
    };
  },
};

export default config;
