function config() {
  return {
    models: {
      "gpt-6.2-sol": {
        provider: "codex",
        label: "GPT-6.2 Sol",
        family: "gpt",
        effortOption: "reasoningEffort",
        allowedEfforts: ["low", "medium", "high", "xhigh", "max", "ultra"],
      },
      "muse-wonder-1.0": {
        provider: "muse",
        label: "Muse Wonder 1.0",
        family: "muse",
        effortOption: "reasoningEffort",
        allowedEfforts: ["minimal", "low", "medium", "high", "xhigh", "max"],
      },
      "muse-ember-1.1": {
        provider: "muse",
        label: "Muse Ember 1.1",
        family: "muse",
        effortOption: "reasoningEffort",
        allowedEfforts: ["minimal", "low", "medium", "high", "xhigh", "max"],
      },
      "muse-spark-1.3": {
        provider: "muse",
        label: "Muse Spark 1.3",
        family: "muse",
        effortOption: "reasoningEffort",
        allowedEfforts: ["minimal", "low", "medium", "high", "xhigh", "max"],
      },
      "gemini-4-neon": {
        provider: "antigravity",
        label: "Gemini 4 Neon",
        family: "gemini",
        effortOption: "thought_level",
        allowedEfforts: ["low", "medium", "high", "xhigh"],
      },
    },
    implementation: ["muse-ember-1.1", "max"],
    escalation: ["muse-spark-1.3", "max"],
    finalize: ["muse-ember-1.1", "max"],
    reviewMaxRounds: 2,
    checkCommand: "pnpm check",
    routes: {
      "complexity:trivial": {
        prePlan: false,
        design: ["gemini-4-neon", "low"],
        red: ["gemini-4-neon", "low"],
        review: [
          ["gpt-6.2-sol", "low"],
          ["muse-wonder-1.0", "high"],
        ],
      },
      "complexity:low": {
        prePlan: false,
        design: ["gemini-4-neon", "low"],
        red: ["gemini-4-neon", "low"],
        review: [
          ["gpt-6.2-sol", "low"],
          ["muse-wonder-1.0", "high"],
        ],
      },
      "complexity:mid": {
        prePlan: false,
        design: ["gemini-4-neon", "medium"],
        red: ["gemini-4-neon", "medium"],
        review: [
          ["gpt-6.2-sol", "low"],
          ["muse-wonder-1.0", "high"],
        ],
      },
      "complexity:high": {
        prePlan: ["muse-spark-1.3", "high"],
        design: ["gemini-4-neon", "high"],
        red: ["gemini-4-neon", "high"],
        review: [
          ["gpt-6.2-sol", "medium"],
          ["muse-wonder-1.0", "high"],
        ],
      },
    },
  };
}
