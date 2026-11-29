import { useCallback, useEffect, useState } from 'react';
import type { AdminSection } from '@/types';

export interface RouteLocation {
  pathname: string;
  search: string;
  hash: string;
}

export const PRIVATE_SECTIONS: AdminSection[] = [
  'dashboard',
  'inventario',
  'movimientos',
  'reportes',
  'configuracion',
];

function normalizePathname(pathname: string): string {
  if (pathname.length > 1 && pathname.endsWith('/')) {
    return pathname.slice(0, -1);
  }
  return pathname || '/';
}

function readWindowLocation(): RouteLocation {
  return {
    pathname: normalizePathname(window.location.pathname),
    search: window.location.search,
    hash: window.location.hash,
  };
}

export function parsePrivateSection(pathname: string): AdminSection | null {
  const normalized = normalizePathname(pathname);
  const direct = normalized.slice(1);
  if (PRIVATE_SECTIONS.includes(direct as AdminSection)) {
    return direct as AdminSection;
  }
  if (normalized.startsWith('/app/')) {
    const sub = normalized.slice('/app/'.length);
    if (PRIVATE_SECTIONS.includes(sub as AdminSection)) {
      return sub as AdminSection;
    }
  }
  return null;
}

function scrollToHash(hash: string) {
  const targetId = hash.replace(/^#/, '');
  if (!targetId) return;
  const target = document.getElementById(targetId);
  if (target) {
    target.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}

export function usePathname() {
  const [location, setLocation] = useState<RouteLocation>(readWindowLocation);

  useEffect(() => {
    const handlePopState = () => {
      setLocation(readWindowLocation());
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const navigate = useCallback((to: string, options?: { replace?: boolean }) => {
    const resolved = new URL(to, window.location.origin);
    const nextPathname = normalizePathname(resolved.pathname);
    const nextUrl = `${nextPathname}${resolved.search}${resolved.hash}`;
    const currentPathname = normalizePathname(window.location.pathname);

    if (options?.replace) {
      window.history.replaceState(null, '', nextUrl);
    } else {
      window.history.pushState(null, '', nextUrl);
    }

    setLocation({
      pathname: nextPathname,
      search: resolved.search,
      hash: resolved.hash,
    });

    if (resolved.hash) {
      if (nextPathname !== currentPathname) {
        window.setTimeout(() => scrollToHash(resolved.hash), 60);
      } else {
        scrollToHash(resolved.hash);
      }
    } else if (nextPathname !== currentPathname) {
      window.scrollTo({ top: 0, behavior: 'auto' });
    }
  }, []);

  return {
    pathname: location.pathname,
    search: location.search,
    hash: location.hash,
    navigate,
  };
}
