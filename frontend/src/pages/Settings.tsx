import {useWorkspace} from "../workspace";
import pkg from "../../package.json";
export function Preferences() {
  const { light, toggle, min, setMin } = useWorkspace();
  return (
    <section className="panel settings">
      <h2>Workspace preferences</h2>
      <div className="listRow">
        <span>
          <b>Appearance</b>
          <small>Saved in this browser.</small>
        </span>
        <button onClick={toggle}>{light ? "Light" : "Dark"} theme</button>
      </div>
      <div className="listRow">
        <span>
          <b>Minimum observations</b>
          <small>
            Required history for the analysis and quarantine candidate check.
          </small>
        </span>
        <input
          aria-label="Minimum observations"
          type="number"
          min={2}
          value={min}
          onChange={(e) => setMin(+e.target.value)}
        />
      </div>
      <h3>Local environment</h3>
      <p>
        Dashboard v{pkg.version} · API{" "}
        {import.meta.env.VITE_API_BASE_URL || "/api (local proxy)"}
      </p>
      <p>
        Run the backend on loopback. Set FLAKEGUARD_DATA_DIR for storage and
        FLAKEGUARD_FERNET_KEY on the backend for authenticated GitHub access.
        Browser build variables are public.
      </p>
    </section>
  );
}
