// Estado de espera adaptado de activity_view.tsx del cliente ACP de Fierro.
export function PendingActivity({ label }: { label: string }) {
  return <div className="pending" role="status">{label}</div>;
}
