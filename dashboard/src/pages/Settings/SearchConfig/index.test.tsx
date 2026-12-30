/**
 * SearchConfig.test.tsx — search provider settings page.
 *
 * Covers the search-source hint introduced for #109:
 *   - no provider configured → only provider configuration cards are shown
 *   - a provider configured → it is shown as the current search source
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { App } from "antd";

vi.mock("../../../api/modules/env", () => ({
  envsApi: {
    listEnvs: vi.fn(),
    batchSaveEnvs: vi.fn(),
    deleteEnv: vi.fn(),
  },
}));

import { envsApi } from "../../../api/modules/env";
import searchApi from "../../../api";
import SearchConfigPage from "./index";

const api = vi.mocked(envsApi, true);

function envResp(keys: string[]) {
  return keys.map((key, i) => ({ key, value: `v${i}` })) as never;
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("<SearchConfigPage />", () => {
  it("lists configurable providers without advertising built-in search", async () => {
    api.listEnvs.mockResolvedValue(envResp([]));

    render(<SearchConfigPage />);
    await waitFor(() => expect(api.listEnvs).toHaveBeenCalled());

    expect(await screen.findByText("Parallel Search")).toBeInTheDocument();
    expect(screen.queryByText(/当前搜索源|websearch/i)).not.toBeInTheDocument();
  });

  it("shows the configured provider as the current search source", async () => {
    api.listEnvs.mockResolvedValue(envResp(["TAVILY_API_KEY"]));

    render(<SearchConfigPage />);
    await waitFor(() => expect(api.listEnvs).toHaveBeenCalled());

    expect(await screen.findByText("当前搜索源：Tavily")).toBeInTheDocument();
  });

  it("requires a key before probing or saving Parallel", async () => {
    api.listEnvs.mockResolvedValue(envResp(["PARALLEL_API_KEY"]));
    api.batchSaveEnvs.mockResolvedValue(envResp([]));
    const probe = vi.spyOn(searchApi, "testSearch").mockResolvedValue({
      success: true,
      provider_id: "parallel",
      response_time_ms: 1,
    });

    render(
      <App>
        <SearchConfigPage />
      </App>,
    );
    await screen.findByText("当前搜索源：Parallel Search");
    fireEvent.click(screen.getByRole("button", { name: "common.edit" }));
    const drawer = within(await screen.findByRole("dialog"));
    fireEvent.change(drawer.getByLabelText("PARALLEL_API_KEY"), {
      target: { value: "" },
    });
    fireEvent.click(
      drawer.getByRole("button", { name: "advancedSettings.search.probe" }),
    );
    expect(
      await drawer.findByText("setupWizard.search.required"),
    ).toBeInTheDocument();
    expect(probe).not.toHaveBeenCalled();
    fireEvent.click(drawer.getByRole("button", { name: "common.save" }));
    expect(api.batchSaveEnvs).not.toHaveBeenCalled();
    fireEvent.change(drawer.getByLabelText("PARALLEL_API_KEY"), {
      target: { value: "new-key" },
    });
    fireEvent.click(
      drawer.getByRole("button", { name: "advancedSettings.search.probe" }),
    );
    await waitFor(() =>
      expect(probe).toHaveBeenCalledWith("parallel", {
        PARALLEL_API_KEY: "new-key",
      }),
    );
    fireEvent.click(drawer.getByRole("button", { name: "common.save" }));
    await waitFor(() =>
      expect(api.batchSaveEnvs).toHaveBeenCalledWith({
        PARALLEL_API_KEY: "new-key",
      }),
    );
    probe.mockRestore();
  });
});
