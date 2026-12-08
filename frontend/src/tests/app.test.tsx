import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PublicSearchSection } from "@/components/PublicSearchSection";
import { AuthProvider } from "@/features/auth/AuthContext";
import { LoginPage, RegisterPage } from "@/pages/AuthPages";
import { LandingPage } from "@/pages/LandingPage";
import { SubmitReportPage } from "@/pages/SubmitReportPage";

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("RecoverGrid Frontend UI", () => {
  it("renders public landing page with search and CTAs", () => {
    renderWithProviders(<LandingPage />);
    expect(screen.getByText(/Smart Lost & Found Recovery/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Search lost or found items/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Report a Lost Item/i })).toBeInTheDocument();
  });

  it("validates login form inputs and shows server errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Invalid email or password" }), { status: 401 })
    );
    renderWithProviders(<LoginPage />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: "user@centralhub.org" } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: "wrongpass" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));
    await waitFor(() => expect(screen.getByText(/Invalid email or password/i)).toBeInTheDocument());
  });

  it("loads default location options on registration page without org clutter", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify([
          {
            id: "11111111-1111-1111-1111-111111111111",
            name: "Central Campus & Venue Hub",
            slug: "central-hub",
            organization_type: "UNIVERSITY",
            predefined_locations: [{ name: "Main Library - Ground Floor", zone: "Library" }],
          },
        ]),
        { status: 200 }
      )
    );
    renderWithProviders(<RegisterPage />);
    await waitFor(() => expect(screen.getByText(/Main Library - Ground Floor/i)).toBeInTheDocument());
    expect(screen.queryByText(/Invite Code/i)).not.toBeInTheDocument();
  });

  it("renders Found report form with private verification fields", () => {
    renderWithProviders(<SubmitReportPage mode="FOUND" />);
    expect(screen.getByText(/Submit a Found Item Report/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Private Verification Details/i)).toBeInTheDocument();
  });

  it("hides public items until searched, then loads results and opens message dialog", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          items: [
            {
              id: "22222222-2222-2222-2222-222222222222",
              report_number: "LST-20261208-AAA111",
              organization_id: "11111111-1111-1111-1111-111111111111",
              user_id: "33333333-3333-3333-3333-333333333333",
              report_type: "LOST",
              item_name: "Black Leather Wallet",
              category: "Wallet",
              description: "Lost near reading desk",
              location: "Main Library - Ground Floor",
              event_datetime: "2026-12-08T10:00:00Z",
              status: "ACTIVE",
              images: [],
              created_at: "2026-12-08T10:00:00Z",
              updated_at: "2026-12-08T10:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 9,
        }),
        { status: 200 }
      )
    );
    renderWithProviders(<PublicSearchSection />);
    // Items must not appear before a search is performed
    expect(screen.getByText(/Start a search to view matching reports/i)).toBeInTheDocument();
    expect(screen.queryByText("Black Leather Wallet")).not.toBeInTheDocument();

    // Perform search
    fireEvent.change(screen.getByPlaceholderText(/Search by item name/i), {
      target: { value: "Wallet" },
    });
    await waitFor(() => expect(screen.getByText("Black Leather Wallet")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Message Owner/i }));
    expect(screen.getByLabelText(/Your Email \/ Gmail/i)).toBeInTheDocument();
  });

  it("detects user location via browser geolocation and map reverse-geocoding API on signup", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "11111111-1111-1111-1111-111111111111",
              name: "Central Hub",
              slug: "central-hub",
              organization_type: "UNIVERSITY",
              predefined_locations: [],
            },
          ]),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            location_name: "Koramangala, Bengaluru",
            display_name: "Koramangala, Bengaluru, India",
            osm_url: "https://www.openstreetmap.org/?mlat=12.9352&mlon=77.6245",
          }),
          { status: 200 }
        )
      );

    Object.defineProperty(globalThis.navigator, "geolocation", {
      configurable: true,
      value: {
        getCurrentPosition: (success: (pos: GeolocationPosition) => void) =>
          success({ coords: { latitude: 12.9352, longitude: 77.6245 } } as GeolocationPosition),
      },
    });

    renderWithProviders(<RegisterPage />);
    fireEvent.click(screen.getByRole("button", { name: /Detect/i }));
    await waitFor(() =>
      expect(screen.getByDisplayValue("Koramangala, Bengaluru")).toBeInTheDocument()
    );
  });
});
