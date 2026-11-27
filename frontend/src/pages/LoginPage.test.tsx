import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { mockFetch } from "../test/mockFetch";
import LoginPage from "./LoginPage";

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={["/login"]}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="*" element={<p>LANDING</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("LoginPage", () => {
  it("signs in, refreshes status, and navigates back to the origin", async () => {
    mockFetch([
      { match: (url) => url === "/api/auth/status", body: { mode: "enforced", authenticated: false, username: null, display_name: null } },
      { match: (url) => url === "/api/auth/login", body: { username: "raka", display_name: "Raka" } },
      { match: (url) => url === "/api/auth/status", body: { mode: "enforced", authenticated: true, username: "raka", display_name: "Raka" }, times: 1 },
    ]);
    renderLogin();

    await userEvent.type(screen.getByLabelText("Username"), "raka");
    await userEvent.type(screen.getByLabelText("Password"), "quiet-lantern-hall");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("LANDING")).toBeInTheDocument();
  });

  it("shows a generic error for invalid credentials", async () => {
    mockFetch([
      { match: (url) => url === "/api/auth/status", body: { mode: "enforced", authenticated: false, username: null, display_name: null } },
      {
        match: (url) => url === "/api/auth/login",
        status: 401,
        body: { error: { code: "invalid_credentials", message: "Wrong username or password." } },
      },
    ]);
    renderLogin();

    await userEvent.type(screen.getByLabelText("Username"), "raka");
    await userEvent.type(screen.getByLabelText("Password"), "nope-nope");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(
      await screen.findByText(/Wrong username or password\. \(code: invalid_credentials\)/),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("explains bootstrap mode when no operator exists", async () => {
    mockFetch([
      { match: (url) => url === "/api/auth/status", body: { mode: "bootstrap", authenticated: false, username: null, display_name: null } },
    ]);
    renderLogin();

    expect(await screen.findByText(/bootstrap mode/i)).toBeInTheDocument();
    expect(screen.getByText(/create_operator\.py/)).toBeInTheDocument();
  });
});
