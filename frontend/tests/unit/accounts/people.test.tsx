import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const POST = vi.fn();
const PATCH = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a), PATCH: (...a: unknown[]) => PATCH(...a) },
}));

import { PeopleManager } from "@/components/accounts/PeopleManager";

const PEOPLE = [
  { id: "me", display_name: "Owner", relationship: "self", in_household: true, is_platform_user: true, active: true },
  { id: "asha", display_name: "Asha", relationship: "spouse", in_household: true, is_platform_user: false, active: true },
  { id: "ravi", display_name: "Ravi", relationship: "friend", in_household: false, is_platform_user: false, active: false },
  { id: "kid", display_name: "Kid", relationship: null, in_household: true, is_platform_user: false, active: true },
] as never;

beforeEach(() => {
  [refresh, POST, PATCH].forEach((m) => m.mockReset());
});

describe("PeopleManager", () => {
  it("lists people in words, including who is outside the household or inactive", () => {
    render(<PeopleManager people={PEOPLE} canEdit />);
    expect(screen.getByText(/Myself · uses Truestead/)).toBeInTheDocument();
    expect(screen.getByText(/^Spouse or partner$/, { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText(/Friend · outside your household/)).toBeInTheDocument();
    expect(screen.getByText("Relationship not set")).toBeInTheDocument();
    expect(screen.getByText("Inactive")).toBeInTheDocument();
    // people who sign in are never made inactive from here
    expect(screen.getAllByRole("button", { name: /Make (in)?active/ })).toHaveLength(3);
  });

  it("says so when there is nobody yet, and hides editing from members", () => {
    render(<PeopleManager people={[]} canEdit={false} />);
    expect(screen.getByText(/No people yet/)).toBeInTheDocument();
    expect(screen.getByText(/Only the household owner can add or change people/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add person" })).not.toBeInTheDocument();
  });

  it("adds a person with an idempotency key and refreshes", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<PeopleManager people={PEOPLE} canEdit />);
    await userEvent.type(screen.getByLabelText("Name"), "Meera");
    await userEvent.selectOptions(screen.getByLabelText(/Relationship/), "friend");
    await userEvent.click(screen.getByLabelText(/Lives in my household/));
    await userEvent.click(screen.getByRole("button", { name: "Add person" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/people");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toEqual({ display_name: "Meera", in_household: false, relationship: "friend" });
    expect(screen.getByLabelText("Name")).toHaveValue("");
  });

  it("asks for a name and shows the server's explanation", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Meera is already in your list." } });
    POST.mockResolvedValueOnce({ error: {} });
    render(<PeopleManager people={PEOPLE} canEdit />);
    await userEvent.click(screen.getByRole("button", { name: "Add person" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the person's name.");
    await userEvent.type(screen.getByLabelText("Name"), "Meera");
    await userEvent.click(screen.getByRole("button", { name: "Add person" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already in your list");
    await userEvent.click(screen.getByRole("button", { name: "Add person" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't add the person");
    expect(POST.mock.calls[0][1].body).not.toHaveProperty("relationship");
    expect(refresh).not.toHaveBeenCalled();
  });

  it("makes a person inactive or active again, or explains why not", async () => {
    PATCH.mockResolvedValueOnce({ data: {} });
    PATCH.mockResolvedValueOnce({ error: { detail: "Asha can't be made inactive: they hold HDFC Savings." } });
    PATCH.mockResolvedValueOnce({ error: {} });
    render(<PeopleManager people={PEOPLE} canEdit />);
    await userEvent.click(screen.getByRole("button", { name: "Make active" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(PATCH.mock.calls[0][0]).toBe("/people/{personId}");
    expect(PATCH.mock.calls[0][1].params.path.personId).toBe("ravi");
    expect(PATCH.mock.calls[0][1].body).toEqual({ active: true });
    const [asha] = screen.getAllByRole("button", { name: "Make inactive" });
    await userEvent.click(asha);
    expect(await screen.findByRole("alert")).toHaveTextContent("they hold HDFC Savings");
    await userEvent.click(asha);
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't change the person");
    expect(refresh).toHaveBeenCalledTimes(1);
  });
});
