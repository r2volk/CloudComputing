import { useCallback, useEffect, useRef, useState } from 'react';
import { LoginScreen } from '@/components/login/LoginScreen';
import { useToast } from '@/context/ToastContext';
import { useAuth } from '@/hooks/useAuth';
import type { LoginCredentials } from '@/hooks/useAuth';
import { parsePrivateSection, usePathname } from '@/hooks/usePathname';
import { apiRequest, isAbortError } from '@/lib/api';
import { resolveDashboardRoute } from '@/lib/authRouting';
import { asegurarEstadosInventario } from '@/lib/inventoryStates';
import {
  categoryPayload,
  inventoryFromApi,
  inventoryPayload,
} from '@/lib/operationsApi';
import type { InventoryStateApi, PaginatedApi } from '@/lib/operationsApi';
import { ClientDashboardPage, parseClientSection } from '@/pages/ClientDashboardPage';
import { CreateAccountPage } from '@/pages/CreateAccountPage';
import {
  EnterpriseDashboardPage,
  parseEnterpriseSection,
} from '@/pages/EnterpriseDashboardPage';
import { valorUbicacion } from '@/pages/InventarioPage';
import type { UbicacionFiltro } from '@/pages/InventarioPage';
import { LandingPage } from '@/pages/LandingPage';
import { OwnerDashboardPage } from '@/pages/OwnerDashboardPage';
import { PricingPage } from '@/pages/PricingPage';
import { ProductPage } from '@/pages/ProductPage';
import { SupportContactPage } from '@/pages/SupportContactPage';
import type {
  DashboardResumen,
  InventarioCategoria,
  InventarioRegistro,
} from '@/types';

/** Filas de inventario mostradas por página. */
const INVENTORY_PAGE_SIZE = 10;

interface InventoryLocationCount {
  ubicacion: string;
  total: number;
  disponibles: number;
}

