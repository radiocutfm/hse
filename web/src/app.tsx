import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { AssistantRuntimeProvider, useAuiState, useLocalRuntime, type ChatModelAdapter } from "@assistant-ui/react";
import { MarkdownTextPrimitive } from "@assistant-ui/react-markdown";
import { PendingActivity } from "./activity_view";
import { post, sourceBody, type Proposal, type Source, type Work } from "./api";
import { Brand } from "./brand";
import { AtsDocument, AtsExcerpt } from "./ats-document";
import { Home, RevisionBadge } from "./home";
import { Thread } from "./components/assistant-ui/thread";
import { ProposalCard, SourceLinks, type OpenSource } from "./proposal-card";
import { remarkTables } from "./remark-tables";
import { StateTag, VerificationResult, VerificationStub } from "./verification";
import "./style.css";

const NoPart = () => null;
function TextPart() {
  return <MarkdownTextPrimitive
    remarkPlugins={[remarkTables]}
    skipHtml
    components={{ a: ({ children }) => <span>{children}</span>, img: () => null }}
  />;
}

function MessageExtras({ code, work, onSave, onNavigate, onOpenSource }: {
  code: string;
  work?: Work;
  onSave: (revision?: number) => void;
  onNavigate: (target: string) => void;
  onOpenSource: OpenSource;
}) {
  const proposal = useAuiState((s) => s.message.metadata?.custom?.proposal) as Proposal | undefined;
  const target = useAuiState((s) => s.message.metadata?.custom?.atsTarget) as string | undefined;
  const sources = useAuiState((s) => s.message.metadata?.custom?.sources) as Source[] | undefined;
  const excerpt = useAuiState((s) => s.message.metadata?.custom?.atsExcerpt) as { title: string; markdown: string } | undefined;
  if (proposal) {
    return <ProposalCard proposal={proposal} workCode={code} work={work} onSave={onSave}
      onShowAts={() => onNavigate("paso-9")} onOpenSource={onOpenSource} />;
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

function SourceDocument({ source, quote, onClose }: { source: Source; quote?: string; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => close.current?.focus(), [source]);
  const text = sourceBody(source);
  const start = quote ? text.indexOf(quote) : -1;
  return (
    <section className="panel source-document" aria-label="Documento de la fuente">
      <header>
        <div><h2>{source.title}</h2><p className="muted">Documento de demostración, revisión {source.revision}</p></div>
        <button ref={close} className="btn" type="button" onClick={onClose}>Volver al ATS</button>
      </header>
      <p>{quote && start >= 0
        ? <>{text.slice(0, start)}<mark>{quote}</mark>{text.slice(start + quote.length)}</>
        : text}</p>
    </section>
  );
}

function Workspace({ code, active }: { code: string; active: boolean }) {
  const root = useRef<HTMLDivElement>(null);
  const [work, setWork] = useState<Work>();
  const [workError, setWorkError] = useState("");
  const [chatError, setChatError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [chatProposals, setChatProposals] = useState<number[]>([]);
  const [target, setTarget] = useState<{ id: string; focus?: boolean; instant?: boolean; plain?: boolean }>();
  const [document_, setDocument] = useState<{ source: Source; quote?: string }>();
  const [leadingProposal, setLeadingProposal] = useState<Proposal>();
  const [ticketRevision, setTicketRevision] = useState<number>();
  const loaded = work !== undefined;

  useEffect(() => {
    if (!active || !loaded || !target || document_) return;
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
  }, [active, loaded, target, document_]);

  async function loadWork() {
    try {
      const response = await fetch(`/api/work/${encodeURIComponent(code)}`);
      if (!response.ok) throw new Error();
      const result: Work = await response.json();
      setWork(result);
      setWorkError("");
      // Al abrir, el ATS arranca en los pasos. Si ya hubo un cambio, en el que cambió.
      const changed = result.pending_proposals.length > 0 || (result.version?.number ?? 1) > 1;
      setTarget((current) => current ?? { id: changed ? "paso-9" : "secuencia-de-carga", instant: true, plain: true });
    } catch {
      setWorkError("No se pudo cargar el trabajo de demostración.");
    }
  }

  useEffect(() => { loadWork(); }, []);

  function saved(revision?: number) {
    if (revision) {
      setTicketRevision(revision);
      setDocument(undefined);
      setTarget({ id: "paso-9", plain: true });
    }
    loadWork();
  }

  function navigate(id: string) {
    setDocument(undefined);
    setTarget({ id, focus: true });
  }

  const adapter: ChatModelAdapter = {
    async run({ messages, abortSignal }) {
      const last = messages.at(-1);
      const message = last?.content.map((part) => part.type === "text" ? part.text : "").join("");
      setChatError("");
      setWaiting(true);
      try {
        const result = await post("/api/chat", { work: code, message }, abortSignal);
        if (result.ats_target) {
          setDocument(undefined);
          setTarget({ id: result.ats_target });
        }
        if (result.proposal) {
          setChatProposals((ids) => [...ids, result.proposal.id]);
          loadWork();
        }
        return {
          content: [{ type: "text", text: result.text }],
          metadata: { custom: { proposal: result.proposal, atsTarget: result.ats_target, atsExcerpt: result.ats_excerpt, sources: result.sources } },
        };
      } catch (error) {
        if (!abortSignal.aborted) {
          setChatError(error instanceof Error ? error.message : "El agente no respondió.");
        }
        throw error;
      } finally {
        setWaiting(false);
      }
    },
  };
  const runtime = useLocalRuntime(adapter);

  const openSource: OpenSource = (source, quote) => setDocument({ source, quote });
  const reference = work?.ats_reference;
  const consultOnly = !!work && !work.version?.steps.some((step) => step.id === "destino");
  const proposal = work?.pending_proposals[0];
  const check = work?.verifications.find((item) => item.step_id === "destino");
  const simulated = work?.observations.filter((item) => item.kind === "simulated").map((item) => item.description).join(" ");
  const tag = check && <StateTag state={check.state} />;
  const changed = (work?.version?.number ?? 1) > 1;

  const details = work && (
    <div className="step-details">
      {proposal ? <>
        <s>{proposal.before}</s>
        <p className="after">{proposal.after}</p>
      </> : check && check.state !== "pending" ? <>
        <p className={`result ${check.state}`}>
          Terreno y apoyos en {check.site}: {check.state === "verified" ? "sin desvíos" : "con desvío"}
        </p>
        <VerificationResult item={check} />
      </> : (
        <p className={changed ? "after" : "current"}>{work.version?.steps.find((step) => step.id === "destino")?.description}</p>
      )}
      {/* Después de un cambio, el resultado se registra desde el chat. */}
      {check?.state === "pending" && !changed && !proposal && (
        <VerificationStub key={check.id} item={check} workCode={work.code} onSave={loadWork} />
      )}
    </div>
  );

  // Lo que quedó abierto antes de recargar vuelve a aparecer en el chat.
  const earlier = proposal && !chatProposals.includes(proposal.id) ? proposal : undefined;
  useEffect(() => { if (earlier) setLeadingProposal(earlier); }, [earlier?.id]);
  const leading = work && (leadingProposal
    ? <ProposalCard key={leadingProposal.id} proposal={leadingProposal} workCode={code} work={work} onSave={saved}
        onShowAts={() => navigate("paso-9")} onOpenSource={openSource} />
    : changed && work.version?.number !== ticketRevision && check?.state === "pending"
      && <VerificationStub key={check.id} item={check} workCode={work.code} onSave={loadWork} />);

  return (
    <div className="layout" ref={root} hidden={!active}>
      <div className="work">
        <header className="work-header">
          <div>
            <h1>{work?.task ?? "Revisión de ATS"}</h1>
            {work && <p>
              <RevisionBadge number={work.version?.number} />
              {simulated}
            </p>}
          </div>
          {work?.site && <p className="destination-status" role="status">Descarga <strong>{work.site}</strong> {tag}</p>}
        </header>
        {document_ && <SourceDocument {...document_} onClose={() => setDocument(undefined)} />}
        <section className={`panel ats${proposal ? " has-proposal" : ""}${changed ? " has-change" : ""}`} aria-label="ATS completo" tabIndex={0} hidden={!!document_}>
          {workError && <p className="error" role="alert">{workError}</p>}
          {!work && !workError && <p role="status">Cargando trabajo…</p>}
          {work && (reference
            ? <AtsDocument reference={reference} quote={proposal?.ats_quote}
              selected={target && !target.plain ? target.id : undefined} tag={tag} details={details} />
            : <>
              <ol className="steps">{work.version?.steps.map((step, index) => (
                <li key={step.id} id={step.id === "destino" ? "ats-paso-9" : undefined} tabIndex={-1}
                  className={step.id === "destino" ? "destination" : ""}>
                  <span className="step-number">{index + 1}</span>
                  <div>
                    <h4>{step.title}{step.id === "destino" && tag}</h4>
                    {step.id === "destino" ? details : <p>{step.description}</p>}
                  </div>
                </li>
              ))}</ol>
              <p className="muted" role="status">Esta revisión todavía no tiene una copia del ATS de referencia.</p>
            </>)}
        </section>
      </div>
      <section className="conversation panel" aria-label="Conversación">
        <AssistantRuntimeProvider runtime={runtime}>
          <Thread Text={TextPart} Reasoning={NoPart} ToolFallback={NoPart} ToolGroup={NoPart}
            permissions={null} attachments={null} addAttachment={null}
            welcomeTitle={consultOnly ? "¿Qué querés saber de este trabajo?" : "¿Qué cambió en el trabajo?"}
            welcomeText={consultOnly ? "Preguntá como se lo dirías a un compañero." : "Contalo como se lo dirías a un compañero."}
            inputPlaceholder={consultOnly ? "Escribí tu pregunta…" : "Contá qué cambió o preguntá…"}
            leading={leading && <div className="leading">{leading}</div>}
            notices={chatError && <p className="error" role="alert">{chatError}</p>}
            messageExtras={() => <MessageExtras code={code} work={work} onSave={saved}
              onNavigate={navigate} onOpenSource={openSource} />}
            composerNotice={waiting && <PendingActivity label="Consultando el ATS y las fuentes…" />}
          />
        </AssistantRuntimeProvider>
      </section>
    </div>
  );
}

// El trabajo elegido va en la dirección (#W-01), así funcionan «atrás» y recargar.
const selectedWork = () => location.hash.slice(1).match(/^[\w-]+$/)?.[0];

function App() {
  const [code, setCode] = useState(selectedWork);
  const [opened, setOpened] = useState<string[]>([]);
  useEffect(() => {
    const update = () => setCode(selectedWork());
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  // Los trabajos abiertos siguen montados para conservar su conversación.
  if (code && !opened.includes(code)) setOpened([...opened, code]);
  return (
    <main className="app">
      <Brand open={!!code} />
      {!code && <Home />}
      {opened.map((item) => <Workspace key={item} code={item} active={item === code} />)}
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
