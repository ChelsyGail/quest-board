import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  MISSING_COLLECTION_INSTRUCTIONS,
  collectionInstructionsText,
} from "./rewards.js";

const claimReward = vi.fn();
const listRewards = vi.fn();
const getAchievements = vi.fn();

vi.mock("./rewards.js", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    getRewardsClient: () => ({
      isDemo: false,
      getAchievements,
      listRewards,
      claimReward,
    }),
    rewardsMode: () => "live",
    rewardsUnavailableMessage: () => "unavailable",
  };
});

import RewardsPage from "./RewardsPage.jsx";

const SESSION = { token: "tok-a", userId: "42", userName: "Ada" };

const eligibleReward = {
  id: "r2",
  title: "QuestBoard sticker pack",
  description: "Stickers",
  collectionInstructions: null,
  costPoints: 15,
  requirements: "15 points",
  eligibility: "eligible",
  claimed: false,
  missing: [],
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.spyOn(window, "confirm").mockReturnValue(true);
  getAchievements.mockResolvedValue({
    earnedPoints: 40,
    spendablePoints: 40,
    badges: [],
  });
  listRewards.mockResolvedValue({
    items: [eligibleReward],
    page: { number: 1, size: 20, totalItems: 1, totalPages: 1 },
  });
});

describe("claim confirmation and collection instructions", () => {
  it("shows honest fallback text when instructions are missing", () => {
    expect(collectionInstructionsText(null)).toBe(MISSING_COLLECTION_INSTRUCTIONS);
    expect(collectionInstructionsText("  ")).toBe(MISSING_COLLECTION_INSTRUCTIONS);
    expect(collectionInstructionsText("Pick up at desk")).toBe("Pick up at desk");
  });

  it("shows claim confirmation after success and keeps instructions after refresh", async () => {
    const user = userEvent.setup();
    claimReward.mockResolvedValue({
      claim: {
        rewardId: "r2",
        rewardName: "QuestBoard sticker pack",
        collectionInstructions: null,
      },
      reward: { ...eligibleReward, eligibility: "claimed", claimed: true },
      achievements: { earnedPoints: 40, spendablePoints: 25, badges: [] },
    });
    listRewards
      .mockResolvedValueOnce({
        items: [eligibleReward],
        page: { number: 1, size: 20, totalItems: 1, totalPages: 1 },
      })
      .mockResolvedValue({
        items: [{ ...eligibleReward, eligibility: "claimed", claimed: true }],
        page: { number: 1, size: 20, totalItems: 1, totalPages: 1 },
      });

    render(<RewardsPage session={SESSION} onSessionExpired={vi.fn()} />);
    const card = (await screen.findByText(/QuestBoard sticker pack/i)).closest("li");
    await user.click(within(card).getByRole("button", { name: /^Claim$/i }));

    await waitFor(() => expect(claimReward).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect(document.body.textContent).toMatch(
        /Collection instructions have not been provided yet/i
      )
    );
    expect(document.body.textContent).toMatch(/Claimed “QuestBoard sticker pack”/i);

    await user.click(screen.getByRole("button", { name: /Refresh/i }));
    await waitFor(() =>
      expect(document.body.textContent).toMatch(
        /Collection instructions have not been provided yet/i
      )
    );
  });

  it("prevents duplicate clicks while a claim is processing and shows stored instructions", async () => {
    const user = userEvent.setup();
    let finish;
    claimReward.mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        })
    );
    listRewards.mockResolvedValue({
      items: [
        {
          ...eligibleReward,
          collectionInstructions: "Collect at the student centre desk.",
        },
      ],
      page: { number: 1, size: 20, totalItems: 1, totalPages: 1 },
    });

    render(<RewardsPage session={SESSION} onSessionExpired={vi.fn()} />);
    const card = (await screen.findByText(/QuestBoard sticker pack/i)).closest("li");
    await user.click(within(card).getByRole("button", { name: /^Claim$/i }));
    expect(await screen.findByRole("button", { name: /Claiming/i })).toBeDisabled();
    expect(claimReward).toHaveBeenCalledTimes(1);

    finish({
      claim: { rewardId: "r2" },
      reward: {
        ...eligibleReward,
        collectionInstructions: "Collect at the student centre desk.",
        eligibility: "claimed",
        claimed: true,
      },
      achievements: { earnedPoints: 40, spendablePoints: 25, badges: [] },
    });

    expect(
      await screen.findByText(/Collect at the student centre desk/i)
    ).toBeInTheDocument();
    expect(claimReward).toHaveBeenCalledTimes(1);
  });
});
