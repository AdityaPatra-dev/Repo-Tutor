import React from "react";
import { MagicCodeScene, MagicCodeStep } from "../primitives/MagicCodeScene";
import { COLORS } from "../design/tokens";

const STEPS: MagicCodeStep[] = [
  {
    startFrame: 0,
    endFrame: 119,
    code: `def call_llm(prompt: str) -> str:
    client = genai.Client()
    response = client.models.generate_content(
        model="gemini-2.5-pro",
        contents=prompt,
    )
    return response.text`,
    highlightLines: [1, 2, 3, 7],
    caption: "At its simplest, call_llm() sends the prompt to Gemini and returns response.text.",
  },
  {
    startFrame: 120,
    endFrame: 239,
    code: `def call_llm(prompt: str, use_cache: bool = True) -> str:
    if use_cache and prompt in cache:
        return cache[prompt]
    client = genai.Client()
    response = client.models.generate_content(
        model="gemini-2.5-pro",
        contents=prompt,
    )
    return response.text`,
    highlightLines: [2, 3],
    callout: { line: 2, label: "Cache Hit Fast-Path", accent: COLORS.success },
    caption: "To avoid duplicate API calls, we add an early cache lookup before calling the model.",
  },
  {
    startFrame: 240,
    endFrame: 359,
    code: `def call_llm(prompt: str, use_cache: bool = True) -> str:
    if use_cache and prompt in cache:
        return cache[prompt]
    client = genai.Client()
    response = client.models.generate_content(
        model="gemini-2.5-pro",
        contents=prompt,
    )
    cache[prompt] = response.text
    save_cache(cache)
    return response.text`,
    highlightLines: [9, 10],
    callout: { line: 9, label: "Persist Response", accent: COLORS.input },
    caption: "On a cache miss, the response is saved to disk so future runs stay fast and deterministic.",
  },
];

export const MagicCodeDemo: React.FC = () => {
  return (
    <MagicCodeScene
      title="How call_llm() Adds Caching"
      filePath="utils/call_llm.py"
      provenance="static_inference"
      language="python"
      steps={STEPS}
    />
  );
};
