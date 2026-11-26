import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import OrdersView from "../OrdersView.vue";

describe("OrdersView", () => {
  it("shows skeleton placeholder text", () => {
    const wrapper = mount(OrdersView);
    expect(wrapper.text()).toContain("骨架");
  });
});
