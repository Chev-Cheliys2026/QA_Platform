"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef, useState } from "react";

type NavigationItem = { href: string; label: string; primary?: boolean; section?: string };

export function PlatformNavigation({ items, label, menu }: {
  items: NavigationItem[];
  label: string;
  menu: string;
}) {
  const path = usePathname();
  const [expanded, setExpanded] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const active = items.findLast(({ href, section = href }) =>
    path === section || (path?.startsWith(`${section}/`) ?? false));
  const renderItem = (item: NavigationItem) => (
    <Link key={item.href} href={item.href} onClick={() => setExpanded(false)}
      aria-current={item === active ? (item.href === path ? "page" : "location") : undefined}>
      {item.label}
    </Link>
  );

  return (
    <nav aria-label={label} className="platform-navigation" onKeyDown={(event) => {
      if (event.key === "Escape" && expanded) {
        event.preventDefault();
        setExpanded(false);
        toggle.current?.focus();
      }
    }}>
      {items.filter((item) => item.primary).map(renderItem)}
      <button type="button" ref={toggle} className="platform-menu-toggle"
        aria-expanded={expanded} aria-controls="platform-navigation-more"
        onClick={() => setExpanded(!expanded)}>
        {menu}
      </button>
      <div id="platform-navigation-more" className="platform-navigation-more" data-expanded={expanded}>
        {items.filter((item) => !item.primary).map(renderItem)}
      </div>
    </nav>
  );
}
