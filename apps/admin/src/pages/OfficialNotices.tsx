import { FormEvent, type ChangeEvent, useEffect, useState } from "react";
import { API_BASE } from "../lib/config";
import { useAuth } from "../lib/auth";
import { getRefCategories, getRefDepartments, getRefTalukas } from "../lib/api";
import type { RefCategory, RefDepartment, RefTaluka } from "../lib/types";

type Notice = {
  notice_id: string;
  run_id: string;
  title: string;
  status: string;
  source_url?: string;
  notice_type?: string;
  summary_en?: string;
  citizen_next_steps: string[];
  department_ids: string[];
  category_ids: string[];
  taluka_scope: string[];
  effective_from?: string;
  valid_until?: string;
  match_terms?: string[];
  auto_resolve_eligible?: boolean;
  can_delete?: boolean;
};
type Run = {
  run_id: string;
  trigger: string;
  status: string;
  has_upload?: boolean;
  summary?: {
    counts?: Record<string, number>;
    sources?: { source_id: string; status: string; error?: string }[];
  };
};
type Workspace = {
  notices: Notice[];
  runs: Run[];
  sources: { source_id: string; issuer: string }[];
  department_publication_available?: boolean;
  department_publication_areas?: string[] | null;
};
type NoticeReference = {
  categories: RefCategory[];
  departments: RefDepartment[];
  talukas: RefTaluka[];
};
const label = (value: string) => value.toLowerCase().replace(/_/g, " ");
const split = (value: FormDataEntryValue | null) =>
  String(value ?? "")
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
const selected = (data: FormData, name: string) =>
  data.getAll(name).map(String).filter(Boolean);
const typeNames: Record<string, string> = {
  OUTAGE_NOTICE: "Service interruption",
  SCHEDULE_ROUTINE: "Service schedule",
  POLICY_CHANGE: "Rule change",
  FRAUD_ALERT: "Fraud warning",
};
const dateInIndia = (value: string) =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(value));
const types = [
  "OUTAGE_NOTICE",
  "SCHEDULE_ROUTINE",
  "POLICY_CHANGE",
  "FRAUD_ALERT",
];

function ScopeFields({
  reference,
  initial,
  department,
  area,
  allowedAreas,
}: {
  reference?: NoticeReference;
  initial?: Pick<Notice, "department_ids" | "category_ids" | "taluka_scope">;
  department?: string | null;
  area?: string | null;
  allowedAreas?: string[] | null;
}) {
  const [departments, setDepartments] = useState<string[]>(
    department ? [department] : (initial?.department_ids ?? []),
  );
  const [categories, setCategories] = useState<string[]>(
    initial?.category_ids ?? [],
  );
  const [areas, setAreas] = useState<string[]>(
    area ? [area] : (initial?.taluka_scope ?? []),
  );
  const availableCategories =
    reference?.categories.filter((item) =>
      departments.includes(item.department_id),
    ) ?? [];
  function changeDepartments(event: ChangeEvent<HTMLSelectElement>) {
    const values = Array.from(
      event.currentTarget.selectedOptions,
      (option) => option.value,
    );
    setDepartments(values);
    setCategories((current) =>
      current.filter((id) =>
        reference?.categories.some(
          (item) =>
            item.category_id === id && values.includes(item.department_id),
        ),
      ),
    );
  }
  function changeAreas(event: ChangeEvent<HTMLSelectElement>) {
    const values = Array.from(
      event.currentTarget.selectedOptions,
      (option) => option.value,
    );
    setAreas(
      values.includes("ALL")
        ? areas.includes("ALL") && values.length > 1
          ? values.filter((value) => value !== "ALL")
          : ["ALL"]
        : values,
    );
  }
  return (
    <>
      {department ? (
        <div className="desk-field">
          <span>Department</span>
          <strong>
            {reference?.departments.find(
              (item) => item.department_id === department,
            )?.department_name ?? "Your department"}
          </strong>
          <input type="hidden" name="departments" value={department} />
        </div>
      ) : (
        <label className="desk-field">
          Departments
          <select
            name="departments"
            multiple
            required
            value={departments}
            onChange={changeDepartments}
            size={4}
            style={{ minHeight: 112 }}
          >
            {reference?.departments.map((item) => (
              <option key={item.department_id} value={item.department_id}>
                {item.department_name}
              </option>
            ))}
          </select>
          <small>Select one or more departments.</small>
        </label>
      )}
      <label className="desk-field">
        Categories
        <select
          name="categories"
          multiple
          required
          value={categories}
          onChange={(event) =>
            setCategories(
              Array.from(
                event.currentTarget.selectedOptions,
                (option) => option.value,
              ),
            )
          }
          size={4}
          style={{ minHeight: 112 }}
          disabled={!departments.length}
        >
          {availableCategories.map((item) => (
            <option key={item.category_id} value={item.category_id}>
              {item.label}
            </option>
          ))}
        </select>
        <small>
          {departments.length
            ? "Select one or more categories."
            : "Choose a department first."}
        </small>
      </label>
      {area ? (
        <div className="desk-field">
          <span>Area</span>
          <strong>
            {reference?.talukas.find((item) => item.taluka_id === area)
              ?.taluka_name ?? "Your assigned area"}
          </strong>
          <input type="hidden" name="talukas" value={area} />
        </div>
      ) : (
        <label className="desk-field">
          Areas
          <select
            name="talukas"
            multiple
            required
            value={areas}
            onChange={changeAreas}
            size={4}
            style={{ minHeight: 112 }}
          >
            {!allowedAreas && <option value="ALL">All areas</option>}
            {reference?.talukas.filter(item => !allowedAreas || allowedAreas.includes(item.taluka_id)).map((item) => (
              <option key={item.taluka_id} value={item.taluka_id}>
                {item.taluka_name}
              </option>
            ))}
          </select>
          <small>{allowedAreas ? "Select the areas covered by this notice." : "Select specific areas or All areas."}</small>
        </label>
      )}
    </>
  );
}

