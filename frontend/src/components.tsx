import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, Component } from "react";
import { motion, useReducedMotion, animate } from "framer-motion";
import { Inbox, X, AlertCircle, ArrowLeft, ArrowRight } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { useWorkspace } from "./workspace";
export const date = (s: string) =>
  new Date(s).toLocaleString(undefined, {
    timeZone: "UTC",
    timeZoneName: "short",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="emptyIcon">
        <Inbox size={19} />
      </span>
      <strong>{title}</strong>
      {children && <small>{children}</small>}
    </div>
  );
}
export function ErrorBox({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  return (
    <div role="alert" className="error">
      <AlertCircle size={16} />
      {error instanceof Error ? error.message : "Unable to load data."}{" "}
      {retry && <button onClick={retry}>Retry</button>}
    </div>
  );
}
export function Loading() {
  return (
    <div role="status" aria-label="Loading workspace" className="skeleton">
      <i />
      <i />
      <i />
    </div>
  );
}
export function BoundaryState({ children }: { children: ReactNode }) {
  const { projects, bundles, refresh } = useWorkspace();
  if (projects.error || bundles.error)
    return <ErrorBox error={projects.error || bundles.error} retry={refresh} />;
  if (!bundles.data) return <Loading />;
  return <>{children}</>;
}
export function Pill({ value }: { value: string }) {
  const tone = /fail|error|candidate|invalid/i.test(value)
    ? "red"
    : /pass|imported|ready|success/i.test(value)
      ? "green"
      : /quarant|skipp|pending/i.test(value)
        ? "amber"
        : "";
  return (
    <span className={"pill " + tone}>
      <i />
      {value.replaceAll("_", " ").toLowerCase()}
    </span>
  );
}
export function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const d = ref.current;
    const opener = document.activeElement;
    d?.showModal();
    return () => {
      d?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
      aria-label={title}
    >
      <motion.section
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
      >
        <header>
          <h2>{title}</h2>
          <button className="iconBtn" aria-label="Close dialog" onClick={close}>
            <X size={18} />
          </button>
        </header>
        {children}
      </motion.section>
    </dialog>
  );
}
export function useAction() {
  const { notify, refresh } = useWorkspace();
  return useMutation({
    mutationFn: (act: () => Promise<string>) => act(),
    onSuccess: async (msg) => {
      notify(msg);
      await refresh();
    },
  });
}
export function Paging<T>({
  items,
  render,
  size = 15,
}: {
  items: T[];
  render: (rows: T[]) => ReactNode;
  size?: number;
}) {
  const [index, set] = useState(0);
  const pages = Math.ceil(items.length / size),
    page = Math.min(index, Math.max(0, pages - 1));
  return (
    <>
      {render(items.slice(page * size, (page + 1) * size))}
      {pages > 1 && (
        <footer className="pager">
          <button
            disabled={!page}
            aria-label="Previous page"
            onClick={() => set(page - 1)}
          >
            <ArrowLeft size={15} />
          </button>
          {page + 1} / {pages}
          <button
            disabled={page + 1 >= pages}
            aria-label="Next page"
            onClick={() => set(page + 1)}
          >
            <ArrowRight size={15} />
          </button>
        </footer>
      )}
    </>
  );
}
export function Count({ value }: { value: number }) {
  const ref = useRef<HTMLSpanElement>(null),
    prev = useRef(0),
    reduced = useReducedMotion();
  useEffect(() => {
    const stop = animate(reduced ? value : prev.current, value, {
      duration: reduced ? 0 : 0.35,
      onUpdate: (n) => {
        if (ref.current)
          ref.current.textContent = Math.round(n).toLocaleString();
      },
    });
    prev.current = value;
    return () => stop.stop();
  }, [value, reduced]);
  return <span ref={ref}>{value.toLocaleString()}</span>;
}
export class ErrorBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <ErrorBox
        error={Error("Unable to display this view.")}
        retry={() => location.reload()}
      />
    ) : (
      this.props.children
    );
  }
}
