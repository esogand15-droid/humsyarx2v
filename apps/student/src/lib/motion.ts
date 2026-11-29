/* سیستم مشترک حرکت — یک منبع برای مدتزمان و easing.
   CSS همین مقادیر را از design/motion.css (متغیرهای --mo-*) میخواند؛ اینجا فقط
   برای زمانبندی unmount پس از انیمیشن خروج به کار میآید. کتابخانهٔ انیمیشن
   اضافه نشده: همهچیز با transform/opacity در CSS اجرا میشود و تنها کار JS
   نگهداشتن عنصر در DOM تا پایان خروج است. */

import { useEffect, useState } from 'react';

export const MOTION = {
  /** پاپاور و منوهای کوچک */
  popover: 200,
  /** شیت پایینی — ورود ۲۲۰ms طبق motion.css */
  sheet: 220,
  /** خروج سریعتر شیت — ۱۴۰ms طبق motion.css */
  sheetExit: 140,
} as const;

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

export type PresenceState = 'open' | 'closing';

/**
 * عنصر را بعد از `open=false` به اندازهٔ `exitMs` در DOM نگه میدارد تا انیمیشن
 * خروج (data-state="closing") اجرا شود. با reduced-motion بیدرنگ حذف میشود.
 */
export function usePresence(open: boolean, exitMs: number): { mounted: boolean; state: PresenceState } {
  const [mounted, setMounted] = useState(open);

  useEffect(() => {
    if (open) {
      setMounted(true);
      return;
    }
    if (!mounted) return;
    const ms = prefersReducedMotion() ? 0 : exitMs;
    const t = window.setTimeout(() => setMounted(false), ms);
    return () => window.clearTimeout(t);
  }, [open, mounted, exitMs]);

  return { mounted: mounted || open, state: open ? 'open' : 'closing' };
}

/**
 * کیبورد مجازی iOS/Android را به متغیر سراسری `--kb` میدهد (R2 A7).
 * طبق تجربهٔ R2، مقادیر زیر ۶۰px تغییر نوار ابزاراند و نادیده گرفته میشوند.
 * یکبار در App فراخوانی میشود؛ تمام کامپوزرها از همان متغیر تغذیه میشوند.
 */
export function useVirtualKeyboard(): void {
  useEffect(() => {
    const apply = () => {
      const vv = window.visualViewport;
      if (!vv) return;
      const inset = Math.max(0, window.innerHeight - vv.height - vv.offsetTop);
      document.documentElement.style.setProperty('--kb', `${inset < 60 ? 0 : Math.round(inset)}px`);
    };
    apply();
    const vv = window.visualViewport;
    window.addEventListener('resize', apply);
    vv?.addEventListener('resize', apply);
    vv?.addEventListener('scroll', apply);
    document.addEventListener('focusout', apply);
    return () => {
      window.removeEventListener('resize', apply);
      vv?.removeEventListener('resize', apply);
      vv?.removeEventListener('scroll', apply);
      document.removeEventListener('focusout', apply);
    };
  }, []);
}
