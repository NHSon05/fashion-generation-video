import { Fragment, useEffect, useLayoutEffect, useRef, type KeyboardEvent, type ReactNode } from "react";

export type MenuItem = { icon: ReactNode; text: string; disabled?: boolean; run: () => void };
export type MenuGroup = { name: string; items: MenuItem[] };

/** Right-click menu at a screen point. Arrow keys move, Enter picks, Esc or a press outside closes. */
export function Menu({ x, y, groups, close }: { x: number; y: number; groups: MenuGroup[]; close: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  const buttons = () => [...box.current!.querySelectorAll<HTMLButtonElement>("button:not(:disabled)")];
  useLayoutEffect(() => {
    const el = box.current!, before = document.activeElement as HTMLElement | null;
    // Near an edge the menu moves back inside the window.
    el.style.left = Math.max(8, Math.min(x, window.innerWidth - el.offsetWidth - 8)) + "px";
    el.style.top = Math.max(8, Math.min(y, window.innerHeight - el.offsetHeight - 8)) + "px";
    buttons()[0]?.focus({ preventScroll: true });
    return () => {
      if (!document.activeElement || document.activeElement === document.body) before?.focus({ preventScroll: true });
    };
  }, []);
  useEffect(() => {
    // Capture: the canvas stops these events before they bubble up.
    const outside = (e: Event) => !box.current?.contains(e.target as Node) && close();
    const kinds = ["pointerdown", "wheel", "focusin"];
    kinds.forEach((k) => document.addEventListener(k, outside, true));
    window.addEventListener("resize", close);
    return () => {
      kinds.forEach((k) => document.removeEventListener(k, outside, true));
      window.removeEventListener("resize", close);
    };
  });
  const onKeyDown = (e: KeyboardEvent) => {
    // The canvas has its own shortcuts, such as Delete for the selected card.
    e.stopPropagation();
    if (e.key === "Escape" || e.key === "Tab") {
      e.preventDefault();
      return close();
    }
    const all = buttons(), at = all.indexOf(document.activeElement as HTMLButtonElement);
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: -1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    all.at(to % all.length)?.focus();
  };
  return (
    <div ref={box} className="menu modes" role="menu" onKeyDown={onKeyDown} onContextMenu={(e) => e.preventDefault()}>
      {groups.filter((g) => g.items.length).map((g) => (
        <Fragment key={g.name}>
          <b role="presentation">{g.name}</b>
          {g.items.map((i) => (
            <button
              key={i.text}
              role="menuitem"
              disabled={i.disabled}
              onClick={() => {
                close();
                i.run();
              }}
            >
              {i.icon}
              <span>{i.text}</span>
            </button>
          ))}
        </Fragment>
      ))}
    </div>
  );
}
