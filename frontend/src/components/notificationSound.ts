export const NOTIFICATION_SOUND_EVENT = 'warehouse:notification-sound'

export function notifyWithSound(count: number) {
  if (count > 0) window.dispatchEvent(new CustomEvent<number>(NOTIFICATION_SOUND_EVENT, { detail: count }))
}
