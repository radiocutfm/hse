import { useState } from "react";
import { post, sourceBody, type Proposal, type Source, type Work } from "./api";
import { VerificationStub } from "./verification";

export type OpenSource = (source: Source, quote?: string) => void;

export function ProposalCard({ proposal, workCode, work, onSave, onShowAts, onOpenSource }: {
  proposal: Proposal;
  workCode: string;
  work?: Work;
  onSave: (revision?: number) => void;
  onShowAts: () => void;
  onOpenSource: OpenSource;
}) {
  const [edit, setEdit] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [outcome, setOutcome] = useState<number | "rejected" | null>(null);
  const [error, setError] = useState("");

  async function decide(decision: "accepted" | "edited" | "rejected") {
    setSaving(true);
    setError("");
    try {
      const result = await post(`/api/work/${workCode}/decisions`, { proposal_id: proposal.id, decision, after: edit });
      setOutcome(decision === "rejected" ? "rejected" : result.version);
      onSave(decision === "rejected" ? undefined : result.version);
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
        <p role="status">El ATS sigue en la revisión {proposal.version}.</p>
      </section>
    );
  }
  if (outcome !== null) {
    const current = work?.version?.number;
    const verification = current === outcome
      ? work?.verifications.find((item) => item.step_id === "destino" && item.site === proposal.site)
      : undefined;
    return (
      <section className="ticket" aria-label="Cambio aceptado">
        <div className="ticket-main">
          <h3 role="status">
            <svg aria-hidden="true" viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" /><path d="M11 21l6 6 12-13" /></svg>
            ¡Cambio aceptado!
          </h3>
          <p className="route">
            {proposal.previous_site && <>
              <s>{proposal.previous_site}</s>
              <svg role="img" aria-label="pasa a" viewBox="0 0 44 20"><path d="M2 10h39M33 2l8 8-8 8" /></svg>
            </>}
            <strong>{proposal.site}</strong>
          </p>
          <div className="ticket-foot">
            <span>ATS revisión {outcome} guardada</span>
            <button className="link" type="button" onClick={onShowAts}>Ver en el ATS</button>
          </div>
        </div>
        {work && verification && <VerificationStub key={verification.id} item={verification} workCode={work.code} onSave={() => onSave()} />}
        {current !== undefined && current > outcome && (
          <p className="stub replaced">La revisión {current} reemplazó este cambio.</p>
        )}
      </section>
    );
  }

  const [source, ...others] = proposal.sources;
  const sourceQuote = source && sourceBody(source).match(/^.*?\.(?=\s|$)/s)?.[0];
  return (
    <section className="proposal" aria-label="Propuesta de cambio del ATS">
      <h3>{work?.ats_reference?.targets["paso-9"] ?? proposal.title}</h3>
      <s>{proposal.before}</s>
      {edit === null
        ? <p className="after">{proposal.after}</p>
        : <textarea aria-label="Texto revisado" value={edit} rows={2} maxLength={2000} disabled={saving}
            onChange={(event) => setEdit(event.target.value)} />}
      <figure>
        <p><strong>Por qué:</strong> {proposal.reason}</p>
        {proposal.ats_quote
          ? <>
            <blockquote><mark>«{proposal.ats_quote}»</mark></blockquote>
            <figcaption><button className="link" type="button" onClick={onShowAts}>Fuente: este ATS, paso 9</button></figcaption>
          </>
          : source && <>
            {sourceQuote && <blockquote><mark>«{sourceQuote}»</mark></blockquote>}
            <figcaption><SourceLinks sources={[source, ...others]} quote={sourceQuote} onOpen={onOpenSource} /></figcaption>
          </>}
      </figure>
      <div className="actions">
        {edit === null ? <>
          <button type="button" className="btn btn-primary" disabled={saving} onClick={() => decide("accepted")}>Aceptar</button>
          <button type="button" className="btn" disabled={saving} onClick={() => setEdit(proposal.after)}>Editar</button>
          <button type="button" className="btn" disabled={saving} onClick={() => decide("rejected")}>Rechazar</button>
        </> : <>
          <button type="button" className="btn btn-primary" disabled={saving || !edit.trim()} onClick={() => decide("edited")}>Guardar edición</button>
          <button type="button" className="btn" disabled={saving} onClick={() => setEdit(null)}>Cancelar</button>
        </>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}

// `quote` corresponde a la primera fuente de la lista.
export function SourceLinks({ sources, quote, onOpen }: { sources: Source[]; quote?: string; onOpen: OpenSource }) {
  return sources.map((source, index) => (
    <button key={source.code} className="link source-link" type="button"
      onClick={() => onOpen(source, index === 0 ? quote : undefined)}>
      Fuente: {source.title}
    </button>
  ));
}
