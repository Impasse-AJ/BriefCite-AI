import React, { useCallback, useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { ApiError, api } from "./api";
import { CaseDetail, ResponseDialog } from "./CaseDetail";
import { CasesList } from "./CasesList";
import { Dashboard } from "./Dashboard";
import { Icon } from "./Icon";
import { Skeleton } from "./Skeleton";
import type { AttentionItem, Case, Client, Communication, Dashboard as DashboardData, Document, StageTemplate, Tracking, User } from "./types";
import "./style.css";

type Route = { page: "dashboard" } | { page: "cases" } | { page: "case"; reference: string };
type QuickResponse = { caseId: string; pending: Communication[] };

function routeFromPath(path: string): Route {
  if (path === "/expedientes" || path === "/expedientes/") return { page: "cases" };
  if (path.startsWith("/expedientes/")) {
    try { return { page: "case", reference: decodeURIComponent(path.slice("/expedientes/".length)) }; }
    catch { return { page: "case", reference: "" }; }
  }
  return { page: "dashboard" };
}

function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loginBusy, setLoginBusy] = useState(false);
  const [route, setRoute] = useState<Route>(() => routeFromPath(location.pathname));
  const [cases, setCases] = useState<Case[] | null>(null);
  const [clients, setClients] = useState<Client[]>([]);
  const [caseTracking, setCaseTracking] = useState<Record<string, Tracking>>({});
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [templates, setTemplates] = useState<StageTemplate[]>([]);
  const [client, setClient] = useState<Client | null>(null);
  const [documents, setDocuments] = useState<Document[] | null>(null);
  const [tracking, setTracking] = useState<Tracking | null>(null);
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState("");
  const [quickResponse, setQuickResponse] = useState<QuickResponse | null>(null);
  const [responseLoadingCaseId, setResponseLoadingCaseId] = useState<string | null>(null);

  const selected = useMemo(() => route.page === "case"
    ? cases?.find((item) => item.reference === route.reference) ?? null : null, [cases, route]);

  const unauthorized = useCallback(() => {
    setUser(null);
    setCases(null);
    setDashboard(null);
    setTracking(null);
    setQuickResponse(null);
    setClients([]);
    setCaseTracking({});
  }, []);

  useEffect(() => {
    const pop = () => setRoute(routeFromPath(location.pathname));
    window.addEventListener("popstate", pop);
    api<User>("/api/auth/me").then(setUser).catch(() => setUser(null));
    return () => window.removeEventListener("popstate", pop);
  }, []);

  useEffect(() => {
    if (!user) {
      setCases(null);
      setDashboard(null);
      return;
    }
    let active = true;
    setError("");
    Promise.all([
      api<Case[]>("/api/cases"),
      api<DashboardData>("/api/tracking/dashboard"),
      api<StageTemplate[]>("/api/tracking/stage-templates"),
      api<Client[]>("/api/clients"),
    ]).then(([loadedCases, loadedDashboard, loadedTemplates, loadedClients]) => {
      if (!active) return;
      setCases(loadedCases);
      setDashboard(loadedDashboard);
      setTemplates(loadedTemplates);
      setClients(loadedClients);
    }).catch((cause) => {
      if (!active) return;
      if (cause instanceof ApiError && cause.status === 401) unauthorized();
      else setError("No se pudo cargar la información del despacho.");
    });
    return () => { active = false; };
  }, [revision, unauthorized, user]);

  useEffect(() => {
    if (!user || !cases) return;
    let active = true;
    // The existing read API provides stages and next steps separately. Cache
    // accessible case metadata; a missing detail never hides a dashboard alert.
    Promise.all(cases.map(async (item) => {
      try { return [item.id, await api<Tracking>(`/api/cases/${item.id}/tracking`)] as const; }
      catch { return null; }
    })).then((items) => {
      if (active) setCaseTracking(Object.fromEntries(items.filter((item) => item !== null)));
    });
    return () => { active = false; };
  }, [cases, revision, user]);

  useEffect(() => {
    if (!selected) {
      setClient(null);
      setDocuments(null);
      setTracking(null);
      return;
    }
    let active = true;
    setClient(null);
    setDocuments(null);
    setTracking(null);
    setError("");
    Promise.all([
      api<Client>(`/api/clients/${selected.clientId}`),
      api<Document[]>(`/api/cases/${selected.id}/documents`),
      api<Tracking>(`/api/cases/${selected.id}/tracking`),
    ]).then(([loadedClient, loadedDocuments, loadedTracking]) => {
      if (!active) return;
      setClient(loadedClient);
      setDocuments(loadedDocuments);
      setTracking(loadedTracking);
    }).catch((cause) => {
      if (!active) return;
      if (cause instanceof ApiError && cause.status === 401) unauthorized();
      else setError("No se pudo cargar el detalle del expediente.");
    });
    return () => { active = false; };
  }, [revision, selected?.clientId, selected?.id, unauthorized]);

  useEffect(() => {
    if (!documents?.some((item) => item.status === "RECEIVED" || item.status === "PROCESSING")) return;
    const timer = window.setTimeout(() => setRevision((value) => value + 1), 3000);
    return () => window.clearTimeout(timer);
  }, [documents]);

  function navigate(path: string) {
    history.pushState({}, "", path);
    setRoute(routeFromPath(path));
    setError("");
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  function openCase(reference: string) {
    navigate(`/expedientes/${encodeURIComponent(reference)}`);
  }

  async function openQuickResponse(item: AttentionItem) {
    setResponseLoadingCaseId(item.caseId);
    setError("");
    try {
      const loaded = await api<Tracking>(`/api/cases/${item.caseId}/tracking`);
      const answered = new Set(loaded.responses
        .filter((response) => response.undoneAt === null)
        .flatMap((response) => response.communicationIds));
      const pending = loaded.communications.filter((communication) =>
        communication.direction === "INBOUND" && !answered.has(communication.id));
      if (pending.length === 0) {
        setError("Estas comunicaciones ya figuran como atendidas.");
        setRevision((value) => value + 1);
        return;
      }
      setQuickResponse({ caseId: item.caseId, pending });
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) unauthorized();
      else setError("No se pudieron cargar las comunicaciones pendientes.");
    } finally {
      setResponseLoadingCaseId(null);
    }
  }

  async function mutateQuickResponse(path: string, body?: unknown) {
    try {
      await api<void>(path, {
        method: "POST",
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      setRevision((value) => value + 1);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) unauthorized();
      throw cause;
    }
  }

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoginBusy(true);
    setError("");
    try {
      const session = await api<User>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setPassword("");
      setUser(session);
      navigate("/");
    } catch (cause) {
      setError(cause instanceof ApiError && cause.status === 401
        ? "El correo o la contraseña no son correctos." : "No se pudo iniciar sesión.");
    } finally {
      setLoginBusy(false);
    }
  }

  async function logout() {
    try {
      await api<void>("/api/auth/logout", { method: "POST" });
      unauthorized();
      navigate("/");
    } catch {
      setError("No se pudo cerrar la sesión.");
    }
  }

  if (user === undefined) return <main className="loading"><Skeleton label="Comprobando sesión…" /></main>;
  if (user === null) return <main className="login-page"><div className="login-card">
    <div className="login-brand" aria-label="BriefCite AI">BriefCite<span className="brand-dot" aria-hidden="true">·</span>AI</div>
    <h1>Acceso al despacho</h1>
    <p>Expedientes, seguimiento y resúmenes con sus fuentes.</p>
    <form onSubmit={login}>
      <label htmlFor="email">Correo electrónico</label>
      <input id="email" type="email" autoComplete="username" value={email}
        onChange={(event) => setEmail(event.target.value)} required />
      <label htmlFor="password">Contraseña</label>
      <input id="password" type="password" autoComplete="current-password" value={password}
        onChange={(event) => setPassword(event.target.value)} required />
      {error && <p className="error" role="alert" data-tone="alert"><Icon name="alert"/><span>{error} Revisa los datos y vuelve a intentarlo.</span></p>}
      <button type="submit" disabled={loginBusy}>{loginBusy ? "Entrando…" : "Entrar"}</button>
      {loginBusy && <Skeleton className="login-loading" rows={1} label="Iniciando sesión…"/>}
    </form>
  </div></main>;

  return <>
    <header className="app-header"><div className="header-inner">
      <a className="brand" href="/" onClick={(event) => { event.preventDefault(); navigate("/"); }}>
        <span>BriefCite<span className="brand-dot" aria-hidden="true">·</span>AI</span></a>
      <nav className="main-nav" aria-label="Navegación principal">
        <a href="/" className={route.page === "dashboard" ? "nav-active" : ""}
          aria-current={route.page === "dashboard" ? "page" : undefined}
          onClick={(event) => { event.preventDefault(); navigate("/"); }}>Panel</a>
        <a href="/expedientes" className={route.page !== "dashboard" ? "nav-active" : ""}
          aria-current={route.page !== "dashboard" ? "page" : undefined}
          onClick={(event) => { event.preventDefault(); navigate("/expedientes"); }}>Expedientes</a>
      </nav>
      <div className="header-actions">
        {user.appMode === "demo" && <span className="demo-label" aria-label="Demostración, datos ficticios">DEMO<span className="demo-long"> · Datos ficticios</span></span>}
        <span className="user-name">{user.name}</span>
        <button className="header-button" onClick={logout}>Salir</button>
      </div>
    </div></header>
    <main className={`content content-${route.page}`}>
      {route.page === "case" && <nav className="breadcrumbs" aria-label="Migas de pan">
        <a href="/expedientes" onClick={(event) => { event.preventDefault(); navigate("/expedientes"); }}>
          Expedientes</a><Icon name="chevron-right"/><span className="reference-tag">{route.reference}</span></nav>}
      {error && <p className="error global-error" role="alert" data-tone="alert"><Icon name="alert"/><span>{error} Vuelve a abrir esta pantalla para intentarlo de nuevo.</span></p>}
      {cases === null ? <div className="page-state"><Skeleton label="Cargando expedientes…" rows={5}/></div>
        : route.page === "dashboard"
          ? <Dashboard dashboard={dashboard} navigate={openCase} openCases={() => navigate("/expedientes")}
              registerResponse={openQuickResponse} responseLoadingCaseId={responseLoadingCaseId}
              trackingByCase={caseTracking} templates={templates} />
          : route.page === "cases"
            ? <CasesList cases={cases} clients={clients} trackingByCase={caseTracking}
                templates={templates} navigate={openCase} />
            : selected
              ? <CaseDetail caseItem={selected} client={client} documents={documents}
                tracking={tracking} templates={templates} user={user}
                onRefresh={() => setRevision((value) => value + 1)} onUnauthorized={unauthorized} />
              : <section className="panel not-found"><h1>Expediente no encontrado</h1>
                <p>No existe o no tienes acceso a él.</p>
                <button type="button" onClick={() => navigate("/expedientes")}>Volver a expedientes</button>
              </section>}
    </main>
    {quickResponse && <ResponseDialog key={quickResponse.caseId}
      caseId={quickResponse.caseId} pending={quickResponse.pending}
      mutate={mutateQuickResponse} close={() => setQuickResponse(null)} />}
  </>;
}

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
