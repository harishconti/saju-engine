import { prisma } from "./prisma";
import { audit, writeAudit } from "./audit";
import { processJobById } from "./fulfilment";
import { notifyOwnerSecondPayment } from "./owner-alert";
import { after } from "next/server";
import { track } from "@vercel/analytics/server";

/**
 * Dodo Payments webhook processing, shared by the live route and the cleanup cron's replay.
 *
 * The route records the event first and then calls `processDodoEvent`. If the process dies between
 * those two steps, the row stays with `processedAt = null`; the next provider retry (or the daily
 * cleanup cron) replays the stored payload through this same function (AU-05).
 *
 * Every branch is written to be safe to run more than once:
 *  - `payment.succeeded` mutates only on the first transition to PAID, so a replay cannot double-
 *    count revenue or create a second GENERATE job;
 *  - a second payment for a paid order never queues a second reading: it is recorded and the owner
 *    is told to refund it;
 *  - `refund.succeeded` is matched by payment id. It closes the order only when it returns the whole
 *    payment that the order was paid with, and only when the order is not already REFUNDED;
 *  - `payment.failed` / `payment.cancelled` only record an audit row.
 *
 * An erased account's payment is still recorded on its retained order (D2: accounting stays
 * correct), but it never queues generation — the customer asked for their reading to be destroyed.
 *
 * Contract: docs/webapp/03-api-spec.md, docs/webapp/05-report-pipeline.md §6
 */

export const DODO_PROVIDER = "dodo";

export interface DodoEvent {
  /** e.g. "payment.succeeded" */
  type?: string;
  timestamp?: string;
  data?: {
    payment_id?: string;
    /** Refund events only. */
    refund_id?: string;
    is_partial?: boolean;
    /** Refund events only: the refunded amount in the currency's smallest unit. */
    amount?: number | null;
    currency?: string | null;
    status?: string;
    metadata?: Record<string, unknown>;
    customer?: { email?: string };
    checkout_session_id?: string;
  };
}

/**
 * Apply a Dodo event's side effects. Returns the event type so the route can echo it.
 * Idempotent: safe to call with the same payload twice.
 */
export async function processDodoEvent(event: DodoEvent): Promise<string> {
  const type = event.type ?? "unknown";
  const orderId = typeof event.data?.metadata?.order_id === "string" ? event.data.metadata.order_id : null;
  const paymentId = event.data?.payment_id ?? null;

  if (type === "payment.succeeded" && orderId) {
    const order = await prisma.order.findUnique({
      where: { id: orderId },
      select: {
        id: true,
        status: true,
        tier: true,
        providerOrderId: true,
        user: { select: { deletedAt: true } },
      },
    });

    if (order && (order.status === "PAID" || order.status === "REFUNDED")) {
      await recordLaterPayment(order.id, order.providerOrderId, paymentId);
      return type;
    }

    if (order && order.status !== "PAID" && order.status !== "REFUNDED") {
      const erased = Boolean(order.user.deletedAt);

      // The status guard is read-then-write, so two concurrent deliveries (the provider retrying
      // while the first attempt is still running) could both pass it. Re-check it as part of the
      // write: only the delivery that actually moves the order to PAID creates the job and counts
      // the revenue, which makes replay safe under concurrency as well as sequentially.
      let createdJobId: string | null = null;
      const transitioned = await prisma.$transaction(async (tx) => {
        const updated = await tx.order.updateMany({
          where: { id: order.id, status: { notIn: ["PAID", "REFUNDED"] } },
          data: { status: "PAID", paidAt: new Date(), provider: "dodo", providerOrderId: paymentId },
        });
        if (updated.count === 0) return false;

        // Order rows are retained for accounting (D2), and the payment must still be recorded — but
        // no reading may be generated for an erased person, so no GENERATE job is queued.
        if (!erased) {
          const job = await tx.job.create({
            data: { orderId: order.id, kind: "GENERATE", state: "QUEUED" },
            select: { id: true },
          });
          createdJobId = job.id;
        }
        await writeAudit(tx, {
          entity: "order",
          entityId: order.id,
          action: "paid",
          actorId: null,
          after: { provider: "dodo", paymentId, tier: order.tier },
        });
        return true;
      });
      if (!transitioned) {
        // Another delivery won the race: the same event twice, or a second payment.
        const current = await prisma.order.findUnique({
          where: { id: order.id },
          select: { providerOrderId: true },
        });
        await recordLaterPayment(order.id, current?.providerOrderId ?? null, paymentId);
        return type;
      }

      // Revenue event, server-side on purpose: it fires on the provider's confirmation rather than
      // on a browser redirect the buyer may never complete, and it cannot be lost to an ad blocker.
      // Only reachable on the first transition to PAID (the guarded write above skips replays), so a
      // duplicate webhook cannot double-count revenue. Wrapped because analytics must never be able
      // to break fulfilment — and the client rejects non-primitive property values by throwing.
      try {
        await track("purchase", { tier: order.tier, provider: "dodo" });
      } catch {
        // Fulfilment already committed; a lost analytics event is acceptable.
      }

      // Dispatch without blocking the provider's 2xx. The scheduled dispatcher runs every 15
      // minutes from `.github/workflows/sla-sweep.yml` (decision D4 — Hobby cannot run a per-minute
      // Vercel cron), so this is the immediate trigger and that workflow is the ceiling on the wait.
      //
      // AU-13 (2026-10-26 audit): this used to run `runDispatchTick(1)`, which claims the OLDEST
      // queued job — during a backlog that is somebody else's order, and the payment that just
      // succeeded waited another round. It now dispatches exactly the job this event created.
      if (createdJobId) {
        const jobId = createdJobId;
        try {
          after(async () => {
            try {
              await processJobById(jobId, "webhook");
            } catch {
              // Job stays QUEUED: the 15-minute dispatcher, the dashboard kick, or an admin
              // regenerate recovers it.
            }
          });
        } catch {
          // `after` unavailable (e.g. replayed outside a request) — recovery paths above pick it up.
        }
      }
    }
  }

  if ((type === "payment.failed" || type === "payment.cancelled") && orderId) {
    // Deliberately NOT cancelling the order: the customer can retry, and Dodo reuses the order id
    // from metadata on a fresh checkout. We only record what happened.
    await audit({
      entity: "order",
      entityId: orderId,
      action: "update",
      actorId: null,
      after: { provider: "dodo", paymentState: type, paymentId },
    });
  }

  if (type === "refund.succeeded") {
    await applyRefund(event, orderId, paymentId);
  }

  return type;
}

