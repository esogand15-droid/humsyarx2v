import type { IconName } from '../icons/sprite';

/* لایهٔ نمایش مقام و نشان - جدا از مدل اعطای XP (Backend prestige_event).
   هر رتبه به نام فارسی، آیکون SVG همان خانواده (sprite.tsx، ضخامت ۱٫۷)
   و یک رنگ وضعیت نگاشت میشود. هیچ ایموجیای در رابط کاربری نمیماند. */

export interface RankPresentation {
  readonly key: string;
  readonly name: string;
  readonly icon: IconName;    // نام آیکون در sprite
  readonly color: string;     // توکن وضعیت / رنگ برند
}

/** ده رتبهٔ PRESTIGE_RANKS (backend/database/prestige.py) به ترتیب آستانه. */
export const RANK_PRESENTATION: Readonly<Record<string, RankPresentation>> = {
  rookie:     { key: 'rookie',     name: 'تازهوارد',      icon: 'i-user',        color: 'var(--hym-role-neutral-solid)' },
  student:    { key: 'student',    name: 'دانشجوی کوشا',  icon: 'i-book-open',   color: 'var(--hym-role-success-solid)' },
  scholar:    { key: 'scholar',    name: 'پژوهنده',       icon: 'i-graduation',  color: 'var(--hym-brand-600)' },
  apprentice: { key: 'apprentice', name: 'کارآموز پزشکی', icon: 'i-stethoscope', color: 'var(--hym-role-info-solid)' },
  resident:   { key: 'resident',   name: 'رزیدنت',        icon: 'i-heart',       color: 'var(--hym-role-info-solid)' },
  elite:      { key: 'elite',      name: 'مدیک نخبه',     icon: 'i-star-filled', color: 'var(--hym-role-warning-solid)' },
  expert:     { key: 'expert',     name: 'متخصص بالینی',  icon: 'i-shield',      color: 'var(--hym-accent)' },
  master:     { key: 'master',     name: 'استاد پزشکی',   icon: 'i-award',       color: 'var(--hym-role-warning-solid)' },
  grand:      { key: 'grand',      name: 'استاد بزرگ',    icon: 'i-trophy',      color: 'var(--hym-role-warning-solid)' },
  legend:     { key: 'legend',     name: 'شفابخش افسانهای', icon: 'i-zap',       color: 'var(--hym-brand-600)' },
};

/** نشانهای تکاملی (BADGES_PROG) و تکگانه (BADGES_SINGLE). */
export const BADGE_ICON: Readonly<Record<string, IconName>> = {
  p_qmaster: 'i-target',
  p_flame: 'i-flame',
  p_exam: 'i-flask',
  p_streak: 'i-zap',
  p_helper: 'i-lifebuoy',
  s_first_exam: 'i-award',
  s_perfect: 'i-star-filled',
  s_night: 'i-moon',
  s_voice: 'i-mic',
  s_reader: 'i-book-open',
};

export function rankPresentation(key: string | undefined | null): RankPresentation {
  return (key && RANK_PRESENTATION[key]) || RANK_PRESENTATION.rookie;
}

export function badgeIcon(key: string | undefined | null): IconName {
  return (key && BADGE_ICON[key]) || 'i-award';
}

/** ترتیب رتبهها مطابق PRESTIGE_RANKS (شمارهٔ tier از ۱). */
export const RANK_ORDER: readonly string[] = [
  'rookie', 'student', 'scholar', 'apprentice', 'resident',
  'elite', 'expert', 'master', 'grand', 'legend',
];

export function rankByTier(tier: number | undefined | null): RankPresentation {
  const i = Math.max(1, Math.min(RANK_ORDER.length, Number(tier) || 1)) - 1;
  return rankPresentation(RANK_ORDER[i]);
}
