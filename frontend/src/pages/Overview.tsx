import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, MessageSquarePlus, ScanLine } from "lucide-react";
import { useRequests } from "@/api/hooks";
import { IndustrialHero } from "@/components/media/IndustrialHero";
import { MaterialBand } from "@/components/media/MaterialBand";
import { VISUALS } from "@/components/media/assets";
import { useAuth } from "@/auth";
import { useMainScroll } from "@/components/Shell";
import { Pagination, RequirementsTable } from "@/components/Workflow";
import { LoadingBlock, ErrorBlock } from "@/components/ui";
export default function Overview() {
  const { identity } = useAuth();
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const requests = useRequests({ order: "newest", limit: 8, offset, search });
  return (
    <div>
      <IndustrialHero scrollRef={useMainScroll()} />
      <section className="overview-actions" aria-label="Workspace shortcuts">
        {[
          {
            to: "/request-studio",
            icon: MessageSquarePlus,
            title: "Start a request",
            copy: "Describe one item or upload several request lines.",
            step: "01",
          },
          {
            to: "/decision-xray",
            icon: ScanLine,
            title: "Follow the evidence",
            copy: "Explore the matching, policy and supplier behind a decision.",
            step: "03",
          },
        ].map(({ to, icon: Icon, title, copy, step }) => (
          <Link to={to} key={to} className="overview-action">
            <div className="overview-action-top">
              <Icon size={21} strokeWidth={1.5} aria-hidden="true" />
              <span className="num">{step}</span>
            </div>
            <h2>
              {title}
              <ArrowUpRight size={19} aria-hidden="true" />
            </h2>
            <p>{copy}</p>
          </Link>
        ))}
      </section>
      <MaterialBand
        asset={VISUALS.gears}
        statement="Steel becomes a requirement. A requirement becomes a decision."
        caption="EVERY LINE BELOW CARRIES ITS OWN EVIDENCE TRAIL"
        vertical="SCROLL TO THE WORK QUEUE"
        height={196}
      />
      <section className="paper-texture px-6 py-10 text-ink md:px-10">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="eyebrow">REQUEST HISTORY</div>
            <h2 className="font-display mt-3 text-[clamp(28px,4vw,40px)]">
              Purchase requests
            </h2>
          </div>
          {identity?.role !== "requester" ? (
            <Link to="/inbox" className="text-ultra underline">
              Open buyer inbox
            </Link>
          ) : null}
        </div>
        <label className="field mb-5 max-w-lg">
          Search purchase requests
          <input
            value={search}
            maxLength={200}
            onChange={(event) => {
              setSearch(event.target.value);
              setOffset(0);
            }}
          />
        </label>
        {requests.isPending ? (
          <LoadingBlock />
        ) : requests.error ? (
          <ErrorBlock error={requests.error} />
        ) : (
          <>
            <RequirementsTable items={requests.data?.items ?? []} />
            <Pagination
              page={requests.data}
              onChange={setOffset}
              pending={requests.isFetching}
            />
          </>
        )}
      </section>
    </div>
  );
}
