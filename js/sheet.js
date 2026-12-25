/*
  sheet.js: on phones the panel sits at the bottom of the screen. Dragging it down (by the handle, the tabs, or
  anywhere on it once it's scrolled to the top) slides it away for a full-screen map, leaving just the handle;
  dragging or tapping the handle brings it back. On wide screens none of this applies (the handle is hidden).
*/
{
  const panel = document.querySelector('.panel'),
    handle = document.getElementById('sheetHandle'),
    phone = matchMedia('(max-width: 720px)');
  let closed = false,
    drag = null; // { x, y, t: touch start; moving: null until its direction is known; pos: current offset in px }

  const travel = () => panel.offsetHeight - handle.offsetHeight; // how far down "closed" is

  function setClosed(c) {
    closed = c;
    panel.style.transform = panel.style.transition = ''; // back to the stylesheet, which animates to the new place
    panel.classList.toggle('closed', c);
    handle.setAttribute('aria-expanded', String(!c));
    handle.setAttribute('aria-label', c ? 'Show the menu' : 'Hide the menu');
    if (c) panel.scrollTop = 0;
    // hidden controls can't be reached by keyboard or screen reader
    for (const el of panel.children) if (el !== handle) el.inert = c && phone.matches;
  }

  panel.addEventListener(
    'touchstart',
    (e) => {
      drag = null;
      if (!phone.matches || e.touches.length > 1 || e.target.closest('input')) return;
      const t = e.touches[0];
      drag = { x: t.clientX, y: t.clientY, t: e.timeStamp, bar: !!e.target.closest('#sheetHandle, .views'), pos: 0 };
    },
    { passive: true }
  );

  panel.addEventListener(
    'touchmove',
    (e) => {
      if (!drag) return;
      const dx = e.touches[0].clientX - drag.x,
        dy = e.touches[0].clientY - drag.y;
      if (!drag.moving) {
        if (!dx && !dy) return;
        // on the panel's body, only a downward pull from the very top moves the panel; anything else scrolls it
        const ours = Math.abs(dy) > Math.abs(dx) && (drag.bar || (dy > 0 && panel.scrollTop <= 0));
        if (!ours) return void (drag = null);
        drag.moving = true;
        panel.style.transition = 'none';
      }
      if (e.cancelable) e.preventDefault();
      drag.pos = Math.max(0, Math.min(travel(), (closed ? travel() : 0) + dy));
      drag.dy = dy;
      drag.end = e.timeStamp;
      panel.style.transform = `translateY(${drag.pos}px)`;
    },
    { passive: false }
  );

  const release = () => {
    if (drag && drag.moving) {
      const flick = Math.abs(drag.dy) / Math.max(1, drag.end - drag.t) > 0.4 && Math.abs(drag.dy) > 24;
      setClosed(flick ? drag.dy > 0 : drag.pos > travel() / 2);
    }
    drag = null;
  };
  panel.addEventListener('touchend', release);
  panel.addEventListener('touchcancel', release);
  handle.addEventListener('click', () => setClosed(!closed));
  phone.addEventListener('change', () => setClosed(false)); // e.g. the phone was turned sideways
}
