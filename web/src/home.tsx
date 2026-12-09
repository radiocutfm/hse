import { useEffect, useState } from "react";
import type { WorkSummary } from "./api";
import { StateTag } from "./verification";

export function RevisionBadge({ number }: { number?: number | null }) {
  return (
    <span key={number} className={`revision${(number ?? 1) > 1 ? " changed" : ""}`}>
      <svg aria-hidden="true" viewBox="0 0 16 20"><path d="M10 1H3a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V6ZM10 1v5h5M5 11h6M5 15h4" /></svg>
      ATS revisión {number}
    </span>
  );
}

export function Home() {
  const [works, setWorks] = useState<WorkSummary[]>();
  const [error, setError] = useState(false);

  useEffect(() => {
    fetch("/api/works")
      .then((response) => {
        if (!response.ok) throw new Error();
        return response.json();
      })
      .then((result) => setWorks(result.works))
      .catch(() => setError(true));
  }, []);

  return (
    <section className="home">
      <h1>¿Con qué ATS trabajamos hoy?</h1>
      {error && <p className="error" role="alert">No se pudo cargar la lista de trabajos.</p>}
      {!works && !error && <p role="status">Cargando trabajos…</p>}
      <ul>{works?.map((work) => (
        <li key={work.code}>
          <a href={`#${work.code}`}>
            <RevisionBadge number={work.revision} />
            <h2>{work.task}</h2>
            <p>{work.scope}</p>
            {(work.site || work.state) && <p className="destination-status">
              {work.site && <>Descarga <strong>{work.site}</strong></>} {work.state && <StateTag state={work.state} />}
            </p>}
            <span className="open" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 12h14M12 5l7 7-7 7" /></svg></span>
          </a>
        </li>
      ))}</ul>
    </section>
  );
}
