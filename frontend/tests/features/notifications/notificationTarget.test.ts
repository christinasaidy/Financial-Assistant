import { kindLabel, needsReceiptStatus, notificationTarget, receiptIdOf, type AppNotification } from '@/features/notifications/domain';

function note(kind: string, data: Record<string, unknown> = {}): AppNotification {
  return { id: 1, kind, title: 't', body: 'b', data, read: false, createdAt: '2026-12-14T10:00:00Z' };
}

describe('which screen a notification opens', () => {
  it.each(['receipt_ready', 'receipt_failed'])('%s opens the review of its receipt', (kind) => {
    expect(notificationTarget(note(kind, { receipt_id: 42 }), 'needs_review')).toEqual({ screen: 'review', receiptId: 42 });
    expect(notificationTarget(note(kind, { receipt_id: 42 }), 'failed')).toEqual({ screen: 'review', receiptId: 42 });
    expect(notificationTarget(note(kind, { receipt_id: 42 }))).toEqual({ screen: 'review', receiptId: 42 });
  });

  it.each(['receipt_ready', 'receipt_failed'])('%s opens the receipt page when it was saved meanwhile', (kind) => {
    expect(notificationTarget(note(kind, { receipt_id: 42 }), 'confirmed')).toEqual({ screen: 'receipt', receiptId: 42 });
  });

  it.each(['price_rise', 'unusual_receipt'])('%s opens the receipt page, whatever the status', (kind) => {
    expect(notificationTarget(note(kind, { receipt_id: 7 }))).toEqual({ screen: 'receipt', receiptId: 7 });
    expect(notificationTarget(note(kind, { receipt_id: 7 }), 'needs_review')).toEqual({ screen: 'receipt', receiptId: 7 });
  });

  it('opens nothing for budget and subscription notifications', () => {
    for (const kind of ['budget_near', 'budget_limit_reached', 'pace_warning', 'subscription_due', 'subscription_renewal']) {
      expect(notificationTarget(note(kind, { receipt_id: 5, subscription_id: 3 }))).toBeNull();
    }
  });

  it('opens nothing when the receipt id is missing or not a number', () => {
    expect(notificationTarget(note('receipt_ready'))).toBeNull();
    expect(notificationTarget(note('receipt_ready', { receipt_id: '42' }))).toBeNull();
    expect(receiptIdOf(note('price_rise', { receipt_id: null }))).toBeNull();
  });

  it('needs the status only for read and failed', () => {
    expect(needsReceiptStatus(note('receipt_ready', { receipt_id: 1 }))).toBe(true);
    expect(needsReceiptStatus(note('receipt_failed', { receipt_id: 1 }))).toBe(true);
    expect(needsReceiptStatus(note('price_rise', { receipt_id: 1 }))).toBe(false);
    expect(needsReceiptStatus(note('receipt_ready'))).toBe(false);
  });

  it('labels the new kinds', () => {
    expect(kindLabel(note('price_rise'))).toBe('Price up');
    expect(kindLabel(note('unusual_receipt'))).toBe('Check total');
  });
});
