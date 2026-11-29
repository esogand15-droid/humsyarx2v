/* AI screen session cache: revisiting /ai (or /ai/:id) paints the last
   conversation list + messages immediately and refreshes quietly in the
   background. Lives for this tab only; cleared on sign-out with the other
   SWR caches. Never stores protected file content — only chat text/metadata. */
import { peek, put } from '../../lib/swr';
import type { AiConversation } from '../../lib/ai';
import type { ChatMsg } from './useAiChat';

type CachedChat = { msgs: ChatMsg[]; hasMore: boolean };
type CacheShape = {
  convs: AiConversation[] | null;
  mainId: string | null;
  byId: Record<string, CachedChat>;
  activeId: string | null;
};

const KEY = 'ai:screen';
const empty: CacheShape = { convs: null, mainId: null, byId: {}, activeId: null };

function read(): CacheShape {
  return peek<CacheShape>(KEY) ?? empty;
}

function save(next: CacheShape): void {
  put(KEY, next);
}

export function peekCachedConversations(): { items: AiConversation[]; mainId: string | null } {
  const c = read();
  return { items: c.convs ?? [], mainId: c.mainId };
}

export function saveConversations(items: AiConversation[], mainId: string | null): void {
  const c = read();
  save({ ...c, convs: items, mainId });
}

export function peekChat(id: string | null): CachedChat | null {
  if (!id) return null;
  return read().byId[id] ?? null;
}

export function saveChat(id: string | null, msgs: ChatMsg[], hasMore: boolean): void {
  if (!id) return;
  const c = read();
  save({ ...c, byId: { ...c.byId, [id]: { msgs, hasMore } } });
}



export function saveLastActive(id: string | null): void {
  const c = read();
  save({ ...c, activeId: id });
}

export function peekLastActive(): string | null {
  return read().activeId;
}
