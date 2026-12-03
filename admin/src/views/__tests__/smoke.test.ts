import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import LedgerView from "../LedgerView.vue";

describe("LedgerView", () => {
  it("shows skeleton placeholder text", () => {
    const wrapper = mount(LedgerView);
    expect(wrapper.text()).toContain("骨架");
  });
});
