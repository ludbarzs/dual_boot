(() => {
  // Hide TikTok's left vertical navigation ribbon & reclaim its blank space for the video
  function hideLeftRibbon() {
    // 1. Hide any left-edge sidebar or spacer column (fixed, sticky, or flex/grid sibling)
    const candidates = document.querySelectorAll("aside, nav, div");
    for (const el of candidates) {
      if (el.dataset.brainrotHidden) continue;
      if (el.querySelector("video")) continue;
      const style = getComputedStyle(el);
      if (style.display === "none") continue;
      const r = el.getBoundingClientRect();
      if (r.left <= 10 && r.width >= 40 && r.width <= 260 && r.height >= window.innerHeight * 0.5) {
        el.style.setProperty("display", "none", "important");
        el.style.setProperty("width", "0px", "important");
        el.style.setProperty("min-width", "0px", "important");
        el.style.setProperty("flex", "0 0 0px", "important");
        el.dataset.brainrotHidden = "1";
      }
    }

    // 2. Walk up from the active <video> to document.body and strip any left margin/padding/offset
    const video = document.querySelector("video");
    if (video) {
      let cur = video.parentElement;
      while (cur && cur !== document.documentElement) {
        const style = getComputedStyle(cur);
        const ml = parseFloat(style.marginLeft) || 0;
        const pl = parseFloat(style.paddingLeft) || 0;
        const left = parseFloat(style.left) || 0;
        if (ml >= 40 && ml <= 260) {
          cur.style.setProperty("margin-left", "0px", "important");
        }
        if (pl >= 40 && pl <= 260) {
          cur.style.setProperty("padding-left", "0px", "important");
        }
        if ((style.position === "fixed" || style.position === "absolute" || style.position === "relative") && left >= 40 && left <= 260) {
          cur.style.setProperty("left", "0px", "important");
        }
        // If a parent uses CSS grid with a sidebar column on the left, collapse it
        if (style.display === "grid" && style.gridTemplateColumns.includes(" ")) {
          const cols = style.gridTemplateColumns.split(" ");
          if (cols.length === 2 && parseFloat(cols[0]) >= 40 && parseFloat(cols[0]) <= 260) {
            cur.style.setProperty("grid-template-columns", "0px 1fr", "important");
          }
        }
        cur = cur.parentElement;
      }
    }
  }

  // Find and enable TikTok's native Auto Scroll toggle if it's currently off
  function clickNativeAutoScrollIfOff() {
    const nodes = document.querySelectorAll('[role="menuitem"], [role="switch"], button, li, div');
    for (const el of nodes) {
      if (el.children.length > 4) continue;
      const text = (el.textContent || "").trim().toLowerCase();
      if (text !== "auto scroll" && !text.startsWith("auto scroll")) continue;

      const sw =
        el.matches('[role="switch"], input[type="checkbox"]')
          ? el
          : el.querySelector('[role="switch"], input[type="checkbox"], button');

      if (sw) {
        const isOn =
          sw.getAttribute("aria-checked") === "true" ||
          sw.getAttribute("aria-pressed") === "true" ||
          sw.checked === true ||
          sw.dataset.state === "checked";
        if (!isOn) {
          sw.click();
        }
        return el;
      }

      const isOn =
        el.getAttribute("aria-checked") === "true" ||
        el.getAttribute("aria-pressed") === "true";
      if (!isOn) {
        el.click();
      }
      return el;
    }
    return null;
  }

  let hiddenPopup = null;
  document.addEventListener("contextmenu", (e) => {
    if (e.isTrusted && hiddenPopup) {
      hiddenPopup.style.removeProperty("display");
      hiddenPopup = null;
    }
  }, true);

  function dismissMenu(clickedEl) {
    // 1. Try standard dismiss events (PointerEvent + MouseEvent + Escape)
    const outside = document.body;
    outside.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, cancelable: true, clientX: 2, clientY: 2 }));
    outside.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, clientX: 2, clientY: 2 }));
    outside.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, cancelable: true, clientX: 2, clientY: 2 }));
    outside.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, cancelable: true, clientX: 2, clientY: 2 }));
    for (const target of [document, window]) {
      target.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", keyCode: 27, bubbles: true }));
    }

    // 2. If the popup container is still mounted & visible, walk up to the whole menu box and hide it
    setTimeout(() => {
      if (!clickedEl || !clickedEl.isConnected) return;
      let popup =
        clickedEl.closest('[role="menu"], [role="dialog"], [class*="ContextMenu"], [class*="Popover"], [class*="Popup"], ul') ||
        clickedEl.parentElement;
      // Walk up while parent is still a compact floating menu box (no <video>, width <= 350)
      while (popup && popup.parentElement && popup.parentElement !== document.body) {
        const p = popup.parentElement;
        if (p.querySelector("video")) break;
        const r = p.getBoundingClientRect();
        if (r.width > 0 && r.width <= 350 && r.height > 0 && r.height <= window.innerHeight * 0.8) {
          popup = p;
        } else {
          break;
        }
      }
      if (popup && popup !== document.body && !popup.querySelector("video")) {
        popup.style.setProperty("display", "none", "important");
        hiddenPopup = popup;
      }
    }, 150);
  }

  let nativeAutoScrollDone = false;
  let attempts = 0;

  function enableNativeAutoScroll() {
    if (nativeAutoScrollDone || attempts > 20) return;
    const video = document.querySelector("video");
    if (!video) return;
    attempts++;

    // 1. Check if the menu/toggle is already visible in the DOM
    const existing = clickNativeAutoScrollIfOff();
    if (existing) {
      nativeAutoScrollDone = true;
      setTimeout(() => dismissMenu(existing), 100);
      return;
    }

    // 2. Open TikTok's native right-click context menu on the video
    const r = video.getBoundingClientRect();
    if (r.width < 50 || r.height < 50) return;

    video.dispatchEvent(
      new MouseEvent("contextmenu", {
        bubbles: true,
        cancelable: true,
        view: window,
        clientX: Math.round(r.left + r.width / 2),
        clientY: Math.round(r.top + r.height / 2),
      })
    );

    setTimeout(() => {
      const clicked = clickNativeAutoScrollIfOff();
      if (clicked) {
        nativeAutoScrollDone = true;
        setTimeout(() => dismissMenu(clicked), 100);
      }
    }, 350);
  }

  setInterval(hideLeftRibbon, 1000);
  setTimeout(hideLeftRibbon, 500);

  const initTimer = setInterval(() => {
    enableNativeAutoScroll();
    if (nativeAutoScrollDone || attempts > 20) {
      clearInterval(initTimer);
    }
  }, 1000);
})();
