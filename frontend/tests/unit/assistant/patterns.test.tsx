import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import {
  AnswerMessage,
  Citation,
  ClarifyingQuestion,
  Conversation,
  DeclinedAction,
  InterpretationLine,
  NotInTheData,
  ProcessingLabel,
  Sources,
  SuggestionAwaitingConfirmation,
  UserMessage,
} from "@/components/truestead/assistant/patterns";

describe("assistant patterns", () => {
  it("renders a log with a user message and a labelled answer", () => {
    render(
      <Conversation>
        <UserMessage>How much on groceries?</UserMessage>
        <AnswerMessage>Body</AnswerMessage>
      </Conversation>,
    );
    const log = screen.getByRole("log", { name: "Conversation" });
    expect(within(log).getByText("How much on groceries?")).toBeInTheDocument();
    expect(within(log).getByRole("article", { name: "Answer" })).toBeInTheDocument();
  });

  it("accepts a custom log label", () => {
    render(<Conversation label="Assistant chat">x</Conversation>);
    expect(screen.getByRole("log", { name: "Assistant chat" })).toBeInTheDocument();
  });

  it("shows the interpretation line and lets it be changed", async () => {
    const onEdit = vi.fn();
    const { rerender } = render(<InterpretationLine reading="Groceries, 1–30 Nov 2026" onEdit={onEdit} />);
    expect(screen.getByText(/I read this as:/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Change this" }));
    expect(onEdit).toHaveBeenCalled();
    rerender(<InterpretationLine reading="x" />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("makes citations real links and lists sources", () => {
    render(
      <>
        <Citation href="/entries/1">₹8,430.00</Citation>
        <Sources items={[{ href: "/entries/1", label: "Grocer, 3 Nov 2026" }]} />
      </>,
    );
    expect(screen.getAllByRole("link")).toHaveLength(2);
    expect(screen.getByRole("link", { name: /₹8,430.00/ })).toHaveAttribute("href", "/entries/1");
    expect(screen.getByRole("region", { name: "Sources" })).toBeInTheDocument();
  });

  it("answers 'not in the data' neutrally with the range covered", () => {
    render(<NotInTheData missing="There are no travel entries." covered="1 Apr to 30 Nov 2026" />);
    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("That is not in your data.");
    expect(note).toHaveTextContent("1 Apr to 30 Nov 2026");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("labels where the answer was processed", () => {
    const { rerender } = render(<ProcessingLabel />);
    expect(screen.getByText("Answered on your server")).toBeInTheDocument();
    rerender(<ProcessingLabel provider="a hosted model" />);
    expect(screen.getByText("Answered by a hosted model (names masked)")).toBeInTheDocument();
  });

  it("says the assistant is read-only and links to where the owner can act", () => {
    render(<DeclinedAction what="pay that bill" href="/obligations" where="Bills and payments" />);
    expect(screen.getByRole("link", { name: "Bills and payments" })).toHaveAttribute("href", "/obligations");
  });

  it("asks a clarifying question with options instead of guessing", async () => {
    const onChoose = vi.fn();
    render(<ClarifyingQuestion question="Which month?" options={["November", "October"]} onChoose={onChoose} />);
    expect(screen.getByRole("group", { name: "Which month?" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "October" }));
    expect(onChoose).toHaveBeenCalledWith("October");
  });

  it("shows a suggestion with its source and confidence, posting nothing until accepted", async () => {
    const onAccept = vi.fn();
    const onChange = vi.fn();
    render(
      <SuggestionAwaitingConfirmation value="Groceries" source="rule" confidence="high" onAccept={onAccept} onChange={onChange} className="mt-2" />,
    );
    expect(screen.getByText("Suggested")).toBeInTheDocument();
    expect(screen.getByText(/from Rule, high confidence/)).toBeInTheDocument();
    expect(onAccept).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Accept" }));
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(onAccept).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledTimes(1);
  });
});
