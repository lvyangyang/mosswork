import { useI18n } from '@rspress/core/runtime';
import { IconArrowDown, SvgWrapper } from '@rspress/core/theme';
import { useEffect, useState } from 'react';

const SCROLL_THRESHOLD = 400;

export default function BackToTop() {
  const t = useI18n();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const updateVisibility = () => setVisible(window.scrollY >= SCROLL_THRESHOLD);
    updateVisibility();
    window.addEventListener('scroll', updateVisibility, { passive: true });
    return () => window.removeEventListener('scroll', updateVisibility);
  }, []);

  if (!visible) return null;

  const label = t('scrollToTopText');
  const scrollToTop = () => {
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({ top: 0, behavior: reducedMotion ? 'instant' : 'smooth' });
  };

  return (
    <button
      type="button"
      className="mosswork-back-to-top"
      aria-label={label}
      title={label}
      onClick={scrollToTop}
    >
      <span aria-hidden="true">
        <SvgWrapper icon={IconArrowDown} width="20" height="20" />
      </span>
    </button>
  );
}
