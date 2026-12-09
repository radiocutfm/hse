import { useEffect, useRef, useState, type FormEvent } from "react";
import { post, type Operation } from "./api";
import { StateTag, VerificationForm, VerificationResult } from "./verification";

export function OperationChecklist({ operation, code, canVerify, onSave, onNavigate }: {
  operation: Operation;
  code: string;
  canVerify: boolean;
  onSave: () => void;
  onNavigate: (step: string) => void;
}) {
  const next = operation.checks.find((check) => check.state === "pending");
  const completed = operation.checks.filter((check) => check.state !== "pending").length;
  const activeStep = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (canVerify) activeStep.current?.scrollIntoView({ block: "nearest" });
  }, [canVerify, next?.id]);

  return <section className="operation-card" aria-label="Pasos de la operación">
    <h3>{operation.phase === "closed" ? "Operación cerrada" : "Verificaciones de la operación"}</h3>
    <p className="muted" role="status">ATS rev. {operation.revision} · {completed} de {operation.checks.length} comprobaciones registradas</p>
    <ol className="operation-steps">
      {operation.checks.map((check) => {
        const current = next?.id === check.id;
        return <li key={check.id} ref={current ? activeStep : undefined} aria-current={current ? "step" : undefined}>
          <div className="operation-step-header">
            <button className="link" type="button" onClick={() => onNavigate(check.step_id)}>{check.title}</button>
            <StateTag state={check.state} />
          </div>
          {current && canVerify && <VerificationForm key={check.id} item={check} workCode={code} onSave={onSave} />}
          {check.state !== "pending" && <VerificationResult item={check} />}
        </li>;
      })}
    </ol>
  </section>;
}

export function OperationComments({ operation, code, onSave }: {
  operation: Operation;
  code: string;
  onSave: () => void;
}) {
  const [comments, setComments] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function save(value: string) {
    setSaving(true);
    setError("");
    try {
      await post(`/api/work/${encodeURIComponent(code)}/operations/${operation.id}/comments`, { comments: value });
      onSave();
    } catch (error) {
      setError(error instanceof Error ? error.message : "No se pudo cerrar la operación.");
    } finally {
      setSaving(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void save(comments);
  }

  return <form className="operation-form operation-card" onSubmit={submit}>
    <fieldset disabled={saving}>
      <label>Observaciones de la operación
        <textarea rows={3} maxLength={2000} value={comments} onChange={(event) => setComments(event.target.value)} />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions">
        <button className="btn btn-dark" disabled={!comments.trim()}>Guardar y cerrar</button>
        <button className="btn" type="button" onClick={() => save("")}>Sin observaciones</button>
      </div>
    </fieldset>
  </form>;
}
