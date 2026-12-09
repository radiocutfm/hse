import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { AssistantRuntimeProvider, useAuiState, useLocalRuntime, type ChatModelAdapter } from "@assistant-ui/react";
import { MarkdownTextPrimitive } from "@assistant-ui/react-markdown";
import { AtsDocument, type AtsReference } from "./ats-document";
import { PendingActivity } from "./activity_view";
import { Thread } from "./components/assistant-ui/thread";
import { remarkTables } from "./remark-tables";
import "./style.css";

type Source = { code: string; title: string; revision: string; text: string };
type Work = {
  code: string;
  task: string;
  site: string;
  scope: string;
  version: { number: number; steps: { id: string; title: string; description: string }[] } | null;
  observations: { kind: string; description: string }[];
  verifications: Verification[];
  sources: Source[];
  pending_proposals: Proposal[];
  ats_reference: AtsReference | null;
};

const NoPart = () => null;
function TextPart() {
  return <MarkdownTextPrimitive
    remarkPlugins={[remarkTables]}
    skipHtml
    components={{ a: ({ children }) => <span>{children}</span>, img: () => null }}
  />;
}

function Evidence({ sources }: { sources: Source[] }) {
  return sources.map((source) => (
    <details key={source.code} className="evidence">
      <summary>{source.title} <small>{source.code} · {source.revision}</small></summary>
      <p>{source.text}</p>
    </details>
  ));
}


type Proposal = {
  id: number;
  version: number;
  title: string;
  site: string;
  before: string;
  after: string;
  reason: string;
  sources: Source[];
};

function csrfToken() {
  return document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? "";
}

function MessageExtras({ onSave, onNavigate, targets, work }: {
  work?: Work;
  onSave: () => void;
  onNavigate: (target: string) => void;
  targets?: AtsReference["targets"];
}) {
  const proposal = useAuiState((s) => s.message.metadata?.custom?.proposal) as Proposal | undefined;
  const target = useAuiState((s) => s.message.metadata?.custom?.atsTarget) as string | undefined;
  return (
    <>
      {target && targets?.[target] && (
        <button className="btn btn-outline-primary ats-jump" type="button" onClick={() => onNavigate(target)}>
          Ver en el ATS · {targets[target]}
        </button>
      )}
      {proposal && <ProposalCard proposal={proposal} onSave={onSave} work={work} />}
    </>
  );
}

