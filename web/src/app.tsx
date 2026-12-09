import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ListenButton } from "./voice";
import { createRoot } from "react-dom/client";
import { AssistantRuntimeProvider, useAuiState, useExternalStoreRuntime, type ThreadMessageLike } from "@assistant-ui/react";
import { MarkdownTextPrimitive } from "@assistant-ui/react-markdown";
import { PendingActivity } from "./activity_view";
import { post, roleLabels, sourceBody, type Proposal, type Source, type User, type Work } from "./api";
import { Brand } from "./brand";
import { AtsDocument, AtsExcerpt } from "./ats-document";
import { Home, RevisionBadge } from "./home";
import { Thread } from "./components/assistant-ui/thread";
import { OperationChecklist, OperationComments } from "./operation";
import { ProposalCard, SourceLinks, type OpenSource } from "./proposal-card";
import { remarkTables } from "./remark-tables";
import { StateTag, VerificationResult } from "./verification";
import "./style.css";

const NoPart = () => null;
function TextPart() {
  return <MarkdownTextPrimitive
    remarkPlugins={[remarkTables]}
    skipHtml
    components={{ a: ({ children }) => <span>{children}</span>, img: () => null }}
  />;
}

function MessageExtras({ code, work, role, onSave, onNavigate, onOpenSource }: {
  code: string;
  work?: Work;
  role: User["role"];
  onSave: (revision?: number, step?: string) => void;
  onNavigate: (target: string) => void;
  onOpenSource: OpenSource;
}) {
  const proposal = useAuiState((s) => s.message.metadata?.custom?.proposal) as Proposal | undefined;
  const target = useAuiState((s) => s.message.metadata?.custom?.atsTarget) as string | undefined;
  const sources = useAuiState((s) => s.message.metadata?.custom?.sources) as Source[] | undefined;
  const excerpt = useAuiState((s) => s.message.metadata?.custom?.atsExcerpt) as { title: string; markdown: string } | undefined;
  const started = useAuiState((s) => s.message.metadata?.custom?.operationStarted);
  const closing = useAuiState((s) => s.message.metadata?.custom?.operationClosing);
  const operation = work?.operation;
  if (operation && operation.id === started) {
    return <OperationChecklist operation={operation} code={code} canVerify={role === "campo"}
      onSave={onSave} onNavigate={onNavigate} />;
  }
  if (role === "campo" && operation?.phase === "comments" && operation.id === closing) {
    return <OperationComments operation={operation} code={code} onSave={onSave} />;
  }
  if (proposal) {
    return <>
      <ProposalCard proposal={proposal} workCode={code} work={work} role={role} onSave={onSave} onShowAts={onNavigate} />
      {sources && <SourceLinks sources={sources} onOpen={onOpenSource} />}
    </>;
  }
  const title = target && work?.ats_reference?.targets[target];
  if (!title && !sources?.length) return null;
  return (
    <div className="message-links">
      {excerpt && <AtsExcerpt {...excerpt} />}
      {sources && <SourceLinks sources={sources} onOpen={onOpenSource} />}
      {title && <button className="btn" type="button" onClick={() => onNavigate(target)}>Ver en el ATS: {title}</button>}
    </div>
  );
}

function SourceDocument({ source, onClose }: { source: Source; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => close.current?.focus(), [source]);
  return (
    <section className="panel source-document" aria-label="Documento de la fuente">
      <header>
        <div><h2>{source.title}</h2><p className="muted">Fuente de demostración · {source.revision}</p></div>
        <button ref={close} className="btn" type="button" onClick={onClose}>Volver al ATS</button>
      </header>
      <p>{sourceBody(source)}</p>
    </section>
  );
}

