/**
 * منبع واحد ارتفاع کیبورد نرم (--kb) از visualViewport.
 *
 * پیش از این هر سطحی (چت، ریدر، پخشکننده) listener جداگانهٔ visualViewport
 * داشت و متغیر خود را میساخت (--aic-kb، keyboardLift, ...). این ماژول یکبار
 * در(main.tsx) نصب میشود و عدد کیبورد را بهصورت مشترک روی ریشهٔ سند مینویسد تا
 * تمام سطوح بتوانند از همان مقدار استفاده کنند. منطق positioning فعلی سطوح
 * دستنخورده میماند؛ فقط یک منبع مشترک و قابل خواندن 추가 میشود.
 */
export function installKeyboardInsets(): () => void {
  if (typeof window === 'undefined') return () => undefined;

  const root = document.documentElement;
  const update = () => {
    const vv = window.visualViewport;
    if (!vv) {
      root.style.setProperty('--kb', '0px');
      return;
    }
    // اختلاف ارتفاع پنجره و viewport همان فضای اشغالشده توسط کیبورد است.
    const keyboard = Math.max(0, Math.round(window.innerHeight - vv.height - vv.offsetTop));
    root.style.setProperty('--kb', `${keyboard}px`);
    root.classList.toggle('has-kb', keyboard > 60);
  };

  update();
  window.addEventListener('resize', update);
  window.visualViewport?.addEventListener('resize', update);
  window.visualViewport?.addEventListener('scroll', update);

  return () => {
    window.removeEventListener('resize', update);
    window.visualViewport?.removeEventListener('resize', update);
    window.visualViewport?.removeEventListener('scroll', update);
    root.style.removeProperty('--kb');
    root.classList.remove('has-kb');
  };
}