function ProposalCard({ proposal, onSave, work }: { proposal: Proposal; onSave: () => void; work?: Work }) {
  const [edit, setEdit] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [outcome, setOutcome] = useState<number | "rejected" | null>(null);
  const [error, setError] = useState("");

  const verification = work && work.version?.number === outcome
    ? work.verifications.find((item) => item.step_id === "destino" && item.site === proposal.site)
    : undefined;

  async function decide(decision: "accepted" | "edited" | "rejected") {
    setSaving(true);
    setError("");
    try {
      const response = await fetch("/api/work/W-01/decisions", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
        body: JSON.stringify({ proposal_id: proposal.id, decision, after: edit }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      setOutcome(decision === "rejected" ? "rejected" : result.version);
      onSave();
    } catch (error) {
      setError(error instanceof Error ? error.message : "No se pudo guardar la decisión.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="proposal" aria-label="Propuesta de cambio del ATS">
      <h3>{proposal.title} · ATS rev. {proposal.version}</h3>
      <p><strong>Antes</strong> {proposal.before}</p>
      <p><strong>Propuesta para {proposal.site}</strong> {proposal.after}</p>
      <p>{proposal.reason}</p>
      <Evidence sources={proposal.sources} />
      {outcome !== null ? <>
        <p role="status">{outcome === "rejected" ? "Propuesta rechazada." : `ATS rev. ${outcome} guardado.`}</p>
        {work && verification && <VerificationStatus item={verification} workCode={work.code} onSave={onSave} />}
      </> : <>
        {edit !== null && (
          <label className="proposal-edit">
            Texto revisado
            <textarea value={edit} onChange={(event) => setEdit(event.target.value)} maxLength={2000} disabled={saving} />
          </label>
        )}
        <div className="proposal-actions">
          {edit === null ? <>
            <button type="button" className="btn btn-primary" disabled={saving} onClick={() => decide("accepted")}>Aceptar</button>
            <button type="button" className="btn btn-outline-primary" disabled={saving} onClick={() => setEdit(proposal.after)}>Editar</button>
            <button type="button" className="btn btn-outline-primary" disabled={saving} onClick={() => decide("rejected")}>Rechazar</button>
          </> : <>
            <button type="button" className="btn btn-primary" disabled={saving || !edit.trim()} onClick={() => decide("edited")}>Guardar edición</button>
            <button type="button" className="btn btn-outline-primary" disabled={saving} onClick={() => setEdit(null)}>Cancelar</button>
          </>}
        </div>
      </>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}

type Verification = {
  id: number;
  step_id: string;
  site: string;
  question: string;
  state: "pending" | "verified" | "failed";
  checked_by: string;
  checked_at: string | null;
  evidence: string;
};

const verificationLabels = { pending: "Pendiente", verified: "Sin desvíos", failed: "Con desvío" };

function VerificationStatus({ item, workCode, onSave }: {
  item: Verification;
  workCode: string;
  onSave: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  return (
    <section className="verification" aria-label={`Resultado · ${item.site}`}>
      <p><b>Qué revisar</b> {item.step_id === "destino" ? "Terreno y apoyos" : item.question}</p>
      <p><b>Lugar</b> {item.site}</p>
      <p><b>Resultado</b> {verificationLabels[item.state]}</p>
      {item.checked_at && (
        <p>{item.checked_by} · {new Date(item.checked_at).toLocaleString("es-AR")}</p>
      )}
      {item.evidence && <p>{item.evidence}</p>}
      {item.state === "pending" && (open ? (
        <form className="verification-form" onSubmit={async (event) => {
          event.preventDefault();
          const fields = new FormData(event.currentTarget);
          setSaving(true);
          setError("");
          try {
            const response = await fetch(`/api/work/${encodeURIComponent(workCode)}/verifications/${item.id}`, {
              method: "POST",
              headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
              body: JSON.stringify(Object.fromEntries(fields)),
            });
            const result = response.headers.get("content-type")?.includes("application/json")
              ? await response.json() : null;
            if (!response.ok) throw new Error(result?.error ?? "No se pudo guardar el resultado.");
            setOpen(false);
            onSave();
          } catch (error) {
            setError(error instanceof Error ? error.message : "No se pudo guardar el resultado.");
          } finally {
            setSaving(false);
          }
        }}>
          <label>Resultado
            <select name="state" required defaultValue="" disabled={saving}>
              <option value="" disabled>Elegí un resultado</option>
              <option value="verified">Sin desvíos</option>
              <option value="failed">Con desvío</option>
            </select>
          </label>
          <label>Quién lo registró
            <input name="checked_by" required maxLength={120} disabled={saving} />
          </label>
          <label>Nota (opcional)
            <textarea name="evidence" maxLength={2000} disabled={saving} />
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="proposal-actions">
            <button className="btn btn-primary" disabled={saving}>Guardar resultado</button>
            <button className="btn btn-outline-primary" type="button" disabled={saving} onClick={() => setOpen(false)}>Cancelar</button>
          </div>
        </form>
      ) : (
        <button className="btn btn-outline-primary" type="button" onClick={() => setOpen(true)}>
          Registrar resultado
        </button>
      ))}
    </section>
  );
}

function App() {
  const [work, setWork] = useState<Work>();
  const [workError, setWorkError] = useState("");
  const [chatError, setChatError] = useState("");
  const [cited, setCited] = useState<Source[]>([]);
  const [waiting, setWaiting] = useState(false);
  const [chatProposals, setChatProposals] = useState<number[]>([]);
  const [atsTarget, setAtsTarget] = useState<{ id: string; focus?: boolean }>();
  const reference = work?.ats_reference;

  useEffect(() => {
    if (!reference || !atsTarget) return;
    const element = document.getElementById(`ats-${atsTarget.id}`);
    element?.scrollIntoView({ block: "center", inline: "nearest" });
    if (atsTarget.focus) element?.focus({ preventScroll: true });
  }, [reference, atsTarget]);

  function loadWork() {
    setWorkError("");
    fetch("/api/work/W-01")
      .then((response) => {
        if (!response.ok) throw new Error();
        return response.json();
      })
      .then(setWork)
      .catch(() => setWorkError("No se pudo cargar el trabajo de demostración."));
  }

  useEffect(loadWork, []);

  const adapter: ChatModelAdapter = {
    async run({ messages, abortSignal }) {
      const last = messages.at(-1);
      const message = last?.content.map((part) => part.type === "text" ? part.text : "").join("");
      setChatError("");
      setCited([]);
      setWaiting(true);
      try {
        const response = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
          body: JSON.stringify({ message }),
          signal: abortSignal,
        });
        if (!response.headers.get("content-type")?.includes("application/json")) {
          throw new Error("El servidor no pudo procesar el mensaje.");
        }
        const result = await response.json();
        if (!response.ok) throw new Error(result.error);
        setCited(result.sources);
        if (result.ats_target) setAtsTarget({ id: result.ats_target });
        if (result.proposal) setChatProposals((ids) => [...ids, result.proposal.id]);
        return {
          content: [{ type: "text", text: result.text }],
          metadata: { custom: { proposal: result.proposal, atsTarget: result.ats_target } },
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
  return (
    <main className="layout">
      <header className="page-title">
        <h1>Revisión de ATS</h1>
        <span>Caso de demostración</span>
      </header>
      <section className="conversation" aria-label="Conversación">
        <AssistantRuntimeProvider runtime={runtime}>
          <Thread Text={TextPart} Reasoning={NoPart} ToolFallback={NoPart} ToolGroup={NoPart}
            permissions={null} attachments={null} addAttachment={null}
            welcomeText="Describí la tarea o contá qué cambió en campo."
            inputPlaceholder="Contá qué cambió en el trabajo…"
            notices={chatError && <p className="error" role="alert">{chatError}</p>}
            messageExtras={() => <MessageExtras onSave={loadWork} targets={reference?.targets} work={work}
              onNavigate={(id) => setAtsTarget({ id, focus: true })} />}
            composerNotice={waiting && <PendingActivity label="Consultando al agente…" />}
          />
        </AssistantRuntimeProvider>
      </section>
      <aside className="work" aria-label="Trabajo y evidencia">
        {workError && <p role="alert">{workError}</p>}
        {!work && !workError && <p role="status">Cargando trabajo…</p>}
        {work && <>
          <h2>{work.task}</h2>
          <p>{work.code} · {work.site}{work.version && <> · ATS rev. {work.version.number}</>}</p>
          {!reference && <ol className="steps">{work.version?.steps.map((step) => (
            <li key={step.id}><strong>{step.title}</strong><p>{step.description}</p></li>
          ))}</ol>}
          {work.observations.filter((item) => item.kind === "simulated").map((item) => (
            <p key={item.description} className="weather">{item.description}</p>
          ))}
          {work.verifications.filter((item) => !reference || item.step_id !== "destino").map((item) => (
            <VerificationStatus key={item.id} item={item} workCode={work.code} onSave={loadWork} />
          ))}
          {work.pending_proposals?.filter((proposal) => !chatProposals.includes(proposal.id)).map((proposal) => (
            <ProposalCard key={proposal.id} proposal={proposal} onSave={loadWork} />
          ))}
          {!reference && <p role="status">Esta revisión todavía no tiene una copia del ATS de referencia.</p>}
          {reference && (
            <AtsDocument reference={reference} target={atsTarget?.id} destinationDetails={
              <>
                <p>{work.version?.steps.find((step) => step.id === "destino")?.description}</p>
                {work.verifications.filter((item) => item.step_id === "destino").map((item) => (
                  <VerificationStatus key={item.id} item={item} workCode={work.code} onSave={loadWork} />
                ))}
              </>
            } />
          )}
          <h3>{cited.length ? "Fuentes citadas" : "Fuentes del trabajo"}</h3>
          <Evidence sources={cited.length ? cited : work.sources} />
        </>}
      </aside>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
