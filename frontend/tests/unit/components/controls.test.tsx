import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Button, IconButton } from "@/components/ui/Button";
import { Avatar, Badge, Card } from "@/components/ui/Display";
import { Input, Textarea } from "@/components/ui/Input";
import { Checkbox, RadioGroup, Switch } from "@/components/ui/Selection";
import { cn } from "@/lib/cn";

describe("cn", () => {
  it("merges and resolves conflicting utilities", () => {
    expect(cn("p-2", false, "p-4")).toBe("p-4");
  });
});

describe("Button", () => {
  it("calls onClick and defaults to type=button", async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Record expense</Button>);
    const button = screen.getByRole("button", { name: "Record expense" });
    expect(button).toHaveAttribute("type", "button");
    await userEvent.click(button);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("blocks repeat clicks while loading, keeps focus and reports busy", async () => {
    const onClick = vi.fn();
    render(
      <Button loading onClick={onClick}>
        Save
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Save" });
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button).toHaveAttribute("aria-disabled", "true");
    button.focus();
    await userEvent.click(button);
    await userEvent.keyboard("{Enter}");
    expect(onClick).not.toHaveBeenCalled();
    expect(button).toHaveFocus();
  });

  it("does not click when disabled", async () => {
    const onClick = vi.fn();
    render(
      <Button disabled onClick={onClick}>
        Save
      </Button>,
    );
    await userEvent.click(screen.getByRole("button"));
    expect(onClick).not.toHaveBeenCalled();
  });

  it("works without an onClick handler and supports variants and compact size", async () => {
    render(
      <Button variant="danger" size="compact">
        Delete
      </Button>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByRole("button")).toHaveClass("min-h-8");
  });
});

describe("IconButton", () => {
  it("has the label as its accessible name", () => {
    render(<IconButton label="Close" icon={<svg />} />);
    expect(screen.getByRole("button", { name: "Close" })).toBeInTheDocument();
  });
});

describe("Input", () => {
  it("links the label, hint and error with aria-describedby", () => {
    render(<Input label="Amount" hint="Rupees only" error="Enter a number, for example 450.00" />);
    const input = screen.getByLabelText("Amount");
    expect(input).toHaveAttribute("aria-invalid", "true");
    const described = input.getAttribute("aria-describedby")!.split(" ");
    expect(described).toHaveLength(2);
    expect(document.getElementById(described[0])).toHaveTextContent("Rupees only");
    expect(document.getElementById(described[1])).toHaveTextContent("Enter a number");
  });

  it("has no description or invalid flag when there is no hint or error", () => {
    render(<Input label="Payee" />);
    const input = screen.getByLabelText("Payee");
    expect(input).not.toHaveAttribute("aria-describedby");
    expect(input).not.toHaveAttribute("aria-invalid");
  });

  it("marks required fields in words", () => {
    render(<Input label="Payee" required />);
    expect(screen.getByText("(required)")).toBeInTheDocument();
  });

  it("money variant shows the rupee sign and a decimal keypad", () => {
    render(<Input label="Amount" money id="amt" />);
    expect(screen.getByLabelText("Amount")).toHaveAttribute("inputmode", "decimal");
    expect(screen.getByText("₹")).toBeInTheDocument();
  });

  it("keeps a caller-chosen inputMode on non-money inputs", () => {
    render(<Input label="Code" inputMode="numeric" />);
    expect(screen.getByLabelText("Code")).toHaveAttribute("inputmode", "numeric");
  });
});

describe("Textarea", () => {
  it("wires hint and error and the required marker", () => {
    render(<Textarea label="Note" hint="Optional" error="Too long" required />);
    const field = screen.getByLabelText(/Note/);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field.getAttribute("aria-describedby")).toContain("hint");
  });

  it("is plain without hint or error", () => {
    render(<Textarea label="Note" id="n" />);
    expect(screen.getByLabelText("Note")).not.toHaveAttribute("aria-describedby");
  });
});

describe("Checkbox, RadioGroup, Switch", () => {
  it("toggles a checkbox from its label and shows the hint", async () => {
    const onChange = vi.fn();
    render(<Checkbox label="Remind me" hint="By email" onCheckedChange={onChange} />);
    await userEvent.click(screen.getByLabelText("Remind me"));
    expect(onChange).toHaveBeenCalledWith(true);
    expect(screen.getByText("By email")).toBeInTheDocument();
  });

  it("renders a checkbox without a hint", () => {
    render(<Checkbox label="Plain" />);
    expect(screen.getByRole("checkbox", { name: "Plain" })).toBeInTheDocument();
  });

  it("selects a radio option from its label", async () => {
    const onValueChange = vi.fn();
    render(
      <RadioGroup
        legend="Regime"
        defaultValue="old"
        onValueChange={onValueChange}
        options={[
          { value: "old", label: "Old" },
          { value: "new", label: "New" },
          { value: "x", label: "Off", disabled: true },
        ]}
      />,
    );
    expect(screen.getByRole("group", { name: "Regime" })).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("New"));
    expect(onValueChange).toHaveBeenCalledWith("new");
  });

  it("flips a switch with the space key", async () => {
    const onCheckedChange = vi.fn();
    render(<Switch label="Weekly summary" onCheckedChange={onCheckedChange} />);
    screen.getByRole("switch", { name: "Weekly summary" }).focus();
    await userEvent.keyboard(" ");
    expect(onCheckedChange).toHaveBeenCalledWith(true);
  });
});

describe("Badge, Card, Avatar", () => {
  it("badge shows words and an optional hidden icon", () => {
    render(<Badge tone="success" icon={<i data-testid="i" />}>Paid</Badge>);
    expect(screen.getByText("Paid")).toBeInTheDocument();
    expect(screen.getByTestId("i").parentElement).toHaveAttribute("aria-hidden", "true");
  });

  it("badge works without an icon", () => {
    render(<Badge>Draft</Badge>);
    expect(screen.getByText("Draft")).toBeInTheDocument();
  });

  it("card renders children and merges classes", () => {
    render(<Card className="p-6">Body</Card>);
    expect(screen.getByText("Body")).toHaveClass("p-6");
  });

  it("avatar names the person and shows initials", () => {
    render(<Avatar name="Asha Rao Kumar" />);
    expect(screen.getByRole("img", { name: "Asha Rao Kumar" })).toBeInTheDocument();
    expect(screen.getByText("AR")).toBeInTheDocument();
  });

  it("avatar accepts an image source", () => {
    render(<Avatar name="Dev" src="/x.png" />);
    expect(screen.getByRole("img", { name: "Dev" })).toBeInTheDocument();
  });
});
