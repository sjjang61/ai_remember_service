import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

afterEach(() => cleanup());

// jsdom에는 scrollIntoView가 없음
if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = () => {};
}
