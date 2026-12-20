import { Loader2, Play, Square } from "lucide-react";
import { useBlenderSession } from "../store/session";

function basename(path: string | null | undefined) {
  if (!path) return "unsaved scene";
  const parts = path.split(/[\\/]/);
  const name = parts.pop() ?? path;
  // depot projects all save as scene.blend; the folder is the project name
  return name === "scene.blend" && parts.length ? `project ${parts.pop()}` : name;
}

/**
 * Topbar control for the interactive Blender window: what is open, and a real
 * Start / Stop button (backend: /api/v1/blender/session).
 */
export default function BlenderSessionControl() {
  const { status, error, busy, start, stop } = useBlenderSession();

  let dot = "bg-zinc-500";
  let label = "Checking Blender...";
  if (status) {
    if (status.bridge) {
      dot = "bg-emerald-500";
      label = `Blender ${status.version ?? ""}: ${basename(status.file)}${status.dirty ? " (unsaved)" : ""}`;
    } else if (status.starting) {
      dot = "bg-amber-500 animate-pulse";
      label = "Blender starting...";
    } else if (!status.installed) {
      dot = "bg-red-500";
      label = "Blender not installed";
    } else {
      dot = "bg-zinc-500";
      label = "Blender not running";
    }
  }

  return (
    <div className="flex items-center gap-3 min-w-0" data-testid="blender-session">
      <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${dot}`} />
      <span
        className="text-sm font-medium truncate max-w-[22rem]"
        title={error ?? status?.file ?? status?.executable ?? ""}
        data-testid="blender-session-label"
      >
        {label}
      </span>
      {error && <span className="text-xs text-red-400 truncate max-w-[16rem]">{error}</span>}
      {status && !status.bridge && status.installed && (
        <button
          type="button"
          onClick={() => void start()}
          disabled={busy || status.starting}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium bg-primary text-primary-foreground rounded-md hover:bg-primary/90 disabled:opacity-60 transition-colors"
          data-testid="blender-start"
        >
          {busy || status.starting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
          Start Blender
        </button>
      )}
      {status?.started_here && status.bridge && (
        <button
          type="button"
          onClick={() => {
            if (!status.dirty || window.confirm("Blender has unsaved changes. Close it anyway and lose them?"))
              void stop();
          }}
          disabled={busy}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium bg-secondary text-secondary-foreground rounded-md hover:bg-secondary/80 disabled:opacity-60 transition-colors"
          title="Close the Blender window started from here"
          data-testid="blender-stop"
        >
          <Square className="w-4 h-4" />
          Close
        </button>
      )}
    </div>
  );
}
