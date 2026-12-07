import { describe, expect, it } from "vitest";

import { formatBytes, formatPercent } from "../utils/format";

describe("format utilities", () => {
  it("formats percentages safely", () => {
    expect(formatPercent(24.56)).toBe("24.6%");
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
  });

  it("formats byte sizes across units", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(1024 ** 3)).toBe("1.0 GB");
    expect(formatBytes(null)).toBe("—");
  });
});