export default function OfficialNotices() {
  const { session } = useAuth();
  const token = session?.token;
  const departmentDesk = session?.role === "OFFICER";
  const [data, setData] = useState<Workspace>();
  const [revision, setRevision] = useState(0);
  const [notice, setNotice] = useState<Notice>();
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const [feed, setFeed] = useState("");
  const [unavailable, setUnavailable] = useState(false);
  const [reference, setReference] = useState<NoticeReference>();
  const [referenceError, setReferenceError] = useState(false);
  const [referenceLoading, setReferenceLoading] = useState(true);
  const queued = data?.runs.some((run) =>
    ["QUEUED", "RUNNING"].includes(run.status),
  );

  useEffect(() => {
    let active = true;
    setReferenceLoading(true);
    setReferenceError(false);
    Promise.all([getRefCategories(), getRefDepartments(), getRefTalukas()])
      .then(([categories, departments, talukas]) => {
        if (!active) return;
        if (!categories.length || !departments.length || !talukas.length)
          throw new Error("Reference choices unavailable");
        setReference({ categories, departments, talukas });
      })
      .catch(() => {
        if (active) setReferenceError(true);
      })
      .finally(() => {
        if (active) setReferenceLoading(false);
      });
    return () => {
      active = false;
    };
  }, [revision]);

  useEffect(() => {
    const controller = new AbortController();
    if (!token) return;
    fetch(API_BASE + "/api/officer/official-notices", {
      headers: { Authorization: "Bearer " + token },
      signal: controller.signal,
    })
      .then(async (response) => {
        const body = await response.json();
        if (
          response.status === 404 &&
          body.detail === "Official notices are disabled"
        ) {
          setUnavailable(true);
          setError("");
          return;
        }
        if (!response.ok)
          throw new Error(body.detail || "Could not load official notices.");
        setUnavailable(false);
        setData(body);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message);
      });
    return () => controller.abort();
  }, [token, revision]);

  useEffect(() => {
    if (!queued) return;
    const timer = window.setInterval(
      () => setRevision((value) => value + 1),
      3000,
    );
    return () => window.clearInterval(timer);
  }, [queued]);

  async function action(path: string, body?: FormData | object, method: "POST" | "DELETE" = "POST") {
    if (!token) return;
    setWorking(true);
    setError("");
    setFeedback("");
    try {
      const headers = new Headers({ Authorization: "Bearer " + token });
      if (body && !(body instanceof FormData))
        headers.set("Content-Type", "application/json");
      const response = await fetch(
        API_BASE + "/api/officer/official-notices" + path,
        {
          method,
          headers,
          body:
            body instanceof FormData
              ? body
              : body
                ? JSON.stringify(body)
                : undefined,
        },
      );
      const result = await response.json();
      if (!response.ok)
        throw new Error(
          typeof result.detail === "string"
            ? result.detail
            : "Check the notice fields.",
        );
      setFeedback(
        method === "DELETE" ? "Notice deleted." : result.run_id
          ? `Circular ${label(result.status)}.`
          : `Notice ${label(result.status)}.`,
      );
      setNotice(undefined);
      setRevision((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Notice action failed.");
    } finally {
      setWorking(false);
    }
  }

  function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!notice) return;
    const data = new FormData(event.currentTarget);
    const decision =
      (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") ||
      "APPROVE";
    if (
      decision === "APPROVE" &&
      (referenceLoading || referenceError || !reference)
    )
      return;
    const summary =
      decision === "APPROVE"
        ? {
            is_citizen_relevant: true,
            confidence: 1,
            title: data.get("title"),
            notice_type: data.get("type"),
            summary_en: data.get("summary"),
            citizen_next_steps: String(data.get("steps") || "")
              .split("\n")
              .map((item) => item.trim())
              .filter(Boolean),
            department_ids: selected(data, "departments"),
            category_ids: selected(data, "categories"),
            taluka_scope: selected(data, "talukas"),
            effective_from: data.get("from"),
            valid_until: data.get("until"),
          }
        : undefined;
    void action("/" + notice.notice_id + "/review", {
      decision,
      reason: data.get("reason"),
      summary,
    });
  }

  function submitNotice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    if (
      !session?.department_id ||
      referenceLoading ||
      referenceError ||
      !reference
    )
      return;
    const request = {
      source_url: String(data.get("source") ?? "").trim() || null,
      match_terms: split(data.get("terms")),
      summary: {
        is_citizen_relevant: true,
        confidence: 1,
        title: data.get("title"),
        notice_type: data.get("type"),
        department_ids: [session.department_id],
        category_ids: selected(data, "categories"),
        taluka_scope: selected(data, "talukas"),
        summary_en: data.get("summary"),
        citizen_next_steps: String(data.get("steps") || "")
          .split("\n")
          .map((line) => line.trim())
          .filter(Boolean),
        effective_from: data.get("from"),
        valid_until: data.get("until"),
      },
    };
    const file = data.get("file");
    if (file instanceof File && file.size) {
      const upload = new FormData();
      upload.set("notice", JSON.stringify(request));
      upload.set("file", file);
      void action("/department/upload", upload);
    } else {
      void action("/department", request);
    }
  }

  async function download(runId: string) {
    try {
      const response = await fetch(
        API_BASE + "/api/officer/official-notices/runs/" + runId + "/upload",
        {
          headers: { Authorization: "Bearer " + token },
        },
      );
      if (!response.ok) throw new Error("Circular download unavailable.");
      const href = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = href;
      link.download = "circular";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(href), 1000);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Circular download failed.",
      );
    }
  }

  return (
    <>
      <header className="desk-workspace-heading">
        <h1>{departmentDesk ? "Department notices" : "Official notices"}</h1>
      </header>
      {error && (
        <p className="desk-notice" role="alert">
          {error}
        </p>
      )}
      {feedback && (
        <p className="desk-notice" role="status">
          {feedback}
        </p>
      )}
      {unavailable ? (
        <section className="desk-card">
          <h2>Notices are not enabled</h2>
          <p>This deployment is not accepting notice uploads.</p>
          <button onClick={() => setRevision((value) => value + 1)}>
            Check again
          </button>
        </section>
      ) : (
        <>
          {!data && !error && (
            <p role="status" className="console-loading">
              Loading notices…
            </p>
          )}
          {referenceError && (
            <p className="desk-notice" role="alert">
              Department and area choices are unavailable.{" "}
              <button onClick={() => setRevision((value) => value + 1)}>
                Retry choices
              </button>
            </p>
          )}
          <div className="desk-split desk-notice-layout">
            {departmentDesk &&
            data?.department_publication_available === false ? (
              <section className="desk-card">
                <h2>Publish a department notice</h2>
                <p>
                  Publishing is unavailable on this server.
                </p>
                <button onClick={() => setRevision((value) => value + 1)}>
                  Check again
                </button>
              </section>
            ) : departmentDesk ? (
              <section className="desk-card">
                <h2>Publish a department notice</h2>
                <form className="desk-dialog" onSubmit={submitNotice}>
                  <label className="desk-field">
                    Title
                    <input name="title" required maxLength={300} />
                  </label>
                  <label className="desk-field">
                    Official notice link (optional)
                    <input name="source" type="url" />
                    <small>Leave blank to publish without an AI citation.</small>
                  </label>
                  <label className="desk-field">
                    Circular (optional)
                    <input name="file" type="file" accept=".pdf,.txt" />
                  </label>
                  <label className="desk-field">
                    Type
                    <select name="type">
                      {types.map((type) => (
                        <option key={type} value={type}>
                          {typeNames[type]}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="desk-field">
                    Summary
                    <textarea name="summary" required maxLength={1200} />
                  </label>
                  <label className="desk-field">
                    Citizen next steps, one per line
                    <textarea name="steps" required />
                  </label>
                  <ScopeFields
                    reference={reference}
                    department={session?.department_id}
                    area={session?.taluka_scope ?? (data?.department_publication_areas?.length === 1 ? data.department_publication_areas[0] : undefined)}
                    allowedAreas={data?.department_publication_areas}
                  />
                  <label className="desk-field">
                    Matching phrases, separated by commas
                    <input
                      name="terms"
                      placeholder="planned power cut, power restoration time"
                      required
                    />
                  </label>
                  <label className="desk-field">
                    Effective date
                    <input name="from" type="date" required />
                  </label>
                  <label className="desk-field">
                    Last valid date
                    <input name="until" type="date" required />
                  </label>
                  <button
                    className="desk-primary"
                    disabled={
                      working ||
                      !data ||
                      referenceLoading ||
                      referenceError ||
                      !reference
                    }
                  >
                    Publish notice
                  </button>
                </form>
              </section>
            ) : (
              <section className="desk-card">
                <h2>Add a notice</h2>
                {data && !data.sources?.length ? (
                  <p>
                    No official feeds are registered. You can upload a circular
                    for review.
                  </p>
                ) : (
                  <div className="desk-actions">
                    <label className="desk-field">
                      Official feed
                      <select
                        value={feed}
                        onChange={(event) => setFeed(event.target.value)}
                      >
                        <option value="">Select a department feed</option>
                        {data?.sources?.map((source) => (
                          <option
                            key={source.source_id}
                            value={source.source_id}
                          >
                            {source.issuer}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button
                      disabled={working || !feed}
                      onClick={() => void action("/sync", { source_id: feed })}
                    >
                      Check for notices
                    </button>
                    <button
                      disabled={working}
                      onClick={() => setRevision((value) => value + 1)}
                    >
                      Refresh
                    </button>
                  </div>
                )}
                <form
                  className="desk-dialog"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void action("/uploads", new FormData(event.currentTarget));
                  }}
                >
                  <h3>Upload a circular</h3>
                  <label className="desk-field">
                    Title
                    <input name="title" required maxLength={300} />
                  </label>
                  <label className="desk-field">
                    PDF or text
                    <input
                      name="file"
                      type="file"
                      accept=".pdf,.txt"
                      required
                    />
                  </label>
                  <button
                    className={notice ? undefined : "desk-primary"}
                    disabled={working}
                  >
                    Upload circular
                  </button>
                </form>
                <h3>Recent uploads and checks</h3>
                {data?.runs.map((run) => (
                  <details key={run.run_id} className="desk-secondary-task">
                    <summary>
                      {label(run.trigger)} · {label(run.status)}
                    </summary>

                    {Object.entries(run.summary?.counts || {}).map(
                      ([name, count]) => (
                        <p key={name}>
                          {label(name)} · {count}
                        </p>
                      ),
                    )}
                    {run.summary?.sources?.map((source) => (
                      <p key={source.source_id}>
                        {data.sources.find(
                          (item) => item.source_id === source.source_id,
                        )?.issuer ?? "Official source"}{" "}
                        · {label(source.status)}
                      </p>
                    ))}
                  </details>
                ))}
              </section>
            )}
            <section className="desk-card">
              <h2>{departmentDesk ? "Published notices for your department" : "Notices"}</h2>
              {data?.notices.length === 0 && <p>No notices yet.</p>}
              {data?.notices.map((item) => (
                <article className="desk-small-row" key={item.notice_id}>
                  <div>
                    <strong>{item.title}</strong>
                    <p>
                      {item.status === "REVOKED" ? "withdrawn" : label(item.status)}
                      {item.auto_resolve_eligible
                        ? " · Can answer matching enquiries"
                        : ""}
                    </p>
                    {departmentDesk && item.summary_en && <p>{item.summary_en}</p>}
                    {departmentDesk && item.source_url?.startsWith("https://") && <a href={item.source_url} target="_blank" rel="noreferrer">View official notice</a>}
                  </div>
                  {departmentDesk && item.can_delete && (
                    <button type="button" disabled={working} aria-label={`Delete ${item.title}`} onClick={() => {
                      if (window.confirm(`Delete “${item.title}”? It will be withdrawn immediately.`)) {
                        void action("/department/" + item.notice_id, undefined, "DELETE");
                      }
                    }}>Delete</button>
                  )}
                  {!departmentDesk &&
                    [
                      "PENDING_REVIEW",
                      "NEEDS_MANUAL_SUMMARY",
                      "ACTIVE",
                      "SCHEDULED",
                    ].includes(item.status) && (
                      <button
                        disabled={working}
                        onClick={() => setNotice(item)}
                      >
                        {["ACTIVE", "SCHEDULED"].includes(item.status)
                          ? "Manage"
                          : "Review"}
                      </button>
                    )}
                </article>
              ))}
              {notice && (
                <form
                  key={notice.notice_id}
                  className="desk-dialog"
                  onSubmit={review}
                >
                  <h3>{notice.title}</h3>
                  {notice.source_url && (
                    <a
                      href={notice.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Open source
                    </a>
                  )}
                  {data?.runs.some(
                    (run) => run.run_id === notice.run_id && run.has_upload,
                  ) && (
                    <button
                      type="button"
                      onClick={() => void download(notice.run_id)}
                    >
                      Download circular
                    </button>
                  )}
                  {!["ACTIVE", "SCHEDULED"].includes(notice.status) && (
                    <>
                      <label className="desk-field">
                        Title
                        <input
                          name="title"
                          defaultValue={notice.title}
                          required
                          maxLength={300}
                        />
                      </label>
                      <div className="desk-field">
                        <label htmlFor="official-notice-type">Type</label>
                        <select
                          id="official-notice-type"
                          name="type"
                          defaultValue={notice.notice_type}
                        >
                          {types.map((type) => (
                            <option key={type} value={type}>
                              {typeNames[type]}
                            </option>
                          ))}
                        </select>
                      </div>
                      <label className="desk-field">
                        Summary
                        <textarea
                          name="summary"
                          required
                          maxLength={1200}
                          defaultValue={notice.summary_en}
                        />
                      </label>
                      <label className="desk-field">
                        Next steps, one per line
                        <textarea
                          name="steps"
                          defaultValue={notice.citizen_next_steps.join("\n")}
                        />
                      </label>
                      <ScopeFields reference={reference} initial={notice} />
                      {!!notice.match_terms?.length && (
                        <>
                          <p>
                            Matching phrases · {notice.match_terms.join(", ")}
                          </p>
                        </>
                      )}
                      <label className="desk-field">
                        Effective date
                        <input
                          name="from"
                          type="date"
                          required
                          defaultValue={
                            notice.effective_from
                              ? dateInIndia(notice.effective_from)
                              : undefined
                          }
                        />
                      </label>
                      <label className="desk-field">
                        Last valid date
                        <input
                          name="until"
                          type="date"
                          required
                          defaultValue={
                            notice.valid_until
                              ? dateInIndia(
                                  new Date(
                                    Date.parse(notice.valid_until) - 1000,
                                  ).toISOString(),
                                )
                              : undefined
                          }
                        />
                      </label>
                    </>
                  )}
                  <label className="desk-field">
                    Decision reason
                    <textarea name="reason" required maxLength={300} />
                  </label>
                  <div className="desk-actions">
                    {["ACTIVE", "SCHEDULED"].includes(notice.status) ? (
                      <button disabled={working} value="REVOKE">
                        Revoke
                      </button>
                    ) : (
                      <>
                        <button
                          disabled={
                            working ||
                            referenceLoading ||
                            referenceError ||
                            !reference
                          }
                          value="APPROVE"
                          className="desk-primary"
                        >
                          Approve notice
                        </button>
                        <button
                          disabled={working}
                          value="REJECT"
                          formNoValidate
                        >
                          Reject notice
                        </button>
                      </>
                    )}
                    <button type="button" onClick={() => setNotice(undefined)}>
                      Cancel
                    </button>
                  </div>
                </form>
              )}
            </section>
          </div>
        </>
      )}
    </>
  );
}