export default function App() {
  const { isAuthenticated, session, authenticate, logout, updateSession } = useAuth();
  const { pathname, search, navigate } = usePathname();
  const { notify } = useToast();

  const routeSection = parsePrivateSection(pathname);
  const isLandingRoute = pathname === '/';
  const isProductRoute = pathname === '/producto';
  const isPricingRoute = pathname === '/planes';
  const isSupportRoute =
    pathname === '/soporte' ||
    pathname === '/contacto' ||
    pathname === '/faq' ||
    pathname === '/preguntas';
  const isLoginRoute = pathname === '/login';
  const isRegisterRoute = pathname === '/crear-cuenta' || pathname === '/register';
  const isPrivateRoute =
    pathname === '/app' ||
    pathname.startsWith('/app/') ||
    pathname === '/admin' ||
    pathname.startsWith('/admin/') ||
    pathname === '/empresa' ||
    pathname.startsWith('/empresa/') ||
    pathname === '/saas' ||
    pathname === '/almacenes' ||
    pathname === '/trabajadores' ||
    pathname === '/suscripcion' ||
    routeSection !== null;

  const [inventoryState, setInventoryState] = useState<string>('all');
  const [inventario, setInventario] = useState<InventarioRegistro[]>([]);
  const [estadosInventario, setEstadosInventario] = useState<string[]>([]);
  const [inventarioCategorias, setInventarioCategorias] = useState<InventarioCategoria[]>([]);
  const [dashboard, setDashboard] = useState<DashboardResumen | null>(null);
  const [inventoryCategory, setInventoryCategory] = useState<InventarioCategoria['id'] | 'all'>('all');
  const [inventoryPage, setInventoryPage] = useState(1);
  const [inventoryLocation, setInventoryLocation] = useState<UbicacionFiltro>('all');
  const [inventoryPages, setInventoryPages] = useState(1);
  const [inventoryTotal, setInventoryTotal] = useState(0);
  const [inventoryLocationCounts, setInventoryLocationCounts] = useState<InventoryLocationCount[]>([]);

  const inventoryFiltersRef = useRef({
    page: inventoryPage,
    category: inventoryCategory,
    location: inventoryLocation,
    state: inventoryState,
  });
  inventoryFiltersRef.current = {
    page: inventoryPage,
    category: inventoryCategory,
    location: inventoryLocation,
    state: inventoryState,
  };
  const dashboardLoadedRef = useRef(false);
  const requestEpochRef = useRef(0);
  const sessionScopeKey = isAuthenticated
    ? `${session.owner ? 'owner' : session.companyId || 'tenant'}:${session.id}`
    : 'anonymous';
  const prevSessionScopeRef = useRef(sessionScopeKey);

  const resetTenantOperationalState = useCallback(() => {
    requestEpochRef.current += 1;
    dashboardLoadedRef.current = false;
    inventoryFiltersRef.current = {
      page: 1,
      category: 'all',
      location: 'all',
      state: 'all',
    };
    setInventoryState('all');
    setInventario([]);
    setEstadosInventario([]);
    setInventarioCategorias([]);
    setDashboard(null);
    setInventoryCategory('all');
    setInventoryPage(1);
    setInventoryLocation('all');
    setInventoryPages(1);
    setInventoryTotal(0);
    setInventoryLocationCounts([]);
  }, []);

  const refreshInventory = useCallback(async (
    page = inventoryFiltersRef.current.page,
    categoryId = inventoryFiltersRef.current.category,
    location = inventoryFiltersRef.current.location,
    state = inventoryFiltersRef.current.state,
  ) => {
    const epoch = requestEpochRef.current;
    const categoryQuery = categoryId === 'all' ? '' : `&category_id=${encodeURIComponent(categoryId)}`;
    const locationQuery = location === 'all'
      ? ''
      : `&ubicacion=${encodeURIComponent(valorUbicacion(location))}`;
    const stateQuery = state === 'all'
      ? ''
      : state.startsWith('custom:')
        ? `&estado=${encodeURIComponent(state.slice('custom:'.length))}`
        : `&filtro=${encodeURIComponent(state)}`;
    const [assets, categories, states, locationCounts] = await Promise.all([
      apiRequest<PaginatedApi<InventarioRegistro>>(
        `/inventario?page=${page}&page_size=${INVENTORY_PAGE_SIZE}${categoryQuery}${locationQuery}${stateQuery}`,
      ),
      apiRequest<InventarioCategoria[]>('/inventario/categorias'),
      apiRequest<InventoryStateApi[]>('/inventario/estados'),
      apiRequest<InventoryLocationCount[]>(
        `/inventario/resumen-ubicaciones?${`${categoryQuery}${stateQuery}`.replace(/^&/, '')}`,
      ),
    ]);
    if (epoch !== requestEpochRef.current) return;
    setInventario(assets.items.map(inventoryFromApi));
    setInventoryLocationCounts(locationCounts);
    setInventoryPage(assets.page);
    setInventoryPages(assets.pages);
    setInventoryTotal(assets.total);
    setInventarioCategorias(categories.filter((category) => category.id.startsWith('custom-')));
    setEstadosInventario(asegurarEstadosInventario(states.map((state) => state.nombre)).filter((state) => state !== 'Taller'));
  }, []);

  const refreshDashboard = useCallback(async () => {
    const epoch = requestEpochRef.current;
    const nextDashboard = await apiRequest<DashboardResumen>('/dashboard');
    if (epoch !== requestEpochRef.current) return;
    dashboardLoadedRef.current = true;
    setDashboard(nextDashboard);
  }, []);

  const runBackgroundTask = useCallback((promise: Promise<unknown>, fallbackMessage: string) => {
    void promise.catch((error) => {
      if (isAbortError(error)) return;
      notify(error instanceof Error ? error.message : fallbackMessage);
    });
  }, [notify]);

  const isEnterpriseRoute = pathname === '/empresa' || pathname.startsWith('/empresa/');

  useEffect(() => {
    if (isPrivateRoute && !isAuthenticated) {
      navigate('/login', { replace: true });
      return;
    }
    if (isAuthenticated && isPrivateRoute && !session.owner && session.planId) {
      if (session.planId === 'enterprise' && !isEnterpriseRoute) {
        navigate('/empresa', { replace: true });
        return;
      }
      if (session.planId !== 'enterprise' && isEnterpriseRoute) {
        navigate('/app', { replace: true });
        return;
      }
    }
    if (
      !isLandingRoute &&
      !isProductRoute &&
      !isPricingRoute &&
      !isSupportRoute &&
      !isLoginRoute &&
      !isRegisterRoute &&
      !isPrivateRoute
    ) {
      navigate('/', { replace: true });
    }
  }, [
    isAuthenticated,
    isEnterpriseRoute,
    isLandingRoute,
    isLoginRoute,
    isPricingRoute,
    isPrivateRoute,
    isProductRoute,
    isRegisterRoute,
    isSupportRoute,
    navigate,
    session.owner,
    session.planId,
  ]);

  const sessionModulesKey = session.modulos.join(',');

  useEffect(() => {
    if (prevSessionScopeRef.current !== sessionScopeKey) {
      prevSessionScopeRef.current = sessionScopeKey;
      resetTenantOperationalState();
    }
  }, [resetTenantOperationalState, sessionScopeKey]);

  useEffect(() => {
    if (!isAuthenticated || !isPrivateRoute || session.owner || !sessionModulesKey) return;
    const tasks: Promise<unknown>[] = [];
    const sessionModules = sessionModulesKey.split(',');
    const isAdmin = session.rol === 'Administrador' || session.superAdmin;
    if (isEnterpriseRoute) {
      const entSection = parseEnterpriseSection(pathname);
      const canDash = isAdmin || sessionModules.includes('dashboard');
      const canInv = isAdmin || sessionModules.includes('inventario') || sessionModules.includes('reportes');
      if (
        canDash &&
        (entSection === 'ejecutivo' ||
          entSection === 'almacenes' ||
          entSection === 'reportes' ||
          entSection === 'analitica' ||
          entSection === 'alertas' ||
          entSection === 'suscripcion' ||
          !dashboardLoadedRef.current)
      ) {
        tasks.push(refreshDashboard());
      }
      if (canInv && (entSection === 'inventario' || entSection === 'almacenes')) {
        tasks.push(refreshInventory(1, 'all', 'all', 'all'));
      }
    } else {
      const clientSection = parseClientSection(pathname);
      const canDash = isAdmin || sessionModules.includes('dashboard');
      const canInv = isAdmin || sessionModules.includes('inventario') || sessionModules.includes('reportes');
      if (
        canDash &&
        (clientSection === 'dashboard' ||
          clientSection === 'almacenes' ||
          clientSection === 'reportes' ||
          clientSection === 'suscripcion' ||
          !dashboardLoadedRef.current)
      ) {
        tasks.push(refreshDashboard());
      }
      if (canInv && (clientSection === 'inventario' || clientSection === 'almacenes')) {
        tasks.push(refreshInventory());
      }
    }
    if (tasks.length === 0) return;
    const effectEpoch = requestEpochRef.current;
    void Promise.allSettled(tasks).then((results) => {
      if (effectEpoch !== requestEpochRef.current) return;
      const failed = results.find(
        (result) => result.status === 'rejected' && !isAbortError(result.reason),
      );
      if (failed?.status === 'rejected') {
        notify(failed.reason instanceof Error ? failed.reason.message : 'No se pudieron cargar los datos operativos.');
      }
    });
  }, [
    isAuthenticated,
    isEnterpriseRoute,
    isPrivateRoute,
    notify,
    pathname,
    refreshDashboard,
    refreshInventory,
    session.owner,
    session.rol,
    session.superAdmin,
    sessionModulesKey,
    sessionScopeKey,
  ]);

  const handleAuthenticate = async (credentials: LoginCredentials) => {
    resetTenantOperationalState();
    const result = await authenticate(credentials);
    if (result.ok && result.user) {
      navigate(resolveDashboardRoute(result.user), { replace: true });
    }
    return result;
  };

  const handleContinueSession = () => {
    navigate(resolveDashboardRoute(session));
  };

  const handleSwitchAccount = () => {
    resetTenantOperationalState();
    logout();
  };

  const handleLogout = () => {
    resetTenantOperationalState();
    logout();
    navigate('/', { replace: true });
  };

  const persistInventoryPhoto = async (registro: InventarioRegistro): Promise<InventarioRegistro> => {
    if (!registro.foto?.startsWith('data:')) return registro;
    const blob = await (await fetch(registro.foto)).blob();
    const form = new FormData();
    form.append('file', new File([blob], `${registro.sku}.webp`, { type: blob.type || 'image/webp' }));
    const uploaded = await apiRequest<{ url: string }>('/inventario/fotos', { method: 'POST', body: form });
    return { ...registro, foto: uploaded.url };
  };

  const agregarRegistroInventario = async (registro: InventarioRegistro) => {
    try {
      registro = await persistInventoryPhoto(registro);
      const saved = await apiRequest<InventarioRegistro>('/inventario', {
        method: 'POST',
        body: JSON.stringify(inventoryPayload(registro, true)),
      });
      await Promise.all([
        refreshInventory().catch(() => undefined),
        refreshDashboard().catch(() => undefined),
      ]);
      notify(`Producto ${saved.sku} agregado al inventario.`);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo agregar el producto.');
      await refreshInventory().catch(() => undefined);
      throw error;
    }
  };

  const actualizarRegistroInventario = async (registro: InventarioRegistro) => {
    try {
      registro = await persistInventoryPhoto(registro);
      const saved = await apiRequest<InventarioRegistro>(`/inventario/${registro.id}`, {
        method: 'PUT',
        body: JSON.stringify(inventoryPayload(registro)),
      });
      setInventario((current) => current.map((item) => item.id === saved.id ? inventoryFromApi(saved) : item));
      await refreshDashboard().catch(() => undefined);
      notify(`Producto ${saved.sku} actualizado.`);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo actualizar el producto.');
      await refreshInventory().catch(() => undefined);
      throw error;
    }
  };

  const eliminarRegistroInventario = async (registro: InventarioRegistro) => {
    try {
      await apiRequest<void>(`/inventario/${registro.id}`, { method: 'DELETE' });
      await Promise.all([
        refreshInventory().catch(() => undefined),
        refreshDashboard().catch(() => undefined),
      ]);
      notify(`Producto ${registro.sku} eliminado.`);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo eliminar el producto.');
    }
  };

  const agregarCategoriaInventario = async (categoria: InventarioCategoria) => {
    try {
      const saved = await apiRequest<InventarioCategoria>('/inventario/categorias', {
        method: 'POST',
        body: JSON.stringify(categoryPayload(categoria)),
      });
      setInventarioCategorias((current) => [...current, saved]);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo crear la categoría.');
      await refreshInventory().catch(() => undefined);
    }
  };

  const eliminarCategoriaInventario = async (categoriaId: InventarioCategoria['id']) => {
    try {
      await apiRequest<void>(`/inventario/categorias/${encodeURIComponent(categoriaId)}`, { method: 'DELETE' });
      setInventarioCategorias((current) => current.filter((item) => item.id !== categoriaId));
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo eliminar la categoría.');
    }
  };

  const agregarEstadoInventario = async (estado: string) => {
    try {
      await apiRequest('/inventario/estados', { method: 'POST', body: JSON.stringify({ nombre: estado }) });
      await refreshInventory();
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo crear el estado.');
    }
  };

  const renombrarEstadoInventario = async (anterior: string, nuevo: string) => {
    try {
      await apiRequest(`/inventario/estados/${encodeURIComponent(anterior)}`, {
        method: 'PATCH',
        body: JSON.stringify({ nombre: nuevo }),
      });
      await refreshInventory();
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo renombrar el estado.');
    }
  };

  const eliminarEstadoInventario = async (estado: string) => {
    try {
      await apiRequest<void>(`/inventario/estados/${encodeURIComponent(estado)}`, { method: 'DELETE' });
      await refreshInventory();
    } catch (error) {
      notify(error instanceof Error ? error.message : 'No se pudo eliminar el estado.');
    }
  };

  if (isLandingRoute) {
    return <LandingPage isAuthenticated={isAuthenticated} onNavigate={navigate} />;
  }

  if (isProductRoute) {
    return <ProductPage isAuthenticated={isAuthenticated} onNavigate={navigate} />;
  }

  if (isPricingRoute) {
    return <PricingPage isAuthenticated={isAuthenticated} onNavigate={navigate} />;
  }

  if (isSupportRoute) {
    return <SupportContactPage isAuthenticated={isAuthenticated} onNavigate={navigate} />;
  }

  if (isRegisterRoute) {
    return (
      <CreateAccountPage
        search={search}
        isAuthenticated={isAuthenticated}
        session={session}
        onAuthenticate={handleAuthenticate}
        onNavigate={navigate}
      />
    );
  }

  if (isLoginRoute) {
    return (
      <LoginScreen
        isAuthenticated={isAuthenticated}
        session={session}
        onAuthenticate={handleAuthenticate}
        onContinueSession={handleContinueSession}
        onSwitchAccount={handleSwitchAccount}
        onGoHome={() => navigate('/')}
        onGoRegister={() => navigate('/crear-cuenta')}
      />
    );
  }

  if (!isPrivateRoute || !isAuthenticated) {
    return null;
  }

  if (session.owner) {
    return (
      <OwnerDashboardPage
        key={sessionScopeKey}
        session={session}
        pathname={pathname}
        onNavigate={navigate}
        onLogout={handleLogout}
        onSessionUpdated={updateSession}
      />
    );
  }

  if (!isEnterpriseRoute) {
    return (
      <ClientDashboardPage
        key={sessionScopeKey}
        session={session}
        pathname={pathname}
        search={search}
        onNavigate={navigate}
        onLogout={handleLogout}
        onSessionUpdated={updateSession}
        onRefreshDashboard={() => runBackgroundTask(refreshDashboard(), 'No se pudo actualizar el resumen.')}
        resumen={dashboard}
        estadoActivo={inventoryState}
        onEstadoChange={(state) => {
          setInventoryState(state);
          setInventoryPage(1);
          runBackgroundTask(
            refreshInventory(1, inventoryCategory, inventoryLocation, state),
            'No se pudo filtrar el inventario.',
          );
        }}
        registrosInventario={inventario}
        conteoUbicaciones={inventoryLocationCounts}
        categoriaActiva={inventoryCategory}
        ubicacionActiva={inventoryLocation}
        pagina={inventoryPage}
        paginas={inventoryPages}
        totalRegistros={inventoryTotal}
        onCategoriaChange={(categoryId) => {
          setInventoryCategory(categoryId);
          setInventoryPage(1);
          runBackgroundTask(
            refreshInventory(1, categoryId, inventoryLocation, inventoryState),
            'No se pudo filtrar por categoría.',
          );
        }}
        onUbicacionChange={(location) => {
          setInventoryLocation(location);
          setInventoryPage(1);
          runBackgroundTask(
            refreshInventory(1, inventoryCategory, location, inventoryState),
            'No se pudo filtrar por ubicación.',
          );
        }}
        onPaginaChange={(page) =>
          runBackgroundTask(
            refreshInventory(page, inventoryCategory, inventoryLocation, inventoryState),
            'No se pudo cargar la página solicitada.',
          )
        }
        onRefreshInventory={() =>
          runBackgroundTask(
            refreshInventory(inventoryPage, inventoryCategory, inventoryLocation, inventoryState),
            'No se pudo actualizar el inventario.',
          )
        }
        estadosInventario={estadosInventario}
        categoriasPersonalizadas={inventarioCategorias}
        onAgregarCategoria={(categoria) => void agregarCategoriaInventario(categoria)}
        onEliminarCategoria={(categoriaId) => void eliminarCategoriaInventario(categoriaId)}
        onAgregarEstado={(estado) => void agregarEstadoInventario(estado)}
        onRenombrarEstado={(anterior, nuevo) => void renombrarEstadoInventario(anterior, nuevo)}
        onEliminarEstado={(estado) => void eliminarEstadoInventario(estado)}
        onAgregarRegistro={agregarRegistroInventario}
        onActualizarRegistro={actualizarRegistroInventario}
        onEliminarRegistro={(registro) => void eliminarRegistroInventario(registro)}
      />
    );
  }

  return (
    <EnterpriseDashboardPage
      key={sessionScopeKey}
      session={session}
      pathname={pathname}
      search={search}
      onNavigate={navigate}
      onLogout={handleLogout}
      onSessionUpdated={updateSession}
      onRefreshDashboard={() => runBackgroundTask(refreshDashboard(), 'No se pudo actualizar el resumen.')}
      resumen={dashboard}
      estadoActivo={inventoryState}
      onEstadoChange={(state) => {
        setInventoryState(state);
        setInventoryPage(1);
        runBackgroundTask(
          refreshInventory(1, inventoryCategory, inventoryLocation, state),
          'No se pudo filtrar el inventario.',
        );
      }}
      registrosInventario={inventario}
      conteoUbicaciones={inventoryLocationCounts}
      categoriaActiva={inventoryCategory}
      ubicacionActiva={inventoryLocation}
      pagina={inventoryPage}
      paginas={inventoryPages}
      totalRegistros={inventoryTotal}
      onCategoriaChange={(categoryId) => {
        setInventoryCategory(categoryId);
        setInventoryPage(1);
        runBackgroundTask(
          refreshInventory(1, categoryId, inventoryLocation, inventoryState),
          'No se pudo filtrar por categoría.',
        );
      }}
      onUbicacionChange={(location) => {
        setInventoryLocation(location);
        setInventoryPage(1);
        runBackgroundTask(
          refreshInventory(1, inventoryCategory, location, inventoryState),
          'No se pudo filtrar por ubicación.',
        );
      }}
      onPaginaChange={(page) =>
        runBackgroundTask(
          refreshInventory(page, inventoryCategory, inventoryLocation, inventoryState),
          'No se pudo cargar la página solicitada.',
        )
      }
      onRefreshInventory={() =>
        runBackgroundTask(
          refreshInventory(inventoryPage, inventoryCategory, inventoryLocation, inventoryState),
          'No se pudo actualizar el inventario.',
        )
      }
      estadosInventario={estadosInventario}
      categoriasPersonalizadas={inventarioCategorias}
      onAgregarCategoria={(categoria) => void agregarCategoriaInventario(categoria)}
      onEliminarCategoria={(categoriaId) => void eliminarCategoriaInventario(categoriaId)}
      onAgregarEstado={(estado) => void agregarEstadoInventario(estado)}
      onRenombrarEstado={(anterior, nuevo) => void renombrarEstadoInventario(anterior, nuevo)}
      onEliminarEstado={(estado) => void eliminarEstadoInventario(estado)}
      onAgregarRegistro={agregarRegistroInventario}
      onActualizarRegistro={actualizarRegistroInventario}
      onEliminarRegistro={(registro) => void eliminarRegistroInventario(registro)}
    />
  );
}
