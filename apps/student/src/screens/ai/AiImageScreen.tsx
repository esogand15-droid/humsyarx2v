import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AppBar, Toast } from '../../components';
import { DsBadge, DsButton, DsCard, DsChip } from '../../design/components';
import { Icon } from '../../icons/Icon';
import { ai } from '../../lib/ai';
import { faNum } from '../../lib/fa';
import './ai-studio.css';

const RATIOS = [
  { id: '1:1', label: '۱:۱ مربع' },
  { id: '4:3', label: '۴:۳ اسلاید' },
  { id: '3:4', label: '۳:۴ پرتره' },
  { id: '16:9', label: '۱۶:۹ عریض' },
  { id: '9:16', label: '۹:۱۶ استوری' },
  { id: '3:2', label: '۳:۲' },
  { id: '2:3', label: '۲:۳' },
  { id: '21:9', label: '۲۱:۹' },
  { id: '5:4', label: '۵:۴' },
  { id: '4:5', label: '۴:۵' },
] as const;

const PROMPT_SAMPLES = [
  'شماتیک تمیز نفرون کلیه با برچسب‌گذاری واضح بخش‌های قشری و مرکزی به سبک اطلس پزشکی',
  'ساختار سیناپس عصبی و انتقال‌دهنده‌های عصبی به صورت تصویر آموزشی با رنگ‌بندی شفاف',
  'نمودار شماتیک گردش خون کوچک و بزرگ قلب انسان با فلش‌های جهت جریان خون',
];

const MIN_LEN = 3;
const MAX_LEN = 1000;
/** سقف انتظار برای نتیجهٔ job — پل/Flow می‌توانند تا چند دقیقه طول بکشند */
const POLL_INTERVAL_MS = 2000;
const POLL_MAX_MS = 240_000;

interface ImageUsage {
  used_today: number;
  daily_limit: number;
  remaining: number | null;
  unlimited: boolean;
}

interface GalleryItem {
  job_id: string;
  status: string;
  prompt_original: string;
  has_file?: boolean;
  file_url?: string;
}

function getErrInfo(err: unknown): { message: string; locked: boolean } {
  const e = err as { status?: number; message?: string; data?: { code?: string; detail?: string } };
  const locked = e?.status === 402 || e?.data?.code === 'FEATURE_LOCKED';
  const detail = e?.data?.detail;
  const msg = (typeof detail === 'string' && detail.trim()) || e?.message || 'ساخت تصویر انجام نشد.';
  return { message: msg, locked };
}

