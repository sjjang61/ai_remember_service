import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { UploadCancelledError, useCancelUpload, useUploadFile } from "./api";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("upload cancel", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("aborts the in-flight storage PUT and deletes the pending upload", async () => {
    const calls: string[] = [];
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      calls.push(`${method} ${url}`);
      if (url.endsWith("/uploads/presign")) {
        return Promise.resolve(
          json({ upload_id: 7, upload_url: "http://minio/put", headers: {}, expires_in: 300 }),
        );
      }
      if (url === "http://minio/put") {
        // 느린 업로드: abort 될 때까지 끝나지 않는다
        return new Promise<Response>((_, reject) => {
          init?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        });
      }
      if (method === "DELETE") return Promise.resolve(new Response(null, { status: 204 }));
      return Promise.resolve(json([]));
    });
    vi.stubGlobal("fetch", fetchMock);

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={qc}>{children}</QueryClientProvider>
    );
    const { result } = renderHook(() => ({ upload: useUploadFile(1), cancel: useCancelUpload(1) }), {
      wrapper,
    });

    const file = new File(["x"], "IMG_1467.jpg", { type: "image/jpeg" });
    let outcome!: Promise<unknown>;
    act(() => {
      // 거부(취소)를 바로 받아 두어 unhandled rejection 이 되지 않게 한다
      outcome = result.current.upload.mutateAsync({ file, kind: "photo" }).catch((e: unknown) => e);
    });
    await waitFor(() => expect(calls).toContain("PUT http://minio/put"));

    await act(() => result.current.cancel.mutateAsync(7));

    expect(await outcome).toBeInstanceOf(UploadCancelledError);
    expect(calls).toContain("DELETE /api/v1/spaces/1/uploads/7");
    expect(calls.some((c) => c.includes("/complete"))).toBe(false);
  });
});
