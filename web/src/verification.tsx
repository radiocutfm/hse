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

export function VerificationStub({ item, workCode, onSave }: {
  item: Verification;
  workCode: string;
  onSave: () => void;
}) {
  const [open, setOpen] = useState(false);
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

  if (item.state !== "pending") {
    return (
      <section className={`stub ${item.state}`} aria-label={`Resultado en ${item.site}`}>
        <h3 role="status"><StateIcon state={item.state} />{labels[item.state]} en {item.site}</h3>
        <VerificationResult item={item} />
      </section>
    );
  }
  return (
    <section className="stub pending" aria-label={`Verificación en ${item.site}`}>
      {!open ? <>
        <p className="stub-title">
          <svg className="pin" aria-hidden="true" viewBox="0 0 26 32">
            <path d="M13 0a13 13 0 0 1 13 13c0 9-13 19-13 19S0 22 0 13A13 13 0 0 1 13 0Zm0 8a5 5 0 1 0 0 10a5 5 0 1 0 0-10Z" />
          </svg>
          Ahora falta verificar {item.site}
        </p>
        <button className="btn btn-dark" type="button" onClick={() => setOpen(true)}>Registrar resultado</button>
      </> : (
        <form onSubmit={save}>
          <fieldset disabled={saving}>
            <legend>{item.step_id === "destino" ? "¿Cómo están el terreno y los apoyos?" : item.question}</legend>
            <div className="options">
              {(["verified", "failed"] as const).map((value) => (
                <label key={value}>
                  <input type="radio" name="state" value={value} required checked={state === value} onChange={() => setState(value)} />
                  {labels[value]}
                </label>
              ))}
            </div>
            <label>Quién lo revisó
              <input name="checked_by" required maxLength={120} />
            </label>
            <label>{state === "failed" ? "Qué encontró" : "Nota (opcional)"}
              <textarea name="evidence" rows={1} maxLength={2000} required={state === "failed"} />
            </label>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="actions">
              <button className="btn btn-dark">Guardar</button>
              <button className="link" type="button" onClick={() => { setOpen(false); setState(""); setError(""); }}>Cancelar</button>
            </div>
          </fieldset>
        </form>
      )}
    </section>
  );
}
