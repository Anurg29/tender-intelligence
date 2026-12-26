"use client";

import * as React from "react";
import { ChevronLeft, ChevronRight, MoreHorizontal } from "lucide-react";

interface IndicatorStyle {
  x: number;
  width: number;
  height: number;
  top: number;
  visible: boolean;
  animate: boolean;
}

function Pagination({ className = "", children, ...props }: React.ComponentProps<"nav">) {
  const navRef = React.useRef<HTMLElement | null>(null);
  const hasMountedRef = React.useRef(false);
  const [indicator, setIndicator] = React.useState<IndicatorStyle>({
    x: 0,
    width: 0,
    height: 0,
    top: 0,
    visible: false,
    animate: false,
  });

  const measure = React.useCallback((shouldAnimate: boolean) => {
    const nav = navRef.current;
    if (!nav) return;
    const active = nav.querySelector<HTMLElement>('[data-slot="pagination-link"][aria-current="page"]');
    if (!active) {
      setIndicator((prev) => (prev.visible ? { ...prev, visible: false } : prev));
      return;
    }
    const navRect = nav.getBoundingClientRect();
    const activeRect = active.getBoundingClientRect();
    setIndicator({
      x: activeRect.left - navRect.left,
      top: activeRect.top - navRect.top,
      width: activeRect.width,
      height: activeRect.height,
      visible: true,
      animate: shouldAnimate,
    });
  }, []);

  React.useLayoutEffect(() => {
    const shouldAnimate = hasMountedRef.current;
    hasMountedRef.current = true;
    measure(shouldAnimate);
  }, [children, measure]);

  React.useEffect(() => {
    const nav = navRef.current;
    if (!nav) return;
    const observer = new ResizeObserver(() => measure(false));
    observer.observe(nav);
    return () => observer.disconnect();
  }, [measure]);

  return (
    <nav
      ref={navRef}
      role="navigation"
      aria-label="pagination"
      data-slot="pagination"
      className={`relative isolate mx-auto flex w-full justify-center ${className}`}
      {...props}
    >
      {indicator.visible && (
        <span
          aria-hidden="true"
          data-slot="pagination-indicator"
          style={{
            position: "absolute",
            left: 0,
            top: indicator.top,
            width: indicator.width,
            height: indicator.height,
            transform: `translate3d(${indicator.x}px, 0, 0)`,
            borderRadius: 10,
            border: "1px solid #0a6e62",
            background: "#e6f4f0",
            boxShadow: "0 2px 8px rgba(10, 110, 98, 0.16)",
            pointerEvents: "none",
            zIndex: 1,
            transition: indicator.animate
              ? "transform 300ms cubic-bezier(0.22, 1, 0.36, 1), width 300ms cubic-bezier(0.22, 1, 0.36, 1)"
              : "none",
          }}
        />
      )}
      {children}
    </nav>
  );
}

function PaginationContent({ className = "", ...props }: React.ComponentProps<"ul">) {
  return (
    <ul
      data-slot="pagination-content"
      className={`relative z-10 flex flex-row items-center gap-1 list-none p-0 m-0 ${className}`}
      {...props}
    />
  );
}

function PaginationItem(props: React.ComponentProps<"li">) {
  return <li data-slot="pagination-item" {...props} />;
}

interface PaginationLinkProps extends React.ComponentProps<"a"> {
  isActive?: boolean;
  size?: "icon" | "default";
}

function PaginationLink({
  className = "",
  isActive,
  size = "icon",
  ...props
}: PaginationLinkProps) {
  const sizeCls = size === "default" ? "px-3 h-9" : "w-9 h-9";
  const activeCls = isActive
    ? "text-[#08695c] font-bold"
    : "text-[#334e54] hover:bg-[#edf5f3]";
  return (
    <a
      aria-current={isActive ? "page" : undefined}
      data-slot="pagination-link"
      data-active={isActive ? "true" : undefined}
      className={`relative z-10 inline-flex items-center justify-center gap-1.5 rounded-[10px] text-[13.5px] font-medium whitespace-nowrap transition-colors cursor-pointer select-none no-underline ${sizeCls} ${activeCls} ${className}`}
      {...props}
    />
  );
}

function PaginationPrevious({ className = "", ...props }: PaginationLinkProps) {
  return (
    <PaginationLink
      aria-label="Go to previous page"
      size="default"
      className={`pl-2 pr-3 ${className}`}
      {...props}
    >
      <ChevronLeft size={15} />
      <span className="hidden sm:inline">Previous</span>
    </PaginationLink>
  );
}

function PaginationNext({ className = "", ...props }: PaginationLinkProps) {
  return (
    <PaginationLink
      aria-label="Go to next page"
      size="default"
      className={`pl-3 pr-2 ${className}`}
      {...props}
    >
      <span className="hidden sm:inline">Next</span>
      <ChevronRight size={15} />
    </PaginationLink>
  );
}

function PaginationEllipsis({ className = "", ...props }: React.ComponentProps<"span">) {
  return (
    <span
      aria-hidden
      data-slot="pagination-ellipsis"
      className={`flex h-9 w-9 items-center justify-center text-[#5c7076] ${className}`}
      {...props}
    >
      <MoreHorizontal size={16} />
      <span className="sr-only">More pages</span>
    </span>
  );
}

export {
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
};
