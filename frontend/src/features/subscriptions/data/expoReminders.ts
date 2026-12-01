import * as Notifications from 'expo-notifications';

import type { Reminders } from '../application/interfaces';
import type { PlannedReminder } from '../domain';

/** Every reminder this app schedules starts with this, so replacing them never touches anything else. */
const PREFIX = 'subscription:';

let handlerSet = false;

/** Shows a reminder that arrives while the app is open as a banner too (D065). */
function showWhileOpen(): void {
  if (handlerSet) return;
  handlerSet = true;
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }),
  });
}

/**
 * The phone's own notifications for subscriptions (D065), with expo-notifications: local, scheduled on the phone,
 * so they arrive even when the app is closed. Asks for permission the first time there is something to schedule.
 */
export class ExpoReminders implements Reminders {
  async replaceAll(plan: readonly PlannedReminder[]): Promise<void> {
    showWhileOpen();
    const scheduled = await Notifications.getAllScheduledNotificationsAsync();
    await Promise.all(
      scheduled.filter((request) => request.identifier.startsWith(PREFIX)).map((request) => Notifications.cancelScheduledNotificationAsync(request.identifier)),
    );
    if (plan.length === 0) return;

    let permission = await Notifications.getPermissionsAsync();
    if (!permission.granted && permission.canAskAgain) permission = await Notifications.requestPermissionsAsync();
    if (!permission.granted) return;

    for (const reminder of plan) {
      await Notifications.scheduleNotificationAsync({
        identifier: reminder.key,
        content: { title: reminder.title, body: reminder.body, data: reminder.data },
        trigger: { type: Notifications.SchedulableTriggerInputTypes.DATE, date: reminder.at },
      });
    }
  }
}