/**
 * A successful payment for an order that is already paid (or refunded).
 *
 * The same payment id is a replay. No stored id means an admin marked the order paid by hand before
 * the webhook came, so this is that payment: keep its id, or a later refund could not be matched.
 */
async function recordLaterPayment(orderId: string, knownPaymentId: string | null, paymentId: string | null) {
  if (!paymentId || paymentId === knownPaymentId) return;

  if (!knownPaymentId) {
    const attached = await prisma.order.updateMany({
      where: { id: orderId, providerOrderId: null },
      data: { provider: DODO_PROVIDER, providerOrderId: paymentId },
    });
    if (attached.count > 0) {
      await audit({ entity: "order", entityId: orderId, action: "update", after: { provider: "dodo", paymentId } });
    }
    return;
  }

  if (await secondPaymentOrderId(paymentId)) return;
  await audit({
    entity: "order",
    entityId: orderId,
    action: "second_payment",
    after: { provider: "dodo", paymentId, firstPaymentId: knownPaymentId },
  });
  await notifyOwnerSecondPayment({ orderId, paymentId, firstPaymentId: knownPaymentId });
}

/** The order a recorded second payment was made for, or null. */
async function secondPaymentOrderId(paymentId: string): Promise<string | null> {
  const row = await prisma.auditLog.findFirst({
    where: { entity: "order", action: "second_payment", after: { path: ["paymentId"], equals: paymentId } },
    select: { entityId: true },
  });
  return row?.entityId ?? null;
}

/**
 * Apply a refund to the payment it belongs to.
 *
 * Dodo's refund object always carries `payment_id`; the order id from checkout metadata is only a
 * fallback, because refunds made in the dashboard are not documented to carry it.
 */
async function applyRefund(event: DodoEvent, metadataOrderId: string | null, paymentId: string | null) {
  const select = { id: true, status: true, providerOrderId: true } as const;
  const paidWith = paymentId
    ? await prisma.order.findUnique({ where: { providerOrderId: paymentId }, select })
    : null;
  const secondFor = !paidWith && paymentId ? await secondPaymentOrderId(paymentId) : null;
  const fallbackId = secondFor ?? metadataOrderId;
  const order =
    paidWith ?? (fallbackId ? await prisma.order.findUnique({ where: { id: fallbackId }, select }) : null);

  if (!order) {
    // Not one of ours, or its payment never reached us. The stored event keeps the detail.
    console.error("dodo refund matches no order", paymentId ?? "no payment id");
    return;
  }

  const refund = {
    paymentId,
    refundId: event.data?.refund_id ?? null,
    amount: event.data?.amount ?? null,
    currency: event.data?.currency ?? null,
  };

  // The money returned was for a second payment: the order is still paid by the first.
  const otherPayment =
    !paidWith && Boolean(paymentId && order.providerOrderId && order.providerOrderId !== paymentId);
  if (otherPayment) {
    await audit({
      entity: "order",
      entityId: order.id,
      action: "refund",
      after: { status: order.status, secondPayment: true, ...refund },
    });
    return;
  }

  // Part of the price went back; the customer keeps the reading and the order stays paid.
  if (event.data?.is_partial === true) {
    await audit({ entity: "order", entityId: order.id, action: "partial_refund", after: refund });
    return;
  }

  if (order.status === "REFUNDED") return;
  await prisma.$transaction(async (tx) => {
    await tx.order.update({ where: { id: order.id }, data: { status: "REFUNDED" } });
    await writeAudit(tx, {
      entity: "order",
      entityId: order.id,
      action: "refund",
      actorId: null,
      before: { status: order.status },
      after: { status: "REFUNDED", ...refund },
    });
  });
}
