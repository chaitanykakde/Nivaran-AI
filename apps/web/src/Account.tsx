import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  ShieldCheck,
  Mail,
  RefreshCw,
  Check,
  Eye,
  EyeOff,
} from "lucide-react";
import { Account as Session, api, CaseStatus, caseId } from "./api";
import { Lang, translator, local } from "./i18n";
import { Notice, Skeleton, useTask, readable } from "./shared";
export function Auth({
  lang,
  onAuth,
  anonymous,
}: {
  lang: Lang;
  onAuth: (a: Session) => void;
  anonymous: () => void;
}) {
  const t = translator(lang);
  const [mode, setMode] = useState<
    "login" | "signup" | "reset" | "reset-confirm"
  >("login");
  const [params] = useSearchParams();
  const [message, setMessage] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const task = useTask();
  const navigate = useNavigate();
  const token = params.get("reset_token") || params.get("token") || "";
  useEffect(() => {
    if (params.get("reset_token")) setMode("reset-confirm");
  }, [params]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    await task.run(async () => {
      const email = String(form.get("email") || "").trim(),
        password = String(form.get("password") || "");
      if (mode === "reset") {
        await api.request("/api/citizen/password-reset/request", { email });
        setMessage(
          "If an account exists, you will receive password reset instructions.",
        );
        return;
      }
      if (mode === "reset-confirm") {
        await api.request("/api/citizen/password-reset/confirm", {
          token: String(form.get("token")),
          new_password: password,
        });
        setMessage("Password updated. You can sign in now.");
        setMode("login");
        return;
      }
      const account = await api.login(
        email,
        password,
        mode === "signup"
          ? {
              full_name: String(form.get("full_name") ?? "").trim(),
              mobile_number: String(form.get("mobile_number") ?? "").trim(),
            }
          : undefined,
      );
      onAuth(account);
      navigate("/report");
    });
  }
  return (
    <main className="wrap auth-layout">
      <section>
        <p className="eyebrow">NANDED · CITIZEN SERVICES</p>
        <h1>
          {local(
            lang,
            "Your citizen account.",
            "आपकी आवाज़। समाधान की स्पष्ट राह।",
            "तुमचा आवाज. निराकरणाची स्पष्ट वाट.",
          )}
        </h1>
        <p>
          {local(
            lang,
            "Sign in to keep your requests together and receive verified email updates. You can also report a concern anonymously.",
            "अपनी शिकायतें एक जगह रखने और ईमेल अपडेट के लिए साइन इन करें। गुमनाम शिकायत भी दर्ज कर सकते हैं।",
            "तक्रारी एकत्र ठेवण्यासाठी व ईमेल अपडेटसाठी साइन इन करा. निनावी तक्रारही नोंदवू शकता.",
          )}
        </p>
        <ul className="auth-benefits">
          {[
            local(
              lang,
              "Keep your reports in one place",
              "अपनी शिकायतें एक जगह रखें",
              "तुमच्या तक्रारी एकाच ठिकाणी ठेवा",
            ),
            local(
              lang,
              "Follow each case as it progresses",
              "हर शिकायत की प्रगति देखें",
              "प्रत्येक तक्रारीची प्रगती पाहा",
            ),
            local(
              lang,
              "Receive updates after verifying your email",
              "ईमेल सत्यापित करके अपडेट पाएँ",
              "ईमेल पडताळल्यानंतर अपडेट मिळवा",
            ),
          ].map((benefit) => (
            <li key={benefit}>
              <Check aria-hidden="true" />
              {benefit}
            </li>
          ))}
        </ul>
        <button className="button secondary" onClick={anonymous}>
          <ShieldCheck size={20} />
          {t("anonymous")}
          <ArrowRight size={18} />
        </button>
        <p className="caption">
          Keep the receipt for an anonymous report. It is needed to confirm or
          dispute a resolution.
        </p>
      </section>
      <section className="panel">
        <div className="tabs">
          <button
            aria-pressed={mode === "login"}
            onClick={() => {
              setMode("login");
              task.setError("");
            }}
          >
            {t("signIn")}
          </button>
          <button
            aria-pressed={mode === "signup"}
            onClick={() => {
              setMode("signup");
              task.setError("");
            }}
          >
            {t("signUp")}
          </button>
        </div>
        <h2 key={mode}>
          {mode === "signup"
            ? t("signUp")
            : mode === "reset"
              ? "Reset password"
              : mode === "reset-confirm"
                ? "Choose a new password"
                : t("signIn")}
        </h2>
        <form onSubmit={submit} aria-busy={task.busy}>
          {mode === "signup" && (
            <>
              <label>
                {local(lang, "Full name", "पूरा नाम", "पूर्ण नाव")}
                <input
                  name="full_name"
                  autoComplete="name"
                  required
                  maxLength={120}
                />
              </label>
              <label>
                {local(lang, "Mobile number", "मोबाइल नंबर", "मोबाईल क्रमांक")}
                <input
                  name="mobile_number"
                  type="tel"
                  autoComplete="tel"
                  required
                  maxLength={32}
                />
              </label>
              <p className="caption">
                {local(
                  lang,
                  "Your assigned officer can use these details to follow up on a regular complaint. They stay hidden on anonymous or protected complaints.",
                  "सामान्य शिकायत पर संबंधित अधिकारी इन विवरणों से आपसे संपर्क कर सकते हैं। गुमनाम या संरक्षित शिकायतों पर ये छिपे रहते हैं।",
                  "सामान्य तक्रारीसाठी संबंधित अधिकारी या तपशीलांवरून तुमच्याशी संपर्क करू शकतात. निनावी किंवा संरक्षित तक्रारींसाठी ते लपवले जातात.",
                )}
              </p>
            </>
          )}
          {mode !== "reset-confirm" && (
            <label>
              {t("email")}
              <input
                name="email"
                type="email"
                autoComplete="email"
                required
                maxLength={254}
              />
            </label>
          )}
          {mode === "reset-confirm" && (
            <label>
              Reset token
              <input name="token" defaultValue={token} required />
            </label>
          )}
          {mode !== "reset" && (
            <label htmlFor="citizen-password">
              {t("password")}
              <span className="password-field">
                <input
                  id="citizen-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  required
                  minLength={mode === "login" ? 1 : 8}
                />
                <button
                  type="button"
                  aria-label={
                    showPassword
                      ? local(
                          lang,
                          "Hide password",
                          "पासवर्ड छिपाएँ",
                          "पासवर्ड लपवा",
                        )
                      : local(
                          lang,
                          "Show password",
                          "पासवर्ड दिखाएँ",
                          "पासवर्ड दाखवा",
                        )
                  }
                  aria-pressed={showPassword}
                  onClick={() => setShowPassword((value) => !value)}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </span>
            </label>
          )}
          {mode === "signup" && (
            <p className="caption">
              Use at least 8 characters, including letters and a number. You may
              need to verify your email.
            </p>
          )}
          {task.error && <Notice>{task.error}</Notice>}
          {message && (
            <p role="status" className="notice">
              {message}
            </p>
          )}
          <button className="button primary" disabled={task.busy}>
            {task.busy
              ? "Please wait…"
              : mode === "login"
                ? t("signIn")
                : mode === "signup"
                  ? t("signUp")
                  : mode === "reset"
                    ? "Send reset instructions"
                    : "Update password"}
            <ArrowRight size={18} />
          </button>
        </form>
        <button
          className="text-button"
          onClick={() => {
            setMode("reset");
            setMessage("");
            task.setError("");
          }}
        >
          Forgot password?
        </button>
        {mode === "reset" && (
          <button
            className="text-button"
            onClick={() => setMode("reset-confirm")}
          >
            I have a reset token
          </button>
        )}
      </section>
    </main>
  );
}
export default function MyCases({ lang }: { lang: Lang }) {
  const t = translator(lang);
  const pageSize = 10;
  const [items, setItems] = useState<CaseStatus[]>([]);
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [drafts, setDrafts] = useState<Awaited<ReturnType<typeof api.accountDrafts>>["drafts"]>([]);
  const [draftError, setDraftError] = useState(false);
  const [verified, setVerified] = useState(false);
  const [message, setMessage] = useState("");
  const task = useTask();
  const action = useTask();
  const more = useTask();
  function load() {
    return task.run(async () => {
      const [cases, me, saved] = await Promise.all([
        api.cases(pageSize), api.me(), api.accountDrafts().catch(() => null),
      ]);
      setItems(cases.grievances);
      setOffset(cases.grievances.length);
      setTotal(cases.total);
      setVerified(me.is_verified);
      setDraftError(saved === null);
      if (saved) setDrafts(saved.drafts);
    });
  }
  function loadMore() {
    return more.run(async () => {
      const page = await api.cases(pageSize, offset);
      setTotal(page.total);
      setOffset(page.grievances.length ? offset + page.grievances.length : page.total);
      setItems(current => [...new Map([...current, ...page.grievances].map(item => [item.grievance_id, item])).values()]);
    });
  }
  useEffect(() => {
    void load();
  }, []);
  return (
    <main className="wrap workspace">
      <div className="section-heading">
        <div>
          <p className="eyebrow">YOUR CITIZEN ACCOUNT</p>
          <h1>{t("cases")}</h1>
        </div>
        <button
          className="button secondary"
          onClick={() => void load()}
          disabled={task.busy || more.busy || action.busy}
        >
          <RefreshCw size={18} />
          Refresh
        </button>
      </div>
      <div className="notice">
        <Mail size={21} />
        <div>
          {verified
            ? "Your email is verified for case updates."
            : "Verify your email for status and resolution updates on account-linked grievances."}
          {!verified && (
            <button
              className="text-button"
              disabled={action.busy || more.busy || task.busy}
              onClick={() =>
                void action.run(async () => {
                  await api.request(
                    "/api/citizen/verify-email/request",
                    {},
                    { auth: true },
                  );
                  setMessage("Check your inbox for a verification link.");
                })
              }
            >
              Send verification email
            </button>
          )}
        </div>
      </div>
      {task.error && <Notice>{task.error}</Notice>}
      {action.error && <Notice>{action.error}</Notice>}
      {message && <p role="status">{message}</p>}
      {draftError && <Notice>Could not load saved reports. Refresh to try again.</Notice>}
      {!!drafts.length && <section className="case-list" aria-label="Unfinished reports">
        <h2>Unfinished reports</h2>
        {drafts.map(draft => <Link className="case-row" key={draft.draft_id}
          to={`/report?draft=${encodeURIComponent(draft.draft_id)}`}>
          <div><strong>{draft.category_label || "Grievance draft"}</strong><p>
            Updated {new Date(draft.updated_at).toLocaleString()}
            {draft.reply_requested && " · Your reply is needed"}
          </p></div><span>Resume draft</span><ArrowRight size={19} />
        </Link>)}
      </section>}
      {task.busy ? (
        <Skeleton />
      ) : items.length ? (
        <div className="case-list">
          {items.map((item) => (
            <Link
              to={`/track?id=${encodeURIComponent(item.grievance_id)}`}
              key={item.grievance_id}
              className="case-row"
            >
              <div>
                <strong>{item.grievance_id}</strong>
                <p>
                  {item.category_label ||
                    item.scrubbed_summary ||
                    "View grievance"}
                </p>
              </div>
              <span className="badge">{readable(item.status)}</span>
              <ArrowRight size={19} />
            </Link>
          ))}
        </div>
      ) : (
        !task.error && (
          <div className="panel empty">
            <h2>No cases linked to this account</h2>
            <p>
              File a grievance while signed in, or link a past case using its
              receipt.
            </p>
            <Link className="button primary" to="/report">
              {t("file")}
            </Link>
          </div>
        )
      )}
      {total > 0 && <div className="section-heading" aria-label="Case history results">
        <span role="status">Showing {items.length} of {total}</span>
        {offset < total && <button className="button secondary" type="button"
          disabled={task.busy || more.busy || action.busy} onClick={() => void loadMore()}>
          {more.busy ? "Loading…" : more.error ? "Retry load more" : "Load more"}
        </button>}
      </div>}
      {more.error && <p role="alert">{more.error}</p>}
      <details className="panel">
        <summary>Link a past grievance</summary>
        <p>Confidential reports retain their privacy protections.</p>
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            void action.run(async () => {
              await api.request(
                `/api/citizen/grievances/${caseId(String(f.get("id")))}/claim`,
                { receipt_token: String(f.get("receipt")) },
                { auth: true },
              );
              setMessage("Case linked.");
              await load();
            });
          }}
        >
          <label>
            Grievance ID
            <input name="id" required placeholder="GRV-2026-000123" />
          </label>
          <label>
            {t("receipt")}
            <input name="receipt" required type="password" autoComplete="off" />
          </label>
          <button className="button primary" disabled={action.busy || more.busy || task.busy}>
            Link case
          </button>
        </form>
      </details>
    </main>
  );
}
