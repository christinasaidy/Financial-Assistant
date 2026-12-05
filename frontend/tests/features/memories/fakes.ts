import type { MemoriesRepository } from '@/features/memories/application/memoriesService';
import { MemoriesError, type Memory } from '@/features/memories/domain';

/** Six memories, as on the canvas (D082): four noticed in chats, two the user asked for. */
export const sixMemories: Memory[] = [
  { id: 1, text: 'Keep answers short', origin: 'asked', savedAt: '2026-11-28T09:00:00Z' },
  { id: 2, text: '"zwz" means the shop "Zaatar w Zeit"', origin: 'asked', savedAt: '2026-12-01T09:00:00Z' },
  { id: 3, text: 'Prefers amounts in LBP', origin: 'noticed', savedAt: '2026-12-02T09:00:00Z' },
  { id: 4, text: 'Is 25 and works at a bank', origin: 'noticed', savedAt: '2026-12-03T09:00:00Z' },
  { id: 5, text: 'Wants to eat out less', origin: 'noticed', savedAt: '2026-12-04T09:00:00Z' },
  { id: 6, text: 'Saving for a car', origin: 'noticed', savedAt: '2026-12-05T09:00:00Z' },
];

/** An in-memory memories backend. */
export class FakeMemoriesRepository implements MemoriesRepository {
  memories: Memory[];
  offline = false;
  calls: string[] = [];

  constructor(memories: Memory[] = sixMemories) {
    this.memories = structuredClone(memories);
  }

  async list(): Promise<Memory[]> {
    this.check('list');
    return structuredClone(this.memories);
  }

  async forget(id: number): Promise<void> {
    this.check(`forget ${id}`);
    this.memories = this.memories.filter((memory) => memory.id !== id);
  }

  async forgetAll(): Promise<void> {
    this.check('forget all');
    this.memories = [];
  }

  private check(call: string) {
    this.calls.push(call);
    if (this.offline) throw new MemoriesError('network', 'Could not reach the server');
  }
}