function Workspace({ code, user, onSessionEnded }: { code: string; user: User; onSessionEnded: () => void }) {
  const root = useRef<HTMLDivElement>(null);
  const [work, setWork] = useState<Work>();
  const [workError, setWorkError] = useState("");
  const [chatError, setChatError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [target, setTarget] = useState<{ id: string; focus?: boolean; instant?: boolean; plain?: boolean }>();
  const [document_, setDocument] = useState<Source>();
  const requested = useRef(0);
  const loaded = work !== undefined;

  useEffect(() => {
    if (!loaded || !target || document_) return;
    const element = root.current?.querySelector(`#ats-${CSS.escape(target.id)}`) as HTMLElement | null;
    const calm = target.instant || matchMedia("(prefers-reduced-motion: reduce)").matches;
    // En pantallas angostas el ATS queda arriba del chat: solo se va hasta ahí a pedido.
    if (!target.focus && !matchMedia("(min-width: 901px)").matches) return;
    const panel = element?.closest(".ats");
    if (!element || !panel) return;
    // Se desplaza solo el panel del ATS. `scrollIntoView` también movería la página.
    const top = panel.scrollTop + element.getBoundingClientRect().top - panel.getBoundingClientRect().top - 10;
    panel.scrollTo({ top, behavior: calm ? "auto" : "smooth" });
    if (target.focus && !matchMedia("(min-width: 901px)").matches) panel.scrollIntoView({ block: "start" });
    if (target.focus) element.focus({ preventScroll: true });
  }, [loaded, target, document_]);

  async function loadWork() {
    const request = ++requested.current;
    try {
      const response = await fetch(`/api/work/${encodeURIComponent(code)}`);
      if (request !== requested.current) return;
      if (response.status === 401) return onSessionEnded();
      if (!response.ok) throw new Error();
      const result: Work = await response.json();
      if (request !== requested.current) return;
      setWork(result);
      setWorkError("");
      // Al abrir, el ATS arranca en los pasos. Si hay algo abierto, en el paso que corresponde.
      const open = result.pending_proposals[0]?.changes[0].step
        ?? result.verifications.find((item) => item.state !== "verified")?.step_id;
      const steps = Object.keys(result.ats_reference?.targets ?? {}).find((id) => id.startsWith("secuencia"));
      const id = open ?? steps;
      if (id) setTarget((current) => current ?? { id, instant: true, plain: true });
    } catch {
      if (request === requested.current) setWorkError("No se pudo cargar el trabajo de demostración.");
    }
  }

  useEffect(() => {
    loadWork();
    const interval = setInterval(loadWork, 1500);
    return () => {
      clearInterval(interval);
      requested.current++;
    };
  }, [code]);

  function saved(revision?: number, step?: string) {
    if (revision && step) {
      setDocument(undefined);
      setTarget({ id: step, plain: true });
    }
    loadWork();
  }

  function navigate(id: string) {
    setDocument(undefined);
    setTarget({ id, focus: true });
  }

  const messages = useMemo(() => (work?.chat ?? []).flatMap((turn) => {
    const history: ThreadMessageLike[] = turn.message ? [{
      id: `user-${turn.id}`, role: "user", content: turn.message,
      metadata: { custom: { author: `${turn.author} · ${roleLabels[turn.role]}`, own: turn.author === user.username } },
    }] : [];
    if (turn.reply) {
      const { text, error, proposal, ats_target, ats_excerpt, sources, operation_started, operation_closing } = turn.reply;
      history.push({
        id: `assistant-${turn.id}`, role: "assistant", content: text ?? error ?? "",
        metadata: { custom: { author: error ? "Sistema" : undefined, proposal, atsTarget: ats_target, atsExcerpt: ats_excerpt, sources,
          operationStarted: operation_started, operationClosing: operation_closing } },
      });
    }
    return history;
  }), [work?.chat, user.username]);

  const busy = waiting || !!work?.chat.some((turn) => turn.reply === null);
  async function sendChat(message: string, action?: "start_operation") {
    setChatError("");
    setWaiting(true);
    try {
      const result = await post("/api/chat", { work: code, message, action });
      if (result.ats_target) {
        setDocument(undefined);
        setTarget({ id: result.ats_target });
      }
    } catch (error) {
      setChatError(error instanceof Error ? error.message : "El agente no respondió.");
    } finally {
      await loadWork();
      setWaiting(false);
    }
  }

  const runtime = useExternalStoreRuntime({
    messages,
    convertMessage: (message: ThreadMessageLike) => message,
    isSendDisabled: busy || !work,
    async onNew(draft) {
      const message = draft.content.map((part) => part.type === "text" ? part.text : "").join("");
      await sendChat(message);
    },
  });

  const reference = work?.ats_reference;
  const proposal = work?.pending_proposals[0];
  const marked = useMemo(() => proposal?.changes.map((change) => change.step), [proposal?.id]);
  const quotes = useMemo(() => proposal && Object.fromEntries(
    proposal.changes.filter((change) => change.quote).map((change) => [change.step, change.quote]),
  ), [proposal?.id]);

  // Lo que se agrega a cada paso del ATS: estado, nota vigente, cambio propuesto o resultado.
  const steps = Object.fromEntries(Object.keys(reference?.targets ?? {}).map((id) => {
    const check = work?.operation?.checks.find((item) => item.step_id === id)
      ?? work?.verifications.find((item) => item.step_id === id);
    const note = work?.version?.steps.find((item) => item.id === id)?.description;
    const change = proposal?.changes.find((item) => item.step === id);
    return [id, {
      tag: check && <StateTag state={check.state} />,
      details: (check || note || change) && (
        <div className="step-details">
          {change ? <>
            {change.before && <s>{change.before}</s>}
            <p className="after">{change.after}</p>
          </> : check && check.state !== "pending" ? <>
            <p className={`result ${check.state}`}>{check.question} {check.state === "verified" ? "Sin desvíos" : "Con desvío"}</p>
            <VerificationResult item={check} />
          </> : note && <p className="after">{note}</p>}
        </div>
      ),
    }];
  }));

  const chatProposals = work?.chat.flatMap((turn) => turn.reply?.proposal ? [turn.reply.proposal] : []) ?? [];
  const earlier = work?.pending_proposals.filter((item) => !chatProposals.some(({ id }) => id === item.id)) ?? [];
  const leading = earlier.length > 0 && <div className="leading">
    {earlier.map((item) => <ProposalCard key={item.id} proposal={item} workCode={code}
      work={work} role={user.role} onSave={saved} onShowAts={navigate} />)}
  </div>;

  return (
    <div className="layout" ref={root}>
      <div className="work">
        <header className="work-header">
          <div>
            <h1>{work?.task ?? "Revisión de ATS"}</h1>
            {work && <p>
              <RevisionBadge number={work.version?.number} />
            </p>}
          </div>
          {work && (work.site || work.state) && <p className="destination-status" role="status">
            {work.site && <>Descarga <strong>{work.site}</strong></>} {work.state && <StateTag state={work.state} />}
          </p>}
        </header>
        {document_ && <SourceDocument source={document_} onClose={() => setDocument(undefined)} />}
        <section className={`panel ats${proposal ? " has-proposal" : ""}`} aria-label="ATS completo" tabIndex={0} hidden={!!document_}>
          {workError && <p className="error" role="alert">{workError}</p>}
          {!work && !workError && <p role="status">Cargando trabajo…</p>}
          {work && (reference
            ? <AtsDocument reference={reference} marked={marked} quotes={quotes} steps={steps}
              selected={target && !target.plain ? target.id : undefined} />
            : <p role="status">Esta revisión todavía no tiene una copia del ATS.</p>)}
        </section>
      </div>
      <section className="conversation panel" aria-label="Conversación">
        <AssistantRuntimeProvider runtime={runtime}>
          <Thread Text={TextPart} Reasoning={NoPart} ToolFallback={NoPart} ToolGroup={NoPart}
            permissions={null} attachments={null} addAttachment={null}
            assistantName="Agente IA"
            welcomeTitle="Conversación del ATS"
            welcomeText={user.role === "campo" ? "Avisá el inicio de la operación, reportá cambios o consultá el ATS." : "Consultá el ATS y decidí sobre los cambios reportados."}
            inputPlaceholder={user.role === "campo" ? "Contá qué cambió o preguntá…" : "Escribí un mensaje…"}
            leading={leading}
            contextControls={user.role === "campo" && work?.version && (!work.operation || work.operation.phase === "closed") &&
              <button type="button" className="btn start-operation" disabled={busy}
                onClick={() => sendChat("Iniciamos la operación.", "start_operation")}>Avisar inicio</button>}
            notices={chatError && <p className="error" role="alert">{chatError}</p>}
            messageExtras={() => <>
              <ListenButton />
              <MessageExtras code={code} work={work} role={user.role} onSave={saved}
                onNavigate={navigate} onOpenSource={setDocument} />
            </>}
            composerNotice={busy && <PendingActivity label="El agente IA está consultando el ATS…" />}
          />
        </AssistantRuntimeProvider>
      </section>
    </div>
  );
}

// El trabajo elegido va en la dirección (#W-01), así funcionan «atrás» y recargar.
const selectedWork = () => location.hash.slice(1).match(/^[\w-]+$/)?.[0];

function SignIn({ onLogin }: { onLogin: (user: User) => void }) {
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setPending(true);
    setError("");
    try {
      const session = await post("/api/session", fields);
      onLogin(session.user);
    } catch (error) {
      setError(error instanceof Error ? error.message : "No se pudo iniciar sesión.");
    } finally {
      setPending(false);
    }
  }

  return <section className="panel sign-in">
    <h1>Entrar al ATS</h1>
    <form onSubmit={submit}>
      <label>Usuario<input name="username" autoComplete="username" required /></label>
      <label>Contraseña<input name="password" type="password" autoComplete="current-password" required /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <button className="btn btn-primary" disabled={pending}>Ingresar</button>
    </form>
  </section>;
}

function App() {
  const [code, setCode] = useState(selectedWork);
  const [user, setUser] = useState<User | null>();
  const [sessionError, setSessionError] = useState("");
  useEffect(() => {
    const update = () => setCode(selectedWork());
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  useEffect(() => {
    fetch("/api/session").then((response) => {
      if (!response.ok) throw new Error();
      return response.json();
    }).then((session) => setUser(session.user))
      .catch(() => setSessionError("No se pudo consultar la sesión."));
  }, []);

  async function signOut() {
    setSessionError("");
    try {
      await post("/api/session/logout", {});
      setUser(null);
    } catch {
      setSessionError("No se pudo cerrar la sesión.");
    }
  }

  return (
    <main className="app">
      <Brand open={!!code && !!user} user={user} onLogout={signOut} />
      {sessionError && <p className="session-error error" role="alert">{sessionError}</p>}
      {user === null && <SignIn onLogin={setUser} />}
      {user && (code
        ? <Workspace key={`${user.username}/${code}`} code={code} user={user} onSessionEnded={() => setUser(null)} />
        : <Home />)}
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
