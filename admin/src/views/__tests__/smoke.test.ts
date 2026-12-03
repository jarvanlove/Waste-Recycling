import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import SettingsView from "../SettingsView.vue";

describe("SettingsView", () => {
  it("shows skeleton placeholder text", () => {
    const wrapper = mount(SettingsView);
    expect(wrapper.text()).toContain("骨架");
  });
});
