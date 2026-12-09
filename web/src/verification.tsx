import { useState, type FormEvent } from "react";
import { post, type Verification } from "./api";

const labels = { pending: "Sin verificar", verified: "Sin desvíos", failed: "Con desvío" };

function StateIcon({ state }: { state: Verification["state"] }) {
  if (state === "pending") return null;
  return (
    <svg className="state-icon" aria-hidden="true" viewBox="0 0 18 18">
      <path d={state === "verified" ? "M3 10l4 4 8-9" : "M9 3v7M9 15v.1"} />
    </svg>
  );
}

export function StateTag({ state }: { state: Verification["state"] }) {
  return <span className={`state-tag ${state}`}><StateIcon state={state} />{labels[state]}</span>;
}

export function VerificationResult({ item }: { item: Verification }) {
  return (
    <p>
      {item.evidence && <>{item.evidence} </>}
      <span className="muted">
        Registró: {item.checked_by}
        {item.checked_at && <>, {new Date(item.checked_at).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short" })}</>}
      </span>
    </p>
  );
}

export function VerificationForm({ item, workCode, onSave }: {
  item: Verification;
  workCode: string;
  onSave: () => void;
}) {
  const [state, setState] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setSaving(true);
    setError("");
    try {
      await post(`/api/work/${encodeURIComponent(workCode)}/verifications/${item.id}`, fields);
      onSave();
    } catch (error) {
      setError(error instanceof Error ? error.message : "No se pudo guardar el resultado.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="operation-form" onSubmit={save}>
      <fieldset disabled={saving}>
        <legend>{item.question}</legend>
        <div className="options">
          {(["verified", "failed"] as const).map((value) => (
            <label key={value}>
              <input type="radio" name="state" value={value} required checked={state === value} onChange={() => setState(value)} />
              {labels[value]}
            </label>
          ))}
        </div>
        <label>{state === "failed" ? "Qué desvío encontraste" : "Nota (opcional)"}
          <textarea name="evidence" rows={1} maxLength={2000} required={state === "failed"} />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn btn-dark" disabled={!state}>Guardar verificación</button>
      </fieldset>
    </form>
  );
}
