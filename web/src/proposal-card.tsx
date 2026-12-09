import { useEffect, useRef, useState } from "react";
import { post, type Proposal, type Source, type User, type Work } from "./api";
import { VerificationStub } from "./verification";

export type OpenSource = (source: Source) => void;

export function ProposalCard({ proposal, workCode, work, role, onSave, onShowAts }: {
  proposal: Proposal;
  workCode: string;
  work?: Work;
  role: User["role"];
  onSave: (revision?: number, step?: string) => void;
  onShowAts: (step: string) => void;
}) {
  const [edits, setEdits] = useState<Record<string, string> | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const outcome = proposal.decision === "rejected" ? "rejected" : proposal.result_version;
  const { changes } = proposal;
  const single = changes.length === 1;
  const ticket = useRef<HTMLElement>(null);

  // El ticket crece con lo que falta verificar y con el formulario: se mantiene a la vista.
  useEffect(() => {
    const element = ticket.current;
    const viewport = element?.closest(".viewport");
    if (!element || !viewport) return;
    const observer = new ResizeObserver(() => {
      const footer = viewport.querySelector(".thread-footer")?.getBoundingClientRect().height ?? 0;
      const { top, bottom } = element.getBoundingClientRect();
      const view = viewport.getBoundingClientRect();
      const hidden = Math.min(bottom + 12 - (view.bottom - footer), top - 12 - view.top);
      if (hidden > 0) viewport.scrollBy({ top: hidden });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [outcome]);

  async function decide(decision: "accepted" | "edited" | "rejected") {
    setSaving(true);
    setError("");
    try {
      const result = await post(`/api/work/${workCode}/decisions`, { proposal_id: proposal.id, decision, after: edits });
      onSave(decision === "rejected" ? undefined : result.version, changes[0].step);
    } catch (error) {
      setError(error instanceof Error ? error.message : "No se pudo guardar la decisión.");
    } finally {
      setSaving(false);
    }
  }

  if (outcome === "rejected") {
    return (
      <section className="rejected-card" aria-label="Cambio rechazado">
        <h3>Cambio rechazado</h3>
        <p role="status">Rechazado por {proposal.decided_by} en la revisión {proposal.version}.</p>
      </section>
    );
  }
  if (outcome !== null) {
    const current = work?.version?.number;
    const checks = current === outcome
      ? work!.verifications.filter((item) => changes.some((change) => change.step === item.step_id)) : [];
    return (
      <section className="ticket" ref={ticket} aria-label="Cambio aceptado">
        <div className="ticket-main">
          <h3 role="status">
            <svg aria-hidden="true" viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" /><path d="M11 21l6 6 12-13" /></svg>
            ¡Cambio aceptado!
          </h3>
          {proposal.site ? (
            <p className="route">
              {proposal.previous_site && <>
                <s>{proposal.previous_site}</s>
                <svg role="img" aria-label="pasa a" viewBox="0 0 44 20"><path d="M2 10h39M33 2l8 8-8 8" /></svg>
              </>}
              <strong className={proposal.site.length > 6 ? "long" : ""}>{proposal.site}</strong>
            </p>
          ) : <p className="ticket-reason">{proposal.reason}</p>}
          <div className="ticket-foot">
            <span>ATS revisión {outcome} guardada por {proposal.decided_by}</span>
            <button className="link" type="button" onClick={() => onShowAts(changes[0].step)}>Ver en el ATS</button>
          </div>
        </div>
        {work && checks.map((item) => (
          <VerificationStub key={item.id} item={item} workCode={workCode} canVerify={role === "campo"} onSave={() => onSave()}
            title={single && proposal.site ? `Ahora falta verificar ${proposal.site}`
              : work.ats_reference?.targets[item.step_id] ?? "Ahora falta verificar"} />
        ))}
        {current !== undefined && current > outcome && (
          <p className="stub replaced">La revisión {current} reemplazó este cambio.</p>
        )}
      </section>
    );
  }

  if (work?.version && work.version.number !== proposal.version) {
    return <p className="stub replaced">La revisión {work.version.number} dejó esta propuesta fuera de vigencia.</p>;
  }

  return (
    <section className="proposal" aria-label="Propuesta de cambio del ATS">
      <p><strong>Por qué:</strong> {proposal.reason}</p>
      {changes.map((change) => (
        <div className="change" key={change.step}>
          <h3>{change.title}</h3>
          {change.before && <s>{change.before}</s>}
          {edits === null
            ? <p className="after">{change.after}</p>
            : <textarea aria-label={`Texto revisado, ${change.title}`} value={edits[change.step]} rows={2} maxLength={2000} disabled={saving}
                onChange={(event) => setEdits({ ...edits, [change.step]: event.target.value })} />}
          {change.quote && <blockquote><mark>«{change.quote}»</mark></blockquote>}
          <button className="link" type="button" onClick={() => onShowAts(change.step)}>
            Fuente: este ATS{change.step.startsWith("paso-") && `, paso ${change.step.slice(5)}`}
          </button>
        </div>
      ))}
      {role === "responsable" ? <div className="actions">
        {edits === null ? <>
          <button type="button" className="btn btn-primary" disabled={saving} onClick={() => decide("accepted")}>{single ? "Aceptar" : "Aceptar todo"}</button>
          <button type="button" className="btn" disabled={saving}
            onClick={() => setEdits(Object.fromEntries(changes.map((change) => [change.step, change.after])))}>Editar</button>
          <button type="button" className="btn" disabled={saving} onClick={() => decide("rejected")}>Rechazar</button>
        </> : <>
          <button type="button" className="btn btn-primary" disabled={saving || Object.values(edits).some((text) => !text.trim())}
            onClick={() => decide("edited")}>Guardar edición</button>
          <button type="button" className="btn" disabled={saving} onClick={() => setEdits(null)}>Cancelar</button>
        </>}
      </div> : <p className="muted">Pendiente de decisión del Responsable.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}

export function SourceLinks({ sources, onOpen }: { sources: Source[]; onOpen: OpenSource }) {
  return sources.map((source) => (
    <button key={source.code} className="link source-link" type="button" onClick={() => onOpen(source)}>
      Fuente: {source.title}
    </button>
  ));
}
