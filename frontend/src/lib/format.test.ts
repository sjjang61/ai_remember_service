import { describe, expect, it } from "vitest";
import { nextAnniversary, seasonLabel } from "./format";

describe("seasonLabel", () => {
  it("maps months to Korean seasons", () => {
    expect(seasonLabel("2018-07-15T03:00:00Z")).toBe("2018년 여름");
    expect(seasonLabel("2017-12-20T03:00:00Z")).toBe("2017년 겨울");
    expect(seasonLabel("2019-10-01T03:00:00Z")).toBe("2019년 가을");
    expect(seasonLabel("2020-04-01T03:00:00Z")).toBe("2020년 봄");
  });
});

describe("nextAnniversary", () => {
  it("returns this year's date with weekday when still ahead", () => {
    const a = nextAnniversary("2023-12-10", new Date(2026, 11, 1));
    expect(a).toEqual({ label: "12월 10일 (목)", daysLeft: 9, isToday: false });
  });
  it("marks today", () => {
    expect(nextAnniversary("2023-12-10", new Date(2026, 11, 10, 15))?.isToday).toBe(true);
  });
  it("rolls over to next year once passed", () => {
    const a = nextAnniversary("2023-03-01", new Date(2026, 11, 11));
    expect(a?.label.startsWith("3월 1일")).toBe(true);
    expect(a?.daysLeft).toBe(80);
  });
  it("handles a Feb 29 death date in common years", () => {
    expect(nextAnniversary("2024-02-29", new Date(2027, 0, 1))?.label.startsWith("2월 28일")).toBe(true);
  });
  it("returns null without a date", () => {
    expect(nextAnniversary(null)).toBeNull();
  });
});

describe("josa", () => {
  it("picks the particle by final consonant", async () => {
    const { josa } = await import("./format");
    expect(josa("엄마", "을/를")).toBe("엄마를");
    expect(josa("할머님", "을/를")).toBe("할머님을");
    expect(josa("아버지", "이/가")).toBe("아버지가");
    expect(josa("Tom", "은/는")).toBe("Tom는");
  });
});
