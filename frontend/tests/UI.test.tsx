import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Modal, StatCard, StatusBadge, Table } from "@/components/UI";

describe("UI components", () => {
  it("renders semantic status badges", () => {
    render(<><StatusBadge status="PASS" /><StatusBadge status="BLOCK" /><StatusBadge status="NEEDS_REVIEW" /></>);
    expect(screen.getByText("PASS")).toBeInTheDocument();
    expect(screen.getByText("BLOCK")).toBeInTheDocument();
    expect(screen.getByText("NEEDS REVIEW")).toBeInTheDocument();
  });

  it("renders stat cards with values", () => {
    render(<StatCard label="Total Agents" value={3} hint="live" />);
    expect(screen.getByText("Total Agents")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("live")).toBeInTheDocument();
  });

  it("renders tables and empty states", () => {
    const { rerender } = render(<Table headers={["Name", "Status"]} rows={[["Agent A", "PASS"]]} />);
    expect(screen.getByText("Agent A")).toBeInTheDocument();
    rerender(<Table headers={["Name"]} rows={[]} empty="No records" />);
    expect(screen.getByText("No records")).toBeInTheDocument();
  });

  it("opens and closes modal", () => {
    const onClose = vi.fn();
    const { rerender } = render(<Modal open={false} title="Trace" onClose={onClose}><div>Detail</div></Modal>);
    expect(screen.queryByText("Detail")).not.toBeInTheDocument();
    rerender(<Modal open={true} title="Trace" onClose={onClose}><div>Detail</div></Modal>);
    expect(screen.getByText("Detail")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Close"));
    expect(onClose).toHaveBeenCalled();
  });
});
