import { fireEvent, render } from "@testing-library/react-native";

import { Button, RiskBadge } from "./Primitives";

describe("TalkShield UI primitives", () => {
  it("renders an accessible action button and handles presses", async () => {
    const onPress = jest.fn();
    const screen = await render(<Button label="Check caller" onPress={onPress} />);
    fireEvent.press(screen.getByRole("button"));
    expect(onPress).toHaveBeenCalledTimes(1);
  });

  it("renders a risk label without relying on color alone", async () => {
    const screen = await render(<RiskBadge label="HIGH" tone="high" />);
    expect(screen.getByText("HIGH")).toBeTruthy();
  });
});
