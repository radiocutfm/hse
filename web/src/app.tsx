import { useEffect, useMemo, useRef, useState } from "react";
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
  onSave: (revision?: number, step?: string) => void;
  onNavigate: (target: string) => void;
  onOpenSource: OpenSource;
}) {
  const proposal = useAuiState((s) => s.message.metadata?.custom?.proposal) as Proposal | undefined;
  const target = useAuiState((s) => s.message.metadata?.custom?.atsTarget) as string | undefined;
  const sources = useAuiState((s) => s.message.metadata?.custom?.sources) as Source[] | undefined;
  const excerpt = useAuiState((s) => s.message.metadata?.custom?.atsExcerpt) as { title: string; markdown: string } | undefined;
  if (proposal) {
    return <ProposalCard proposal={proposal} workCode={code} work={work} onSave={onSave}
      onShowAts={onNavigate} />;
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
        <div><h2>{source.title}</h2><p className="muted">Documento de demostración, revisión {source.revision}</p></div>
        <button ref={close} className="btn" type="button" onClick={onClose}>Volver al ATS</button>
      </header>
      <p>{sourceBody(source)}</p>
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
  const [document_, setDocument] = useState<Source>();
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
      // Al abrir, el ATS arranca en los pasos. Si hay algo abierto, en el paso que corresponde.
      const open = result.pending_proposals[0]?.changes[0].step
        ?? result.verifications.find((item) => item.state !== "verified")?.step_id;
      const steps = Object.keys(result.ats_reference?.targets ?? {}).find((id) => id.startsWith("secuencia"));
      const id = open ?? steps;
      if (id) setTarget((current) => current ?? { id, instant: true, plain: true });
    } catch {
      setWorkError("No se pudo cargar el trabajo de demostración.");
    }
  }

  useEffect(() => { loadWork(); }, []);

  function saved(revision?: number, step?: string) {
    if (revision && step) {
      setTicketRevision(revision);
      setDocument(undefined);
      setTarget({ id: step, plain: true });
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

  const reference = work?.ats_reference;
  const proposal = work?.pending_proposals[0];
  const marked = useMemo(() => proposal?.changes.map((change) => change.step), [proposal?.id]);
  const quotes = useMemo(() => proposal && Object.fromEntries(
    proposal.changes.filter((change) => change.quote).map((change) => [change.step, change.quote]),
  ), [proposal?.id]);
  const simulated = work?.observations.filter((item) => item.kind === "simulated").map((item) => item.description).join(" ");

  // Lo que se agrega a cada paso del ATS: estado, nota vigente, cambio propuesto o resultado.
  const steps = Object.fromEntries(Object.keys(reference?.targets ?? {}).map((id) => {
    const check = work?.verifications.find((item) => item.step_id === id);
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

  // Lo que quedó abierto antes de recargar vuelve a aparecer en el chat.
  const earlier = proposal && !chatProposals.includes(proposal.id) ? proposal : undefined;
  useEffect(() => { if (earlier) setLeadingProposal(earlier); }, [earlier?.id]);
  const unchecked = work?.version?.number === ticketRevision ? [] : work?.verifications.filter((item) => item.state === "pending") ?? [];
  const leading = leadingProposal
    ? <ProposalCard key={leadingProposal.id} proposal={leadingProposal} workCode={code} work={work} onSave={saved} onShowAts={navigate} />
    : unchecked.length > 0 && unchecked.map((item) => (
      <VerificationStub key={item.id} item={item} workCode={code} onSave={loadWork}
        title={unchecked.length === 1 && item.site ? `Falta verificar ${item.site}` : reference?.targets[item.step_id] ?? "Falta verificar"} />
    ));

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
            welcomeTitle="¿Qué cambió en el trabajo?"
            welcomeText="Contalo como se lo dirías a un compañero."
            inputPlaceholder="Contá qué cambió o preguntá…"
            leading={leading && <div className="leading">{leading}</div>}
            notices={chatError && <p className="error" role="alert">{chatError}</p>}
            messageExtras={() => <MessageExtras code={code} work={work} onSave={saved}
              onNavigate={navigate} onOpenSource={setDocument} />}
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
