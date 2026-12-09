import { roleLabels, type User } from "./api";
import logo from "./logo.svg";

export function Brand({ open, user, onLogout }: { open: boolean; user?: User | null; onLogout: () => void }) {
  return (
    <header className="brand">
      {/* Amanecer sobre la barda. */}
      <svg className="brand-scene" aria-hidden="true" viewBox="0 0 900 76" preserveAspectRatio="xMaxYMax slice">
        <path d="M0 50C200 36 420 58 620 44S840 38 900 44V76H0Z" fill="#ffe3c7" />
        <path d="M0 62C220 52 420 66 620 56S840 52 900 56V76H0Z" fill="#ffd0ae" />
        <circle cx="610" cy="48" r="21" fill="#fff3d9" />
        <path d="M430 76L470 62H540L560 70H630L660 46H750L775 58H900V76Z" fill="#a9bedf" />
        <path d="M500 76L530 68H650L670 74H720L745 62H850L865 68H900V76Z" fill="#7893c2" />
        <path d="M0 74C300 68 600 74 900 69V76H0Z" fill="#1f3b61" />
      </svg>
      <img src={logo} alt="" />
      <p><strong>ATS Aumentado</strong><span>Análisis de trabajo seguro asistido por IA</span></p>
      {user && <div className="brand-tools">
        <div className="identity"><b>{user.username}</b><small>{roleLabels[user.role]}</small></div>
        {open && <a className="btn" href="#">Elegir otro ATS</a>}
        <button className="btn" type="button" onClick={onLogout}>Salir</button>
      </div>}
    </header>
  );
}
