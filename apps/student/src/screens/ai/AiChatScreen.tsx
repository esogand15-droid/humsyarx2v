/* هوشیار — گفتوگوی چندگانه در سطح ChatGPT.
   مسیرها: /ai (گفتوگوی تازه، ساخت تنبل با اولین ارسال) و /ai/:id.
   چیدمان: ≥۷۶۸px دو ستون (تاریخچه + گفتوگو)؛ موبایل: کشوی تاریخچه.
   اسکرول: فقط وقتی کاربر پایین است دنبال استریم میرود؛ بالا رفتن ⇒ دکمهٔ «پایین».
   iOS: ارتفاع با 100dvh و متغیر سراسری --kb (از visualViewport در lib/motion.ts) تا نوار نوشتن بالای کیبورد بماند. */
import { Suspense, lazy, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { AppBar } from '../../components/AppBar';
import { Icon } from '../../icons';
import { QuietLoader } from '../../components/QuietLoader';
import {
  ai,
  aiErrorFrom,
  detectImageIntent,
  extractImagePrompt,
  type AiConversation,
  type AiStatus,
} from '../../lib/ai';
import { ChatMessage } from './ChatMessage';
import { Composer, type ComposerHandle } from './Composer';
import { ConversationList } from './ConversationList';
import {
  peekCachedConversations,
  peekChat,
  saveConversations,
  saveLastActive,
} from './aiCache';
import { faNum } from './dates';
import { pickStarters } from './starters';
import { useAiChat, type ChatMsg } from './useAiChat';
import './ai-chat.css';

const LiveVoiceDock = lazy(() => import('./AiLiveScreen').then((m) => ({ default: m.AiLiveScreen })));

const ZW = '\u200c';
const NEW_TITLE = `گفت${ZW}وگوی جدید`;
const STICK_PX = 96;

/** ارتفاع در دسترس برای گفتوگو: فاصلهٔ ریشه از بالای صفحه (هدر دسکتاپ) و
    از پایین (تببار موبایل یا کیبورد مجازی، هر کدام بزرگتر) ⇒ --aic-top / --aic-bottom. */
function useChatViewport(root: React.RefObject<HTMLElement | null>) {
  useLayoutEffect(() => {
    const el = root.current;
    if (!el) return;
    const vv = window.visualViewport;
    let raf = 0;
    const update = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const top = Math.max(0, el.getBoundingClientRect().top + window.scrollY);
        const tab = document.querySelector<HTMLElement>('.app-tabbar, .tabbar');
        const tabClearance =
          tab && getComputedStyle(tab).display !== 'none'
            ? Math.max(0, window.innerHeight - tab.getBoundingClientRect().top)
            : 0;
        const kb = vv ? Math.max(0, window.innerHeight - vv.height - vv.offsetTop) : 0;
        const hasKb = kb > 80;
        el.style.setProperty('--aic-top', `${Math.round(top)}px`);
        el.style.setProperty('--aic-bottom', `${Math.round(hasKb ? kb : tabClearance)}px`);
        el.classList.toggle('has-kb', hasKb);
      });
    };
    update();
    window.addEventListener('resize', update);
    vv?.addEventListener('resize', update);
    vv?.addEventListener('scroll', update);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', update);
      vv?.removeEventListener('resize', update);
      vv?.removeEventListener('scroll', update);
    };
  }, [root]);
}

