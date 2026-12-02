import { describe, expect, it } from "vitest";
import { estimatePasswordStrength } from "./passwordStrength.js";

describe("password strength estimation", () => {
  it("distinguishes length validation from estimated strength", () => {
    const short = estimatePasswordStrength("short");
    expect(short.meetsRules).toBe(false);
    expect(short.meetsLength).toBe(false);
    expect(short.suggestions[0]).toMatch(/at least 12/i);

    const longButWeak = estimatePasswordStrength("aaaaaaaaaaaa");
    expect(longButWeak.meetsRules).toBe(true);
    expect(longButWeak.score).toBeLessThan(3);

    const stronger = estimatePasswordStrength("correct-horse-battery-staple");
    expect(stronger.meetsRules).toBe(true);
    expect(stronger.score).toBeGreaterThanOrEqual(3);
    expect(stronger.label).toBeTruthy();
  });

  it("does not treat classroom-length passwords as meeting signup rules", () => {
    const classroom = estimatePasswordStrength("admin");
    expect(classroom.meetsRules).toBe(false);
    expect(classroom.meetsLength).toBe(false);
  });
});
