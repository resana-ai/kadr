import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { Badge } from "../src/badge";
import { Button } from "../src/button";
import { BarList, Funnel } from "../src/charts";
import { Field } from "../src/field";
import { Input, Switch } from "../src/input";
import { Tabs } from "../src/tabs";

describe("ui", () => {
  it("disables a loading button and marks it busy", () => {
    render(<Button loading>ذخیره</Button>);
    const button = screen.getByRole("button", { name: "ذخیره" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
  });

  it("links label, hint and error to the control", () => {
    render(
      <Field label="ایمیل" hint="کاری" error="نامعتبر">
        {(props) => <Input {...props} />}
      </Field>,
    );
    const input = screen.getByLabelText("ایمیل");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("نامعتبر");
  });

  it("moves between tabs with the keyboard", async () => {
    function Harness() {
      const [value, setValue] = useState("a");
      return (
        <Tabs
          label="بخش‌ها"
          value={value}
          onChange={setValue}
          items={[
            { id: "a", label: "یک" },
            { id: "b", label: "دو", count: 3 },
          ]}
        />
      );
    }
    render(<Harness />);
    const first = screen.getByRole("tab", { name: "یک" });
    first.focus();
    await userEvent.keyboard("{End}");
    expect(screen.getByRole("tab", { name: /دو/ })).toHaveAttribute("aria-selected", "true");
  });

  it("toggles a switch", async () => {
    function Harness() {
      const [on, setOn] = useState(false);
      return <Switch checked={on} onChange={setOn} label="غربالگری خودکار" />;
    }
    render(<Harness />);
    const toggle = screen.getByRole("switch", { name: "غربالگری خودکار" });
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "true");
  });

  it("renders badges with text", () => {
    render(<Badge tone="success">A</Badge>);
    expect(screen.getByText("A")).toBeInTheDocument();
  });

  it("draws funnel bars in proportion to their counts and nothing for zero", () => {
    const { container } = render(
      <Funnel
        label="Funnel"
        steps={[
          { label: "Applied", count: 18 },
          { label: "Screening", count: 9, conversion: 0.5 },
          { label: "Interview", count: 3, conversion: 0.3333 },
          { label: "Offer", count: 0, conversion: 0 },
        ]}
      />,
    );
    const bars = [...container.querySelectorAll<HTMLElement>("[data-bar]")];
    expect(bars.map((bar) => bar.style.width)).toEqual(["100%", "50%", "16.7%"]);
    expect(screen.getByRole("figure", { name: "Funnel" })).toHaveTextContent("Offer0");
    expect(screen.getByText("33%")).toBeInTheDocument();
  });

  it("keeps bar-list values readable beside bars scaled to the largest", () => {
    const { container } = render(
      <BarList
        data={[
          { label: "Careers site", value: 8 },
          { label: "Referral", value: 2 },
          { label: "Agency", value: 0 },
        ]}
        valueSuffix=" hires"
      />,
    );
    const rows = [...container.querySelectorAll("li")];
    expect(rows.map((row) => (row.querySelector("span > span") as HTMLElement).style.width)).toEqual(["100%", "25%", "0%"]);
    expect(rows[1]).toHaveTextContent("Referral2 hires");
  });
});
