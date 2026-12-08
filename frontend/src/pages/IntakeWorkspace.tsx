import { Link, Navigate, useLocation, useSearchParams } from "react-router-dom";
import BatchLab from "./BatchLab";
import RequestStudio from "./RequestStudio";

export default function IntakeWorkspace() {
  const [params] = useSearchParams();
  const location = useLocation();
  if (location.pathname === "/batch-lab") {
    const uploadParams = new URLSearchParams(params);
    uploadParams.set("view", "upload");
    return (
      <Navigate
        to={{
          pathname: "/request-studio",
          search: uploadParams.toString(),
          hash: location.hash,
        }}
        state={location.state}
        replace
      />
    );
  }
  const upload = params.get("view") === "upload" || params.has("run_id");
  const run = params.get("run_id");
  const uploadPath =
    "/request-studio?view=upload" +
    (run ? "&run_id=" + encodeURIComponent(run) : "");
  return (
    <div>
      <nav
        aria-label="Request intake mode"
        className="flex flex-wrap gap-3 px-6 pt-5 md:px-10"
      >
        <Link
          to="/request-studio"
          aria-current={upload ? undefined : "page"}
          className={
            "rounded border px-4 py-2 text-sm " +
            (upload ? "border-lavender/30" : "border-mint text-mint")
          }
        >
          Describe a request
        </Link>
        <Link
          to={uploadPath}
          aria-current={upload ? "page" : undefined}
          className={
            "rounded border px-4 py-2 text-sm " +
            (upload ? "border-mint text-mint" : "border-lavender/30")
          }
        >
          Files and multiple items
        </Link>
      </nav>
      {upload ? <BatchLab /> : <RequestStudio />}
    </div>
  );
}