export function AiImageScreen() {
  const nav = useNavigate();
  const [prompt, setPrompt] = useState('');
  const [ratio, setRatio] = useState('1:1');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [locked, setLocked] = useState(false);
  const [result, setResult] = useState<{ jobId: string; fileUrl: string; model?: string } | null>(null);
  const [usage, setUsage] = useState<ImageUsage | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [gallery, setGallery] = useState<GalleryItem[]>([]);
  const pollTimer = useRef<number | null>(null);
  const pollDeadline = useRef(0);

  useEffect(() => {
    if (!toast) return undefined;
    const t = window.setTimeout(() => setToast(null), 3200);
    return () => window.clearTimeout(t);
  }, [toast]);

  // پاک‌سازی تایمر polling هنگام خروج از صفحه
  useEffect(() => () => {
    if (pollTimer.current) window.clearTimeout(pollTimer.current);
  }, []);

  const loadGallery = useCallback(async () => {
    try {
      const res = await ai.listImageJobs(1, 8);
      setGallery((res.items || []).filter((it) => it.status === 'done' && it.has_file && it.file_url));
    } catch {
      // گالری حیاتی نیست — بی‌صدا رد می‌شود
    }
  }, []);

  useEffect(() => {
    void loadGallery();
  }, [loadGallery]);

  const trimmed = prompt.trim();
  const valid = trimmed.length >= MIN_LEN && trimmed.length <= MAX_LEN;

  const poll = useCallback((jobId: string) => {
    if (pollTimer.current) window.clearTimeout(pollTimer.current);
    pollTimer.current = window.setTimeout(async () => {
      try {
        const st = await ai.getImageJob(jobId);
        if (st.status === 'done') {
          setResult({ jobId, fileUrl: st.file_url || ai.imageJobFileUrl(jobId), model: st.model });
          setBusy(false);
          void loadGallery();
          setToast('تصویرت آماده شد!');
          return;
        }
        if (st.status === 'failed') {
          setError(st.error_message || 'ساخت تصویر انجام نشد.');
          setLocked(false);
          setBusy(false);
          return;
        }
        if (Date.now() > pollDeadline.current) {
          setError('ساخت تصویر بیش از حد طول کشید — کمی بعد از گالری چک کن.');
          setBusy(false);
          return;
        }
        poll(jobId);
      } catch (err) {
        // خطای گذرای شبکه در polling: تا سقف انتظار ادامه بده
        if (Date.now() > pollDeadline.current) {
          const info = getErrInfo(err);
          setError(info.message);
          setBusy(false);
          return;
        }
        poll(jobId);
      }
    }, POLL_INTERVAL_MS);
  }, [loadGallery]);

  async function generate() {
    if (!valid || busy) return;
    setBusy(true);
    setError('');
    setLocked(false);
    try {
      const res = await ai.generateImageJob(trimmed, ratio);
      if (res.usage) setUsage(res.usage);
      pollDeadline.current = Date.now() + POLL_MAX_MS;
      poll(res.job_id);
    } catch (err) {
      const info = getErrInfo(err);
      setError(info.message);
      setLocked(info.locked);
      setBusy(false);
    }
  }

  return (
    <div className="screen ais-page">
      <AppBar
        title="تصویرساز هوشیار"
        sub="تولید تصویر، شماتیک و دیاگرام با هوش مصنوعی"
        back
        onBack={() => nav('/ai')}
      />

      <DsCard className="ais-section">
        <div className="ais-head-row">
          <h2 className="ais-title">توصیف تصویر موردنظر</h2>
          {usage && (
            <DsBadge tone={usage.unlimited ? 'success' : 'accent'}>
              {usage.unlimited
                ? 'سهمیه تصویرساز: نامحدود'
                : `مصرف امروز: ${faNum(usage.used_today)} از ${faNum(usage.daily_limit)}`}
            </DsBadge>
          )}
        </div>

        <textarea
          className="ais-textarea"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          maxLength={MAX_LEN}
          placeholder="مثلاً: یک دیاگرام تمیز و آموزشی از لایه‌های پوست انسان به سبک اطلس پزشکی مدرن…"
        />

        <div className="ais-head-row">
          <span className="ais-sub">{faNum(trimmed.length)} / {faNum(MAX_LEN)} نویسه</span>
          {prompt && (
            <button type="button" className="btn btn--ghost btn--sm" onClick={() => setPrompt('')}>
              پاک کردن متن
            </button>
          )}
        </div>

        <div className="ais-section" style={{ gap: 8 }}>
          <span className="ais-sub">نمونه پرامپت‌ها:</span>
          <div className="ais-chips">
            {PROMPT_SAMPLES.map((sample) => (
              <DsChip key={sample} onClick={() => setPrompt(sample)}>
                {sample.slice(0, 38)}…
              </DsChip>
            ))}
          </div>
        </div>

        <div className="ais-section" style={{ gap: 8 }}>
          <span className="ais-sub">نسبت ابعاد تصویر:</span>
          <div className="ais-chips">
            {RATIOS.map((r) => (
              <DsChip key={r.id} selected={ratio === r.id} onClick={() => setRatio(r.id)}>
                {r.label}
              </DsChip>
            ))}
          </div>
        </div>

        <div className="ais-actions">
          <DsButton variant="primary" disabled={!valid || busy} onClick={generate}>
            <Icon name="i-palette" />
            {busy ? 'در حال ساخت تصویر…' : 'ساخت تصویر'}
          </DsButton>
          <DsButton variant="ghost" onClick={() => nav('/ai')}>
            بازگشت به گفت‌وگو
          </DsButton>
        </div>
      </DsCard>

      {error && (
        <DsCard level="raised" className="ais-section">
          <p className="ais-title" style={{ color: 'var(--danger)' }}>
            {locked ? 'این قابلیت نیازمند اشتراک ویژه است' : 'خطا در تولید تصویر'}
          </p>
          <p className="ais-sub">{error}</p>
          {locked && (
            <div>
              <Link className="btn btn--primary btn--sm" to="/subscription">
                مشاهده و فعال‌سازی اشتراک
              </Link>
            </div>
          )}
        </DsCard>
      )}

      {busy && !result && (
        <DsCard level="sunken" className="ais-section" style={{ textAlign: 'center' }}>
          <p className="ais-title">هوشیار در حال طراحی تصویر شماست…</p>
          <p className="ais-sub">معمولاً ۱۰ تا ۶۰ ثانیه طول می‌کشد؛ می‌توانی منتظر بمونی.</p>
        </DsCard>
      )}

      {result && (
        <DsCard level="raised" className="ais-section">
          <div className="ais-head-row">
            <h3 className="ais-title">تصویر آماده شد</h3>
            {result.model && <DsBadge tone="neutral">{result.model}</DsBadge>}
          </div>

          <div className="ais-img-wrap">
            <img src={result.fileUrl} alt={trimmed || 'تصویر ساخته‌شده هوشیار'} />
          </div>
          <p className="ais-sub" style={{ textAlign: 'center' }}>
            ⚠️ تصویر تولیدشده با هوش مصنوعی است؛ برای مرجع علمی استفاده نشود.
          </p>

          <div className="ais-actions">
            <a
              className="btn btn--primary"
              href={result.fileUrl}
              download={`hoshyar-${result.jobId}.jpg`}
              onClick={() => setToast('دانلود تصویر آغاز شد.')}
            >
              <Icon name="i-download" />
              دانلود تصویر
            </a>
            <DsButton variant="secondary" disabled={busy || !valid} onClick={generate}>
              ساخت دوباره
            </DsButton>
          </div>
        </DsCard>
      )}

      {gallery.length > 0 && (
        <DsCard level="sunken" className="ais-section">
          <div className="ais-head-row">
            <h3 className="ais-title">تصویرهای قبلی تو</h3>
            <span className="ais-sub num">{faNum(gallery.length)}</span>
          </div>
          <div className="ais-gallery">
            {gallery.map((g) => (
              <button
                key={g.job_id}
                type="button"
                className="ais-gallery__item"
                title={g.prompt_original}
                onClick={() => {
                  setResult({ jobId: g.job_id, fileUrl: g.file_url || ai.imageJobFileUrl(g.job_id) });
                  window.scrollTo({ top: 0, behavior: 'smooth' });
                }}
              >
                <img src={g.file_url || ai.imageJobFileUrl(g.job_id)} alt={g.prompt_original.slice(0, 40)} loading="lazy" />
              </button>
            ))}
          </div>
        </DsCard>
      )}

      <Toast message={toast} />
    </div>
  );
}
