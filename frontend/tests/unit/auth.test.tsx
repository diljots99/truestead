import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

let pathname = "/";
vi.mock("next/navigation", () => ({ usePathname: () => pathname }));

import { SignInForm } from "@/components/auth/SignInForm";
import { ShellGate } from "@/components/layout/ShellGate";
import { needsSignIn, safeNext, signInUrl } from "@/lib/auth";

describe("routing helpers", () => {
  it("lets signed-out visitors reach only the sign-in steps", () => {
    expect(needsSignIn("/review", false)).toBe(true);
    expect(needsSignIn("/", false)).toBe(true);
    expect(needsSignIn("/review", true)).toBe(false);
    expect(needsSignIn("/fonts/ibm-plex-sans-latin-400-normal.woff2", false)).toBe(false);
    for (const open of ["/sign-in", "/api/auth/login/", "/api/v1/schema", "/_next/static/x.js", "/favicon.ico", "/admin/login/", "/static/admin/css/base.css"]) {
      expect(needsSignIn(open, false)).toBe(false);
    }
  });

  it("follows only paths on this site", () => {
    expect(safeNext("/entries/42")).toBe("/entries/42");
    for (const bad of [null, undefined, "", "https://evil.test", "//evil.test", "/\\evil.test", "review", "/sign-in?next=/"]) {
      expect(safeNext(bad)).toBe("/");
    }
  });

  it("builds the sign-in address with where you were going", () => {
    expect(signInUrl("/review?x=1")).toBe("/sign-in?next=%2Freview%3Fx%3D1");
    expect(signInUrl("/")).toBe("/sign-in");
  });
});

describe("ShellGate", () => {
  it("shows the app shell everywhere except the sign-in page", () => {
    window.matchMedia = vi.fn().mockReturnValue({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }) as unknown as typeof window.matchMedia;
    pathname = "/review";
    const { rerender } = render(<ShellGate>page</ShellGate>);
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    pathname = "/sign-in";
    rerender(<ShellGate>page</ShellGate>);
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    expect(screen.getByText("page")).toBeInTheDocument();
  });
});

describe("SignInForm", () => {
  const assign = vi.fn();
  const fetchMock = vi.fn();
  beforeEach(() => {
    assign.mockReset();
    fetchMock.mockReset();
    fetchMock.mockResolvedValue({
      url: "http://localhost:3000/api/auth/login/",
      redirected: false,
      text: async () => "<p>The email address and/or password you specified are not correct.</p>",
    });
    vi.stubGlobal("fetch", fetchMock);
    Object.defineProperty(window, "location", { value: { assign }, writable: true, configurable: true });
  });
  afterEach(() => vi.unstubAllGlobals());

  async function fill(email = "owner@example.test", password = "pw") {
    if (email) await userEvent.type(screen.getByLabelText("Email"), email);
    if (password) await userEvent.type(screen.getByLabelText("Password"), password);
  }

  it("fetches Django's sign-in page once so the browser gets its CSRF cookie", async () => {
    render(<SignInForm next="/" />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/auth/login/", { credentials: "same-origin" }));
  });

  it("copes with the server being unreachable when the page opens", async () => {
    fetchMock.mockRejectedValue(new Error("offline"));
    render(<SignInForm next="/" />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("asks for both fields before sending anything", async () => {
    render(<SignInForm next="/" />);
    await fill("owner@example.test", "");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter your email and password.");
    expect(fetchMock).toHaveBeenCalledTimes(1); // only the cookie fetch
  });

  it("signs in and goes to the page you were heading for", async () => {
    render(<SignInForm next="/review" />);
    fetchMock.mockResolvedValue({ url: "http://localhost:3000/", redirected: true });
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/review"));
    const [url, init] = fetchMock.mock.calls.at(-1) as [string, RequestInit];
    expect(url).toBe("/api/auth/login/");
    expect(init.method).toBe("POST");
    expect((init.body as URLSearchParams).get("login")).toBe("owner@example.test");
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/x-www-form-urlencoded");
  });

  it("hands over to Django's next step, such as the authenticator code", async () => {
    render(<SignInForm next="/" />);
    fetchMock.mockResolvedValue({ url: "http://localhost:3000/api/auth/2fa/authenticate/", redirected: true });
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/api/auth/2fa/authenticate/"));
  });

  it("says plainly when the email and password don't match", async () => {
    render(<SignInForm next="/" />);
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That email and password don't match.");
    expect(assign).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("does not call a missing security cookie a wrong password (UX-010)", async () => {
    render(<SignInForm next="/" />);
    fetchMock.mockResolvedValue({ url: "http://localhost:3000/api/auth/login/", redirected: false, status: 403, text: async () => "" });
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("wasn't ready yet");
    expect(alert).not.toHaveTextContent("don't match");
  });

  it("says so when too many tries have locked sign-in for a while", async () => {
    render(<SignInForm next="/" />);
    fetchMock.mockResolvedValue({
      url: "http://localhost:3000/api/auth/login/",
      redirected: false,
      text: async () => "<li>Too many failed login attempts. Try again later.</li>",
    });
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many tries. Wait a few minutes");
  });

  it("explains a network failure", async () => {
    render(<SignInForm next="/" />);
    await fill();
    fetchMock.mockRejectedValue(new Error("offline"));
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach the server.");
  });
});