export function AiChatScreen() {
  const { id: routeId } = useParams<{ id?: string }>();
  const navigate = useNavigate();
  const rootRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const composerRef = useRef<ComposerHandle>(null);
  // G1 (AUDIT): local preview blob URLs from the composer — revoked on unmount.
  const pendingBlobUrls = useRef<Set<string>>(new Set());
  useEffect(() => () => {
    pendingBlobUrls.current.forEach((u) => URL.revokeObjectURL(u));
    pendingBlobUrls.current.clear();
  }, []);
  useChatViewport(rootRef);

  /* گفت‌وگوی صوتی زنده داخل همین صفحه (گوی بالای نوار نوشتن)؛ ?voice=1 از جاهای دیگر بازش می‌کند. */
  const [searchParams, setSearchParams] = useSearchParams();
  const [voiceOpen, setVoiceOpen] = useState(() => searchParams.get('voice') === '1');
  useEffect(() => {
    if (searchParams.get('voice') !== '1') return;
    setVoiceOpen(true);
    const next = new URLSearchParams(searchParams);
    next.delete('voice');
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  /* ── وضعیت سرویس ─────────────────────────────── */
  const [status, setStatus] = useState<AiStatus | null>(null);
  useEffect(() => {
    let alive = true;
    ai.status()
      .then((s) => alive && setStatus(s))
      .catch(() => {
        /* بدون وضعیت هم گفتوگو کار میکند؛ خطا سر ارسال نشان داده میشود */
      });
    return () => {
      alive = false;
    };
  }, []);

  /* ── فهرست گفتوگوها ──────────────────────────── */
  const cachedConvs = useRef(peekCachedConversations());
  const [convs, setConvs] = useState<AiConversation[]>(cachedConvs.current.items);
  const [convLoading, setConvLoading] = useState(cachedConvs.current.items.length === 0);
  const [convError, setConvError] = useState<string | null>(null);
  const mainIdRef = useRef<string | null>(cachedConvs.current.mainId);  const [query, setQuery] = useState('');
  const queryRef = useRef('');
  queryRef.current = query;

  const fetchConvs = useCallback(async (q: string, quiet = false) => {
    if (!quiet) setConvLoading(true);    try {
      const r = await ai.conversations({ q, limit: 100 });
      if (queryRef.current.trim() !== q.trim()) return;
      if (r.main_conversation_id) mainIdRef.current = r.main_conversation_id;
      const list = (r.conversations || []).filter((c) => !c.archived);
      setConvs(list);
      saveConversations(list, mainIdRef.current);
      setConvError(null);
    } catch (e) {
      setConvError(aiErrorFrom(e).message);
    } finally {
      setConvLoading(false);
    }
  }, []);

  useEffect(() => {
    // On a revisit the cached list paints immediately; refresh quietly so no
    // second skeleton flashes on top of the already-visible history.
    const t = window.setTimeout(() => void fetchConvs(query, cachedConvs.current.items.length > 0), query ? 250 : 0);
    return () => window.clearTimeout(t);
  }, [query, fetchConvs]);

  /* ── گفتوگوی فعال ────────────────────────────── */
  const chat = useAiChat({
    onCreated: (cid) => {
      setConvs((prev) => {
        const pinned = prev.filter((c) => c.pinned).length;
        const now = new Date().toISOString();
        const next = [...prev];
        next.splice(pinned, 0, { id: cid, title: NEW_TITLE, created_at: now, updated_at: now, count: 0 });
        return next;
      });
      navigate(`/ai/${encodeURIComponent(cid)}`, { replace: true });
    },
    onStart: (meta) => {
      if (meta.title) setConvs((prev) => prev.map((c) => (c.id === meta.conversation_id ? { ...c, title: meta.title! } : c)));
    },
    onSettled: () => {
      void fetchConvs(queryRef.current);
      ai.status()
        .then(setStatus)
        .catch(() => undefined);
    },
  });

  const activeId = routeId ? decodeURIComponent(routeId) : null;
  useEffect(() => {
    saveLastActive(activeId);
  }, [activeId]);

  useEffect(() => {
    const effective = activeId || mainIdRef.current;
    if ((effective || null) === chat.cid()) return;
    const cached = effective ? peekChat(effective) : null;
    if (cached && effective) chat.hydrate(effective, cached.msgs, cached.hasMore);
    void chat.load(effective || null, Boolean(cached));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId, convLoading]);

  const active = convs.find((c) => c.id === activeId) || null;

  /* ── اسکرول هوشمند ───────────────────────────── */
  const stickRef = useRef(true);
  const [showJump, setShowJump] = useState(false);
  const olderAnchor = useRef<number | null>(null);

  const toBottom = useCallback((smooth = false) => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' });
  }, []);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const gap = el.scrollHeight - el.scrollTop - el.clientHeight;
    stickRef.current = gap < STICK_PX;
    setShowJump(gap > STICK_PX * 2);
  };

  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    if (olderAnchor.current !== null) {
      el.scrollTop = el.scrollHeight - olderAnchor.current;
      olderAnchor.current = null;
      return;
    }
    if (stickRef.current) el.scrollTop = el.scrollHeight;
  }, [chat.msgs]);

  useEffect(() => {
    stickRef.current = true;
    setShowJump(false);
  }, [activeId]);

  /* ── وضعیت سهمیه/دسترسی ──────────────────────── */
  const blocked = status && (!status.enabled || status.banned);
  const quotaOut = status && !status.unlimited && status.remaining !== null && status.remaining <= 0;
  const lowQuota = status && !status.unlimited && status.remaining !== null && status.remaining > 0 && status.remaining <= 3;
  const canAttach = status?.capabilities?.image !== false;
  const maxChars = status?.max_input_chars || 2000;

  /* ── کنشها ───────────────────────────────────── */
  const [drawer, setDrawer] = useState(false);

  useEffect(() => {
    if (!drawer) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setDrawer(false);
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [drawer]);

  /* پل تصویرساز — «عکس بساز» داخل چتِ عادی، بدون دکمهٔ جدا (پیش‌درآمد فاز ۵).
     خروجی: کارت تصویر در همان گفتگو + برچسب هشدار + دانلود. شکست/انقضا = پیام شفاف فارسی. */
  const runImageIntent = useCallback(
    async (text: string): Promise<boolean> => {
      const prompt = extractImagePrompt(text);
      if (!prompt) return chat.send(text); // موضوع نامشخص → پاسخ عادی هوشیار
      const now = new Date().toISOString();
      const keys = chat.append([
        { role: 'user', text, at: now, status: 'done' },
        { role: 'assistant', text: '', at: now, status: 'streaming' },
      ]);
      stickRef.current = true;
      const aKey = keys[1] || keys[0];
      const settle = (p: Partial<ChatMsg>) => chat.patch(aKey, { at: new Date().toISOString(), ...p });
      try {
        const r = await ai.generateImageJob(prompt, '1:1');
        const deadline = Date.now() + 240_000;
        let fileUrl = '';
        let failMsg = '';
        while (Date.now() < deadline) {
          await new Promise((res) => setTimeout(res, 2000));
          let st;
          try {
            st = await ai.getImageJob(r.job_id);
          } catch {
            continue; // خطای شبکهٔ گذرا — تا دیدلاین ادامه بده
          }
          if (st.status === 'done') {
            fileUrl = st.file_url || ai.imageJobFileUrl(r.job_id);
            break;
          }
          if (st.status === 'failed') {
            failMsg = st.error_message || 'ساخت تصویر ناموفق بود — کمی بعد دوباره تلاش کن.';
            break;
          }
        }
        if (fileUrl) {
          settle({ status: 'done', text: 'تصویرت آماده شد.', image: fileUrl });
          ai.status().then(setStatus).catch(() => undefined);
          return true;
        }
        settle({
          status: 'done',
          text: failMsg || 'ساخت تصویر طول کشید — کمی بعد دوباره امتحان کن.',
        });
      } catch (e) {
        const msg = aiErrorFrom(e);
        settle({ status: 'done', text: msg.message || 'خطا در ساخت تصویر — کمی بعد دوباره تلاش کن.' });
      }
      return true;
    },
    [chat],
  );

  const send = useCallback(
    async (text: string) => {
      stickRef.current = true;
      // پل تصویرساز — نیتِ «عکس بساز» قبل از مسیرِ متنِ عادی؛ گیت‌ها داخل مسیرِ تصویرند
      if (!blocked && status?.capabilities?.image !== false && detectImageIntent(text)) {
        return runImageIntent(text);
      }
      return chat.send(text);
    },
    [chat, status, blocked, runImageIntent],
  );

  const newChat = useCallback(() => {
    setDrawer(false);
    if (!activeId && chat.msgs.length === 0) {
      composerRef.current?.focus();
      return;
    }
    navigate('/ai');
  }, [activeId, chat.msgs.length, navigate]);

  const openConv = useCallback(
    (id: string) => {
      setDrawer(false);
      if (id !== activeId) navigate(`/ai/${encodeURIComponent(id)}`);
    },
    [activeId, navigate],
  );

  const rename = useCallback(async (id: string, title: string) => {
    try {
      await ai.rename(id, title);
      setConvs((prev) => prev.map((c) => (c.id === id ? { ...c, title } : c)));
      return true;
    } catch {
      return false;
    }
  }, []);

  const pin = useCallback(
    async (id: string, pinned: boolean) => {
      try {
        await ai.setPinned(id, pinned);
        void fetchConvs(queryRef.current);
      } catch {
        /* بیصدا */
      }
    },
    [fetchConvs],
  );

  const remove = useCallback(
    async (id: string) => {
      try {
        await ai.remove(id);
        setConvs((prev) => prev.filter((c) => c.id !== id));
        if (id === activeId) navigate('/ai', { replace: true });
        return true;
      } catch {
        return false;
      }
    },
    [activeId, navigate],
  );

  /* تصویر، PDF یا فایل صوتی پیوست‌شده از منوی «+» (شامل ضبط زنده میکروفون). */
  const onSendMedia = async (file: File, kind: 'image' | 'pdf' | 'audio', prompt: string) => {
    let cid = activeId;
    if (!cid) {
      const created = await ai.createConversation(prompt.trim().slice(0, 36) || file.name.slice(0, 36));
      cid = created.id;
      const nowC = new Date().toISOString();
      setConvs((prev) => [{ id: cid!, title: prompt.trim().slice(0, 36) || file.name, created_at: nowC, updated_at: nowC, count: 0 }, ...prev]);
      navigate(`/ai/${encodeURIComponent(cid)}`, { replace: true });
    }
    const res = await ai.askMedia(file, prompt, cid);
    stickRef.current = true;
    const now = new Date().toISOString();
    const tag = kind === 'pdf' ? `[PDF مرجع: ${file.name}]` : kind === 'audio' ? `[فایل صوتی: ${file.name}]` : `[تصویر: ${file.name}]`;
    const userDisplay = prompt.trim() ? `${tag}\n${prompt.trim()}` : tag;
    // G1 (AUDIT): track the local preview URL for revocation on unmount.
    const previewUrl = kind === 'image' ? URL.createObjectURL(file) : undefined;
    if (previewUrl) pendingBlobUrls.current.add(previewUrl);
    chat.append([
      {
        role: 'user',
        text: userDisplay,
        image: previewUrl,
        at: now,
        status: 'done',
      },
      {
        role: 'assistant',
        text: res.answer,
        at: now,
        status: 'done',
      },
    ]);
    ai.status()
      .then(setStatus)
      .catch(() => undefined);
    void fetchConvs(queryRef.current);
  };

  const onReportMessage = useCallback(
    async (msgKey: string, answerText: string) => {
      const list = chat.msgs;
      const idx = list.findIndex((m) => m.key === msgKey);
      const userMsg = idx > 0 ? [...list.slice(0, idx)].reverse().find((m) => m.role === 'user') : undefined;
      await ai.report(userMsg?.text || 'سؤال کاربر', answerText);
    },
    [chat.msgs],
  );

  const clearRefDoc = async () => {
    try {
      await ai.clearReference();
      setStatus((prev) => (prev ? { ...prev, active_reference: null } : prev));
    } catch {
      /* ignore */
    }
  };

  const loadOlder = () => {
    const el = scrollRef.current;
    if (el) olderAnchor.current = el.scrollHeight - el.scrollTop;
    void chat.loadOlder();
  };

  const lastAssistant = useMemo(() => {
    for (let i = chat.msgs.length - 1; i >= 0; i--) if (chat.msgs[i].role === 'assistant') return chat.msgs[i].key;
    return '';
  }, [chat.msgs]);

  const starters = useMemo(() => pickStarters(4), []);

  const [isWide, setIsWide] = useState(() =>
    typeof window !== 'undefined' && !!window.matchMedia?.('(min-width: 768px)').matches,
  );
  useEffect(() => {
    const mq = window.matchMedia?.('(min-width: 768px)');
    if (!mq) return;
    const sync = () => setIsWide(mq.matches);
    mq.addEventListener('change', sync);
    return () => mq.removeEventListener('change', sync);
  }, []);

  const headerActions = useMemo(
    () => (
      <div className="aic-head-actions">
        <button type="button" className="iconbtn" onClick={() => setVoiceOpen(true)} aria-label="تماس صوتی زنده" title="تماس صوتی زنده">
          <Icon name="i-headphones" size={18} />
        </button>
        <button type="button" className="iconbtn" onClick={() => navigate('/ai/scribe')} aria-label="جزوه‌نویس PDF" title="جزوه‌نویس PDF">
          <Icon name="i-file-text" size={18} />
        </button>
        <button type="button" className="iconbtn aic-hist-toggle" onClick={() => setDrawer(true)} aria-label={`تاریخچهٔ گفت${ZW}وگوها`} title={`تاریخچهٔ گفت${ZW}وگوها`}>
          <Icon name="i-menu" size={20} />
        </button>
        <button type="button" className="iconbtn aic-head-new" onClick={newChat} aria-label={NEW_TITLE} title={NEW_TITLE}>
          <Icon name="i-pen" size={18} />
        </button>
      </div>
    ),
    [navigate, newChat],
  );

  const empty = chat.msgs.length === 0 && !chat.loading && !chat.loadError;

  return (
    <div ref={rootRef} className="aic" data-section="ai">
      <AppBar title="هوشیار" sub={active?.title && active.title !== NEW_TITLE ? active.title : `دستیار آموزشی پزشکی`} actions={isWide ? undefined : headerActions} />

      <div className="aic-layout">
        <div className={`aic-scrim${drawer ? ' is-open' : ''}`} onClick={() => setDrawer(false)} aria-hidden="true" />
        <aside className={`aic-side${drawer ? ' is-open' : ''}`} aria-label={`گفت${ZW}وگوها`}>
          <ConversationList
            items={convs}
            loading={convLoading}
            error={convError}
            activeId={activeId}
            query={query}
            onQuery={setQuery}
            onOpen={openConv}
            onNew={newChat}
            onRename={rename}
            onPin={pin}
            onDelete={remove}
            onRetry={() => void fetchConvs(query)}
            onClose={() => setDrawer(false)}
          />
        </aside>

        <section className="aic-pane" aria-label={`گفت${ZW}وگو با هوشیار`}>
          <div ref={scrollRef} className="aic-scroll" onScroll={onScroll}>
            <div className="aic-thread">
              {chat.hasMore && (
                <button type="button" className="ds-btn ds-btn--ghost ds-btn--sm aic-older" onClick={loadOlder} disabled={chat.loadingOlder} aria-busy={chat.loadingOlder || undefined}>
                  {chat.loadingOlder && <span className="ds-btn__spin" aria-hidden="true" />}
                  {`پیام${ZW}های قدیمی${ZW}تر`}
                </button>
              )}

              {(chat.loading && chat.msgs.length === 0) && (
                <QuietLoader visible label="در حال بارگذاری گفتوگو" rows={3} />
              )}

              {chat.loadError && (
                <div className="ds-empty" role="alert">
                  <div className="ds-empty__icon">
                    <Icon name="i-alert-circle" size={28} />
                  </div>
                  <p className="ds-empty__title">{chat.loadError.status === 404 ? `این گفت${ZW}وگو پیدا نشد` : `گفت${ZW}وگو بارگذاری نشد`}</p>
                  <p className="ds-empty__body">{chat.loadError.status === 404 ? `شاید حذف شده باشد.` : chat.loadError.message}</p>
                  <div className="ds-empty__action aic-row">
                    {chat.loadError.status !== 404 && (
                      <button type="button" className="ds-btn ds-btn--secondary" onClick={() => void chat.load(activeId)}>
                        <Icon name="i-refresh" size={18} />
                        تلاش دوباره
                      </button>
                    )}
                    <button type="button" className="ds-btn" onClick={() => navigate('/ai', { replace: true })}>
                      <Icon name="i-plus" size={18} />
                      {NEW_TITLE}
                    </button>
                  </div>
                </div>
              )}

              {empty && (
                <div className="aic-hero">
                  <span className="aic-hero__mark" aria-hidden="true">
                    <Icon name="logo-mark" size={30} />
                  </span>
                  <h2 className="aic-hero__title">امروز چی بخونیم؟</h2>
                  <p className="aic-hero__sub">
                    {`دستیار آموزشی تو برای علوم پایه و بالینی، فارماکولوژی، تفسیر آزمایش${ZW}ها و مرور پیش از امتحان.`}
                  </p>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'center', marginBottom: 14 }}>
                    <button type="button" className="ds-chip" onClick={() => setVoiceOpen(true)}>
                      <Icon name="i-headphones" size={14} />
                      <span>تماس صوتی زنده</span>
                    </button>
                    <button type="button" className="ds-chip" onClick={() => navigate('/ai/scribe')}>
                      <Icon name="i-file-text" size={14} />
                      <span>جزوه‌نویس هوشمند PDF</span>
                    </button>
                    {/* فاز ۵ — دکمهٔ جداگانهٔ عکسساز حذف شد: هوشیار خودش
                        نیت «عکس بساز» را در چت تشخیص میدهد. صفحهٔ /ai/image
                        برای گالری و لینکهای قدیمی زنده میماند. */}
                  </div>
                  {!blocked && !quotaOut && (
                    <div className="aic-starters" role="list" aria-label={`پیشنهادهای شروع`}>
                      {starters.map((s) => (
                        <button key={s.text} type="button" role="listitem" className="aic-starter" onClick={() => void send(s.text)}>
                          <span className="aic-starter__tag">
                            <Icon name={s.icon} size={15} />
                            {s.tag}
                          </span>
                          <span className="aic-starter__text">{s.text}</span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {chat.msgs.map((m) => (
                <ChatMessage
                  key={m.key}
                  msg={m}
                  isLast={m.key === lastAssistant}
                  busy={chat.streaming}
                  onRegenerate={(k) => void chat.regenerate(k)}
                  onReport={onReportMessage}
                />
              ))}
            </div>
          </div>

          {showJump && (
            <button
              type="button"
              className="aic-jump"
              onClick={() => {
                stickRef.current = true;
                toBottom(true);
              }}
              aria-label="رفتن به آخرین پیام"
            >
              <Icon name="i-arrow-down" size={20} />
            </button>
          )}

          <div className="aic-dock">
            {blocked ? (
              <div className="aic-banner aic-banner--danger" role="status">
                <Icon name="i-lock" size={18} />
                <span>{status?.disabled_message || (status?.banned ? `دسترسی تو به هوشیار مسدود شده است.` : `هوشیار موقتاً غیرفعال است.`)}</span>
              </div>
            ) : quotaOut ? (
              <div className="aic-banner" role="status">
                <Icon name="i-clock" size={18} />
                <span>
                  {`سهمیهٔ امروز تمام شد (${faNum(status!.used_today)} از ${faNum(status!.daily_limit)}). از نیمه${ZW}شب دوباره می${ZW}توانی بپرسی.`}
                </span>
              </div>
            ) : (
              <>
                {status?.active_reference && (status.active_reference.name || status.active_reference.filename) && (
                  <div className="aic-quota" role="status" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <span className="ds-badge ds-badge--accent">
                      سند مرجع فعال: {status.active_reference.name || status.active_reference.filename}
                    </span>
                    <button
                      type="button"
                      className="ds-btn ds-btn--ghost ds-btn--sm"
                      onClick={() => void clearRefDoc()}
                    >
                      حذف مرجع
                    </button>
                  </div>
                )}
                {lowQuota && (
                  <div className="aic-quota" role="status">
                    <span className="ds-badge ds-badge--warning">{`${faNum(status!.remaining!)} پرسش باقی${ZW}مانده امروز`}</span>
                  </div>
                )}
                {voiceOpen && (
                  <Suspense fallback={null}>
                    <LiveVoiceDock embedded onClose={() => setVoiceOpen(false)} />
                  </Suspense>
                )}
                <Composer
                  ref={composerRef}
                  streaming={chat.streaming}
                  maxChars={maxChars}
                  canAttach={canAttach}
                  draftId={activeId || 'new'}
                  onSend={send}
                  onStop={chat.stop}
                  onSendMedia={onSendMedia}
                  onVoice={() => setVoiceOpen((v) => !v)}
                  voiceActive={voiceOpen}
                />
              </>
            )}
            <p className="aic-disclaimer">{`هوشیار ممکن است اشتباه کند؛ برای تصمیم بالینی به منابع معتبر مراجعه کن.`}</p>
          </div>
        </section>
      </div>
    </div>
  );
}
