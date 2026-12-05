/**
 * What the Standard assistant remembers about the user (D082): what they asked it to remember, and what it noticed in
 * their chats. Listed on the Memories page in Settings, where each can be forgotten.
 */

/** "asked": the user asked the assistant to remember it; "noticed": noticed in one of their messages. */
export type MemoryOrigin = 'asked' | 'noticed';

export type Memory = {
  id: number;
  /** As the assistant reads it: "Saving for a car", or for a name of theirs, "zwz" means the shop "Zaatar w Zeit". */
  text: string;
  origin: MemoryOrigin;
  /** A date-time: when it was saved or last corrected. */
  savedAt: string;
};

/** Newest first, as the page lists them. */
export function newestFirst(memories: readonly Memory[]): Memory[] {
  return [...memories].sort((a, b) => b.savedAt.localeCompare(a.savedAt) || b.id - a.id);
}

/** Why the memories could not be loaded or forgotten. The data layer turns HTTP failures into these. */
export type MemoriesErrorCode =
  /** The phone could not reach the backend. */
  | 'network'
  /** The backend answered with an error, or with something the app cannot read. */
  | 'unexpected';

export class MemoriesError extends Error {
  readonly code: MemoriesErrorCode;

  constructor(code: MemoriesErrorCode, message: string) {
    super(message);
    this.name = 'MemoriesError';
    this.code = code;
  }
}
