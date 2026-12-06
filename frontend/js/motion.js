/* ============================================================
   motion.js — "Hyper-Kinetic Precision" Interactive Motion Engine
   Neural Constellation Canvas, Spring 3D Tilt, Magnetic CTAs,
   Scroll/Route Beam, Sliding Tabs, Kinetic Text & Celebrations
   ============================================================ */

(function () {
  'use strict';

  const prefersReducedMotion = () =>
    typeof window !== 'undefined' &&
    window.matchMedia &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const SPOTLIGHT_SELECTOR =
    '.card, .stat-card, .feature-card, .badge-card.unlocked, .gauge-card, .hero-mascot-card, .quick-action-card, .subject-card, .note-card, .timer-container, .flashcard-wrapper';

  const TILT_SELECTOR =
    '.hero-mascot-card, .quick-action-card, .feature-card, .badge-card.unlocked, .mascot-card, .subject-card, [data-tilt]';

  const MAGNETIC_SELECTOR =
    '.btn-primary, .btn-primary-custom, .btn-circle-lg, .btn-submit-gaming, .btn-ghost-gaming';

  const RIPPLE_SELECTOR =
    '.btn, .btn-primary-custom, .btn-secondary-custom, .btn-circle-lg, .btn-submit-gaming, .btn-ghost-gaming, .rating-btn, .mode-pill';

  const REVEAL_SELECTOR =
    '.hero-bar, .stat-card, .feature-card, .gauge-card, .badge-card, .leader-row, .quick-action-card, .subject-card, .note-card, .card';

  let revealObserver = null;
  let domMutationObserver = null;
  let initialized = false;

  /* ── 1. Interactive Neural Constellation Canvas ── */
  function initNeuralBackground() {
    if (prefersReducedMotion() || !document.body) return;
    if (document.getElementById('neuralBgCanvas')) return;

    const canvas = document.createElement('canvas');
    canvas.id = 'neuralBgCanvas';
    canvas.setAttribute('aria-hidden', 'true');
    document.body.prepend(canvas);

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let width = 0;
    let height = 0;
    let dpr = 1;
    let nodes = [];
    let rafId = null;
    const pointer = { x: -9999, y: -9999, active: false };

    function getThemePalette() {
      const isLight =
        document.documentElement.getAttribute('data-theme') === 'light';
      return isLight
        ? {
            node: 'rgba(37, 99, 235, 0.42)',
            nodeCore: 'rgba(59, 130, 246, 0.72)',
            lineRgb: '37, 99, 235',
            pointerRgb: '56, 189, 248',
            maxLineAlpha: 0.16,
          }
        : {
            node: 'rgba(96, 165, 250, 0.55)',
            nodeCore: 'rgba(56, 189, 248, 0.85)',
            lineRgb: '59, 130, 246',
            pointerRgb: '56, 189, 248',
            maxLineAlpha: 0.22,
          };
    }

    let palette = getThemePalette();

    function resize() {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const targetCount = Math.max(22, Math.min(48, Math.floor((width * height) / 28000)));
      if (nodes.length === 0 || Math.abs(nodes.length - targetCount) > 6) {
        nodes = Array.from({ length: targetCount }, () => ({
          x: Math.random() * width,
          y: Math.random() * height,
          vx: (Math.random() - 0.5) * 0.42,
          vy: (Math.random() - 0.5) * 0.42,
          r: 1.4 + Math.random() * 1.9,
          phase: Math.random() * Math.PI * 2,
        }));
      }
    }

    function step() {
      ctx.clearRect(0, 0, width, height);

      const linkDist = 145;
      const pointerDist = 175;

      for (let i = 0; i < nodes.length; i++) {
        const n = nodes[i];
        n.phase += 0.02;
        n.x += n.vx;
        n.y += n.vy;

        if (n.x < -20) n.x = width + 20;
        else if (n.x > width + 20) n.x = -20;
        if (n.y < -20) n.y = height + 20;
        else if (n.y > height + 20) n.y = -20;

        // Subtle cursor attraction/swirl
        if (pointer.active) {
          const dx = pointer.x - n.x;
          const dy = pointer.y - n.y;
          const distSq = dx * dx + dy * dy;
          if (distSq < pointerDist * pointerDist && distSq > 9) {
            const dist = Math.sqrt(distSq);
            const alpha = (1 - dist / pointerDist) * 0.34;
            ctx.beginPath();
            ctx.moveTo(n.x, n.y);
            ctx.lineTo(pointer.x, pointer.y);
            ctx.strokeStyle = `rgba(${palette.pointerRgb}, ${alpha.toFixed(3)})`;
            ctx.lineWidth = 1;
            ctx.stroke();

            // Gentle drift toward pointer ring
            const force = (1 - dist / pointerDist) * 0.018;
            n.x += (dx / dist) * force * 6;
            n.y += (dy / dist) * force * 6;
          }
        }

        // Synapse links between nearby nodes
        for (let j = i + 1; j < nodes.length; j++) {
          const m = nodes[j];
          const dx = n.x - m.x;
          const dy = n.y - m.y;
          const distSq = dx * dx + dy * dy;
          if (distSq < linkDist * linkDist) {
            const dist = Math.sqrt(distSq);
            const alpha = (1 - dist / linkDist) * palette.maxLineAlpha;
            ctx.beginPath();
            ctx.moveTo(n.x, n.y);
            ctx.lineTo(m.x, m.y);
            ctx.strokeStyle = `rgba(${palette.lineRgb}, ${alpha.toFixed(3)})`;
            ctx.lineWidth = 0.9;
            ctx.stroke();
          }
        }

        // Draw pulsing node
        const pulse = 0.72 + Math.sin(n.phase) * 0.28;
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r * pulse, 0, Math.PI * 2);
        ctx.fillStyle = n.r > 2.5 ? palette.nodeCore : palette.node;
        ctx.fill();
      }

      rafId = requestAnimationFrame(step);
    }

    resize();
    rafId = requestAnimationFrame(step);

    window.addEventListener('resize', resize, { passive: true });
    window.addEventListener('themechange', () => {
      palette = getThemePalette();
    });
    window.addEventListener(
      'pointermove',
      (e) => {
        pointer.x = e.clientX;
        pointer.y = e.clientY;
        pointer.active = true;
      },
      { passive: true }
    );
    window.addEventListener('pointerleave', () => {
      pointer.active = false;
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden && rafId) {
        cancelAnimationFrame(rafId);
        rafId = null;
      } else if (!document.hidden && !rafId) {
        rafId = requestAnimationFrame(step);
      }
    });
  }

  /* ── 2. Top Scroll Progress & Route Transition Beam ── */
  function initScrollAndRouteBeam() {
    if (prefersReducedMotion() || !document.body) return;
    if (document.getElementById('motionScrollBeam')) return;

    const beam = document.createElement('div');
    beam.id = 'motionScrollBeam';
    beam.className = 'motion-scroll-beam';
    document.body.appendChild(beam);

    let scrollTicking = false;
    function updateScrollBeam() {
      scrollTicking = false;
      if (beam.classList.contains('is-routing')) return;
      const doc = document.documentElement;
      const maxScroll = Math.max(0, doc.scrollHeight - window.innerHeight);
      if (maxScroll <= 20) {
        beam.classList.remove('is-visible');
        return;
      }
      const ratio = Math.min(1, Math.max(0, window.scrollY / maxScroll));
      beam.style.transform = `scaleX(${ratio.toFixed(4)})`;
      beam.classList.toggle('is-visible', ratio > 0.01);
    }

    window.addEventListener(
      'scroll',
      () => {
        if (!scrollTicking) {
          scrollTicking = true;
          requestAnimationFrame(updateScrollBeam);
        }
      },
      { passive: true }
    );

    // Sweep beam when navigating between HTML pages
    document.addEventListener('click', (e) => {
      const link = e.target.closest('a[href]');
      if (!link) return;
      const href = link.getAttribute('href') || '';
      if (
        href &&
        !href.startsWith('#') &&
        !href.startsWith('javascript:') &&
        !link.hasAttribute('download') &&
        link.target !== '_blank'
      ) {
        beam.classList.add('is-routing');
      }
    });
  }

  function startRouteBeam() {
    const beam = document.getElementById('motionScrollBeam');
    if (beam) beam.classList.add('is-routing');
  }

  /* ── 3. Pointer Spotlight Coordinates ── */
  function initSpotlightTracker() {
    document.addEventListener(
      'pointermove',
      (e) => {
        if (prefersReducedMotion()) return;
        const card = e.target.closest(SPOTLIGHT_SELECTOR);
        if (!card || card.closest('#activeTestView')) return;
        const rect = card.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;
        card.style.setProperty('--mx', `${x.toFixed(1)}px`);
        card.style.setProperty('--my', `${y.toFixed(1)}px`);
      },
      { passive: true }
    );
  }

  /* ── 4. Spring-Lerped 3D Perspective Tilt Cards ── */
  function bindTiltElement(el) {
    if (!el || el.dataset.tiltBound || el.closest('#activeTestView')) return;
    el.dataset.tiltBound = 'true';

    let targetRx = 0;
    let targetRy = 0;
    let currentRx = 0;
    let currentRy = 0;
    let hovering = false;
    let rafId = null;

    const maxDeg = el.classList.contains('hero-mascot-card') ? 7.5 : 5;

    function animate() {
      currentRx += (targetRx - currentRx) * 0.18;
      currentRy += (targetRy - currentRy) * 0.18;

      if (!hovering && Math.abs(currentRx) < 0.04 && Math.abs(currentRy) < 0.04) {
        el.style.transform = '';
        rafId = null;
        return;
      }

      const lift = hovering ? -4 : 0;
      el.style.transform = `perspective(950px) rotateX(${currentRx.toFixed(2)}deg) rotateY(${currentRy.toFixed(2)}deg) translateY(${lift}px)`;
      rafId = requestAnimationFrame(animate);
    }

    el.addEventListener('pointermove', (e) => {
      if (prefersReducedMotion()) return;
      const rect = el.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const px = (e.clientX - rect.left) / rect.width - 0.5;
      const py = (e.clientY - rect.top) / rect.height - 0.5;
      targetRx = -py * maxDeg * 2;
      targetRy = px * maxDeg * 2;
      hovering = true;
      if (!rafId) rafId = requestAnimationFrame(animate);
    });

    el.addEventListener('pointerleave', () => {
      hovering = false;
      targetRx = 0;
      targetRy = 0;
      if (!rafId) rafId = requestAnimationFrame(animate);
    });
  }

  function initTiltCards(root = document) {
    if (prefersReducedMotion() || !root.querySelectorAll) return;
    root.querySelectorAll(TILT_SELECTOR).forEach(bindTiltElement);
  }

  /* ── 5. Magnetic Primary CTA Pull ── */
  function bindMagneticButton(btn) {
    if (!btn || btn.dataset.magneticBound || btn.closest('#activeTestView')) return;
    btn.dataset.magneticBound = 'true';

    btn.addEventListener('pointermove', (e) => {
      if (prefersReducedMotion() || btn.disabled) return;
      const rect = btn.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const dx = ((e.clientX - rect.left) / rect.width - 0.5) * 9;
      const dy = ((e.clientY - rect.top) / rect.height - 0.5) * 6;
      btn.style.transform = `translate(${dx.toFixed(1)}px, ${(dy - 1.5).toFixed(1)}px)`;
    });

    btn.addEventListener('pointerleave', () => {
      btn.style.transform = '';
    });
  }

  function initMagneticButtons(root = document) {
    if (prefersReducedMotion() || !root.querySelectorAll) return;
    root.querySelectorAll(MAGNETIC_SELECTOR).forEach(bindMagneticButton);
  }

  /* ── 6. Tactile Micro-Ripple on Interactive Buttons ── */
  function initRipples() {
    document.addEventListener('pointerdown', (e) => {
      if (prefersReducedMotion()) return;
      const btn = e.target.closest(RIPPLE_SELECTOR);
      if (!btn || btn.disabled) return;

      const rect = btn.getBoundingClientRect();
      const size = Math.max(rect.width, rect.height);
      const ripple = document.createElement('span');
      ripple.className = 'motion-ripple';
      ripple.style.width = ripple.style.height = `${size}px`;
      ripple.style.left = `${e.clientX - rect.left - size / 2}px`;
      ripple.style.top = `${e.clientY - rect.top - size / 2}px`;

      btn.appendChild(ripple);
      ripple.addEventListener('animationend', () => ripple.remove(), { once: true });
    });
  }

  /* ── 7. Micro-Sparkle Particle Burst on Element (Check-offs, Milestones) ── */
  function burstSparks(elOrRect, count = 12) {
    if (prefersReducedMotion()) return;
    const rect =
      elOrRect && typeof elOrRect.getBoundingClientRect === 'function'
        ? elOrRect.getBoundingClientRect()
        : elOrRect;
    if (!rect) return;

    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const colors = ['#38BDF8', '#60A5FA', '#34D399', '#93C5FD', '#FBBF24'];

    for (let i = 0; i < count; i++) {
      const spark = document.createElement('span');
      spark.className = 'motion-spark';
      const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.4;
      const dist = 22 + Math.random() * 28;
      spark.style.left = `${cx}px`;
      spark.style.top = `${cy}px`;
      spark.style.background = colors[i % colors.length];
      spark.style.boxShadow = `0 0 8px ${colors[i % colors.length]}`;
      spark.style.setProperty('--tx', `${(Math.cos(angle) * dist).toFixed(1)}px`);
      spark.style.setProperty('--ty', `${(Math.sin(angle) * dist).toFixed(1)}px`);
      document.body.appendChild(spark);
      spark.addEventListener('animationend', () => spark.remove(), { once: true });
    }
  }

  /* ── 8. Sliding Animated Tab Indicator ── */
  function initSlidingTabs(root = document) {
    if (prefersReducedMotion() || !root.querySelectorAll) return;

    root.querySelectorAll('.nav-tabs-custom, .tab-bar').forEach((bar) => {
      if (bar.dataset.slidingTabBound) return;
      bar.dataset.slidingTabBound = 'true';

      const indicator = document.createElement('span');
      indicator.className = 'motion-tab-indicator';
      bar.appendChild(indicator);

      const moveIndicator = () => {
        const active = bar.querySelector('.tab-btn.active');
        if (!active) {
          indicator.style.width = '0px';
          return;
        }
        indicator.style.left = `${active.offsetLeft}px`;
        indicator.style.width = `${active.offsetWidth}px`;
      };

      // Hide CSS static ::after underline if sliding indicator is active
      bar.classList.add('has-motion-indicator');
      requestAnimationFrame(moveIndicator);
      window.addEventListener('resize', moveIndicator, { passive: true });
      bar.addEventListener('click', () => requestAnimationFrame(moveIndicator));
    });
  }

  /* ── 9. Kinetic Word-by-Word Headline Reveal ── */
  function initKineticText(root = document) {
    if (prefersReducedMotion() || !root.querySelectorAll) return;

    root.querySelectorAll('[data-kinetic]').forEach((el) => {
      if (el.dataset.kineticBound) return;
      el.dataset.kineticBound = 'true';

      let idx = 0;
      const walkAndWrap = (node) => {
        if (node.nodeType === 3) {
          const text = node.nodeValue;
          if (!text || !text.trim()) return;
          const frag = document.createDocumentFragment();
          text.split(/(\s+)/).forEach((part) => {
            if (!part) return;
            if (/^\s+$/.test(part)) {
              frag.appendChild(document.createTextNode(part));
            } else {
              const span = document.createElement('span');
              span.className = 'kinetic-word';
              span.style.setProperty('--word-idx', idx++);
              span.textContent = part;
              frag.appendChild(span);
            }
          });
          node.parentNode.replaceChild(frag, node);
        } else if (node.nodeType === 1) {
          // Keep gradient-clipped spans intact as a single kinetic unit so background-clip:text stays visible
          if (node.classList && (node.classList.contains('hero-gradient-text') || node.hasAttribute('data-kinetic-unit'))) {
            node.classList.add('kinetic-word');
            node.style.setProperty('--word-idx', idx++);
            return;
          }
          Array.from(node.childNodes).forEach(walkAndWrap);
        }
      };

      walkAndWrap(el);
    });
  }

  /* ── 10. Staggered Entrance Choreography (Viewport + Dynamic API Content) ── */
  function revealElement(el, staggerIdx) {
    if (!el || el.dataset.motionRevealed) return;
    if (el.closest('#activeTestView')) return;

    el.dataset.motionRevealed = 'true';
    if (prefersReducedMotion()) return;

    el.style.setProperty('--stagger', Math.min(staggerIdx, 12));
    el.classList.remove('motion-reveal-pending');
    el.classList.add('motion-reveal-in');
  }

  function scanAndObserve(root = document) {
    if (prefersReducedMotion()) return;
    if (!revealObserver) {
      let batchCounter = 0;
      let resetTimer = null;

      revealObserver = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              revealElement(entry.target, batchCounter++);
              revealObserver.unobserve(entry.target);
              clearTimeout(resetTimer);
              resetTimer = setTimeout(() => {
                batchCounter = 0;
              }, 160);
            }
          });
        },
        { threshold: 0.05, rootMargin: '0px 0px -16px 0px' }
      );
    }

    const targets = root.querySelectorAll
      ? root.querySelectorAll(REVEAL_SELECTOR)
      : [];

    targets.forEach((el) => {
      if (el.dataset.motionRevealed || el.closest('#activeTestView')) return;
      revealObserver.observe(el);
    });
  }

  function initMutationWatcher() {
    if (prefersReducedMotion() || !document.body) return;
    domMutationObserver = new MutationObserver((mutations) => {
      for (const m of mutations) {
        m.addedNodes.forEach((node) => {
          if (node.nodeType !== 1) return;
          if (node.matches && node.matches(REVEAL_SELECTOR)) {
            scanAndObserve(node.parentElement || document);
          } else if (node.querySelector && node.querySelector(REVEAL_SELECTOR)) {
            scanAndObserve(node);
          }

          if (node.matches && node.matches(TILT_SELECTOR)) {
            bindTiltElement(node);
          } else if (node.querySelectorAll) {
            node.querySelectorAll(TILT_SELECTOR).forEach(bindTiltElement);
          }

          if (node.matches && node.matches(MAGNETIC_SELECTOR)) {
            bindMagneticButton(node);
          } else if (node.querySelectorAll) {
            node.querySelectorAll(MAGNETIC_SELECTOR).forEach(bindMagneticButton);
          }
        });
      }
    });

    domMutationObserver.observe(document.body, {
      childList: true,
      subtree: true,
    });
  }

  /* ── 11. Smooth Telemetry Count-Up ── */
  function countUp(elOrId, targetValue, options = {}) {
    const el =
      typeof elOrId === 'string' ? document.getElementById(elOrId) : elOrId;
    if (!el) return;

    const {
      prefix = '',
      suffix = '',
      duration = 780,
      decimals = 0,
    } = options;

    const target = Number(targetValue);
    if (!Number.isFinite(target) || prefersReducedMotion()) {
      el.textContent = `${prefix}${Number.isFinite(target) ? target.toFixed(decimals) : targetValue}${suffix}`;
      return;
    }

    const startVal = 0;
    const startTime = performance.now();

    function frame(now) {
      const elapsed = now - startTime;
      const t = Math.min(1, elapsed / duration);
      const eased = 1 - Math.pow(1 - t, 4);
      const current = startVal + (target - startVal) * eased;
      el.textContent = `${prefix}${current.toFixed(decimals)}${suffix}`;

      if (t < 1) {
        requestAnimationFrame(frame);
      } else {
        el.textContent = `${prefix}${target.toFixed(decimals)}${suffix}`;
      }
    }

    requestAnimationFrame(frame);
  }

  /* ── 12. High-Craft Celebration Particle Burst ── */
  function burstConfetti(options = {}) {
    if (prefersReducedMotion()) return;

    const {
      particleCount = 72,
      originY = 0.5,
      colors = ['#3B82F6', '#38BDF8', '#60A5FA', '#818CF8', '#34D399', '#FBBF24'],
    } = options;

    const canvas = document.createElement('canvas');
    canvas.style.cssText =
      'position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:99999;';
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    document.body.appendChild(canvas);

    const ctx = canvas.getContext('2d');
    const originX = canvas.width * 0.5;
    const startY = canvas.height * originY;

    const particles = Array.from({ length: particleCount }, (_, idx) => {
      const angle = -Math.PI / 2 + (Math.random() - 0.5) * 2.1;
      const speed = 5.5 + Math.random() * 10.5;
      return {
        x: originX + (Math.random() - 0.5) * 70,
        y: startY,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 2.5,
        w: 6 + Math.random() * 5,
        h: 4 + Math.random() * 4,
        isCircle: idx % 4 === 0,
        rot: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 0.28,
        color: colors[Math.floor(Math.random() * colors.length)],
        alpha: 1,
      };
    });

    const start = performance.now();
    const maxDuration = 1950;

    function tick(now) {
      const elapsed = now - start;
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      let alive = false;
      for (const p of particles) {
        p.x += p.vx;
        p.y += p.vy;
        p.vy += 0.23;
        p.vx *= 0.988;
        p.rot += p.vRot;
        p.alpha = Math.max(0, 1 - Math.pow(elapsed / maxDuration, 1.3));

        if (p.alpha > 0.01 && p.y < canvas.height + 24) {
          alive = true;
          ctx.save();
          ctx.globalAlpha = p.alpha;
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rot);
          ctx.fillStyle = p.color;
          if (p.isCircle) {
            ctx.beginPath();
            ctx.arc(0, 0, p.w * 0.45, 0, Math.PI * 2);
            ctx.fill();
          } else {
            ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
          }
          ctx.restore();
        }
      }

      if (alive && elapsed < maxDuration) {
        requestAnimationFrame(tick);
      } else {
        canvas.remove();
      }
    }

    requestAnimationFrame(tick);
  }

  /* ── Init Lifecycle ── */
  function init() {
    if (initialized) return;
    initialized = true;

    initNeuralBackground();
    initScrollAndRouteBeam();
    initSpotlightTracker();
    initRipples();
    initTiltCards(document);
    initMagneticButtons(document);
    initSlidingTabs(document);
    initKineticText(document);
    scanAndObserve(document);
    initMutationWatcher();
  }

  window.MotionEngine = {
    init,
    scanAndObserve,
    countUp,
    burstConfetti,
    burstSparks,
    initTiltCards,
    initMagneticButtons,
    initSlidingTabs,
    initKineticText,
    startRouteBeam,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
