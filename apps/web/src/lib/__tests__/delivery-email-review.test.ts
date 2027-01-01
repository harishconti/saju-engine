import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/**
 * The delivery email must say what happened to this reading.
 *
 * Every report used to go out as "prepared and reviewed", including the ones the 10-hour deadline
 * released with nobody having looked at them, and the free snapshot, which is never reviewed.
 */

const mocks = vi.hoisted(() => ({
  prisma: {
    report: { findUnique: vi.fn() },
    delivery: { findFirst: vi.fn(), create: vi.fn(), update: vi.fn() },
  },
}));
vi.mock("@/lib/prisma", () => ({ prisma: mocks.prisma }));

const { deliverReport } = await import("../email");

const report = {
  id: "r1",
  userId: "u1",
  kind: "SINGLE",
  tier: "essential",
  audioStatus: null,
  user: { email: "ada@example.com", name: "Ada" },
  profileA: { label: "Ada" },
  order: null,
};

async function sentFor(fields: { reviewOutcome: string; reviewedBy: string | null }) {
  const sent: Array<{ text: string; html: string }> = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init: { body: string }) => {
      sent.push(JSON.parse(init.body));
      return new Response(JSON.stringify({ id: "msg" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }),
  );
  mocks.prisma.report.findUnique.mockResolvedValue({ ...report, ...fields });
  await deliverReport("r1");
  expect(sent).toHaveLength(1);
  return sent[0];
}

beforeEach(() => {
  vi.stubEnv("RESEND_API_KEY", "re_test_key");
  vi.stubEnv("EMAIL_FROM", "Cosmic Saju <reports@cosmicsaju.com>");
  vi.stubEnv("NEXT_PUBLIC_APP_URL", "https://www.cosmicsaju.com");
  mocks.prisma.delivery.findFirst.mockResolvedValue(null);
  mocks.prisma.delivery.create.mockResolvedValue({ id: "d1" });
  mocks.prisma.delivery.update.mockResolvedValue({ id: "d1" });
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe("what the delivery email says about review", () => {
  it("says a person checked it when a person did", async () => {
    const mail = await sentFor({ reviewOutcome: "HUMAN", reviewedBy: "admin_1" });
    for (const body of [mail.text, mail.html]) expect(body).toContain("checked by a person");
  });

  it("says nobody checked it when the deadline released it", async () => {
    const mail = await sentFor({ reviewOutcome: "SLA_AUTO", reviewedBy: null });
    for (const body of [mail.text, mail.html]) {
      expect(body).toContain("Nobody was able to check this one within 10 hours");
      expect(body).not.toMatch(/reviewed|checked by a person/);
    }
  });

  it("claims nothing for a free snapshot, whose outcome column merely defaults to HUMAN", async () => {
    const mail = await sentFor({ reviewOutcome: "HUMAN", reviewedBy: null });
    for (const body of [mail.text, mail.html]) {
      expect(body).toContain("has been prepared, and it is ready.");
      expect(body).not.toMatch(/reviewed|checked by a person|Nobody was able/);
    }
  });
});
