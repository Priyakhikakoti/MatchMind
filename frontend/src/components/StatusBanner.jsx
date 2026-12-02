export default function StatusBanner({ type = "info", message }) {
  if (!message) return null;
  return <div className={`banner ${type}`}>{message}</div>;
}
