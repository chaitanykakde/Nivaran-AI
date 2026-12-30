import { Suspense, useEffect, useRef, useState } from "react";
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  Menu,
  X,
  ArrowUpRight,
  LogOut,
  UserRound,
  ChevronRight,
} from "lucide-react";
import { api, Account as Session, Receipt } from "./api";
import Landing from "./Landing";
import { imageProps } from "./images";
import MyCases, { Auth } from "./Account";
import Report from "./Report";
import { clearSavedDraft } from "./savedDraft";
import CitizenSidebar from "./CitizenSidebar";
import Track from "./Track";
import { Lang, translator, local } from "./i18n";
import { Notice, Skeleton, readStore, saveStore } from "./shared";
export default function App() {
  const [lang, setLang] = useState<Lang>(() =>
    readStore("nivaran-react-language", "en"),
  );
  const [account, setAccount] = useState<Session | null>(() =>
    readStore("nivaran-react-account", null),
  );
  const [checking, setChecking] = useState(!!account);
  const [anonymous, setAnonymous] = useState(() =>
    readStore("nivaran-react-guest", false),
  );
  const [entered, setEntered] = useState(anonymous);
  const [guestHistory, setGuestHistory] = useState<
    Pick<Receipt, "grievance_id" | "status" | "category_label">[]
  >(() => readStore("nivaran-react-guest-receipts", []));
  const [filed, setFiled] = useState(0);
  const newReport = useRef<(() => boolean) | null>(null);
  const [menu, setMenu] = useState(false);
  const [message, setMessage] = useState("");
  const navigate = useNavigate();
  const location = useLocation();
  const t = translator(lang);
  const workspace =
    !checking &&
    (entered || account) &&
    ["/report", "/track", "/cases"].includes(location.pathname);
  useEffect(() => {
    document.documentElement.lang = lang;
    saveStore("nivaran-react-language", lang);
  }, [lang]);
  useEffect(() => {
    setMenu(false);
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [location.pathname]);
  useEffect(() => {
    let active = true;
    if (account) {
      api.token = account.token;
      api
        .me()
        .then((me) => {
          if (active)
            setAccount((prev) => (prev ? { ...prev, email: me.email } : null));
        })
        .catch(() => {
          if (active) {
            setAccount(null);
            api.token = "";
            saveStore("nivaran-react-account", null);
            setMessage("Please sign in again to access your account.");
          }
        })
        .finally(() => {
          if (active) setChecking(false);
        });
    }
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    const params = new URLSearchParams(window.location.hash.slice(1));
    const verification = params.get("verify_email");
    if (verification) {
      history.replaceState(
        null,
        "",
        window.location.pathname + window.location.search,
      );
      api
        .request("/api/citizen/verify-email/confirm", { token: verification })
        .then(() =>
          setMessage("Email verified. Your account can receive case updates."),
        )
        .catch((e) => setMessage(e.message));
    }
    const accountCase = new URLSearchParams(window.location.search).get(
      "account_case",
    );
    if (accountCase)
      navigate("/track?id=" + encodeURIComponent(accountCase), {
        replace: true,
      });
  }, []);
  function login(a: Session) {
    api.token = a.token;
    setAccount(a);
    setAnonymous(false);
    setEntered(true);
    saveStore("nivaran-react-account", a);
    saveStore("nivaran-react-guest", false);
  }
  function guest() {
    setAnonymous(true);
    saveStore("nivaran-react-guest", true);
    setEntered(true);
    navigate("/report");
  }
  function logout() {
    clearSavedDraft();
    void api.request("/api/citizen/logout", {}, { auth: true }).catch(() => {});
    api.token = "";
    setAccount(null);
    setEntered(false);
    setAnonymous(false);
    saveStore("nivaran-react-account", null);
    saveStore("nivaran-react-guest", false);
    navigate("/");
  }
  function recordFiled(receipt: Receipt) {
    setFiled((version) => version + 1);
    if (account && !anonymous) return;
    const next = [
      {
        grievance_id: receipt.grievance_id,
        category_label: receipt.category_label,
        status: receipt.status,
      },
      ...guestHistory.filter(
        (entry) => entry.grievance_id !== receipt.grievance_id,
      ),
    ].slice(0, 20);
    setGuestHistory(next);
    saveStore("nivaran-react-guest-receipts", next);
  }
  function startNewReport() {
    if (newReport.current && !newReport.current()) return false;
    navigate("/report");
    return true;
  }

  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <header
        className={`site-header wrap ${workspace ? "intake-site-header" : ""} ${workspace && location.pathname === "/report" ? "report-site-header" : ""}`}
      >
        <Link to="/" className="brand" aria-label="Nanded citizen portal home">
          <img
            {...imageProps("/images/nwcmc-emblem.png", "44px")}
            alt="Nanded municipal emblem"
            width="32"
            height="44"
          />
          <span>
            <strong>{local(lang, "Nanded", "नांदेड़", "नांदेड")}</strong>
            {local(
              lang,
              " City Municipal Corporation",
              " शहर महानगरपालिका",
              " शहर महानगरपालिका",
            )}
          </span>
        </Link>
        {workspace && (
          <div
            className="workspace-topbar-context"
            aria-label={local(lang, "Current page", "वर्तमान पेज", "सध्याचे पृष्ठ")}
          >
            <span>
              {local(lang, "Citizen services", "नागरिक सेवाएँ", "नागरिक सेवा")}
            </span>
            <ChevronRight size={14} aria-hidden="true" />
            <strong>
              {location.pathname === "/report"
                ? local(lang, "New report", "नई शिकायत", "नवीन तक्रार")
                : location.pathname === "/track"
                  ? t("track")
                  : t("cases")}
            </strong>
          </div>
        )}
        <div className="header-controls">
          <label className="language">
            <span className="sr-only">{t("language")}</span>
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value as Lang)}
            >
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
              <option value="mr">मराठी</option>
            </select>
          </label>
          {workspace && (
            <Link
              className="header-account"
              to={account ? "/cases" : "/signin"}
              aria-label={account ? t("cases") : t("signIn")}
            >
              <UserRound size={18} aria-hidden="true" />
              <span>{account ? t("cases") : t("signIn")}</span>
            </Link>
          )}
          <button
            className="menu-toggle"
            aria-label="Toggle navigation"
            aria-expanded={menu}
            aria-controls="citizen-navigation"
            onClick={() => setMenu((v) => !v)}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>
        <nav
          id="citizen-navigation"
          aria-label="Citizen navigation"
          className={menu ? "open" : ""}
        >
          <NavLink to="/" end>
            {t("home")}
          </NavLink>
          <NavLink to="/report">{t("file")}</NavLink>
          <NavLink to="/track">{t("track")}</NavLink>
          {account ? (
            <>
              <NavLink to="/cases">{t("cases")}</NavLink>
              <button className="text-button" onClick={logout}>
                <LogOut size={16} />
                {t("logout")}
              </button>
            </>
          ) : (
            <NavLink to="/signin">
              {t("signIn")}
              <ArrowUpRight size={15} />
            </NavLink>
          )}
        </nav>
      </header>
      {message && (
        <div className="wrap notice" role="status">
          {message}
          <button
            className="text-button"
            aria-label="Dismiss message"
            onClick={() => setMessage("")}
          >
            <X size={18} />
          </button>
        </div>
      )}
      <div
        id="main-content"
        className={
          workspace
            ? `intake-layout ${location.pathname === "/report" ? "report-layout" : ""}`
            : undefined
        }
        tabIndex={-1}
      >
        {workspace && (
          <CitizenSidebar
            key={account?.token || "guest"}
            account={account}
            lang={lang}
            filed={filed}
            guestHistory={guestHistory}
            onNew={startNewReport}
            onLogout={logout}
          />
        )}
        <div className="citizen-page">
          {checking ? (
            <main className="wrap">
              <Skeleton />
            </main>
          ) : (
            <Suspense
              fallback={
                <main className="wrap">
                  <Skeleton />
                </main>
              }
            >
              <Routes>
                <Route
                  path="/"
                  element={<Landing lang={lang} anonymous={guest} />}
                />
                <Route
                  path="/signin"
                  element={
                    <Auth lang={lang} onAuth={login} anonymous={guest} />
                  }
                />
                <Route
                  path="/report"
                  element={
                    entered || account ? null : (
                      <Navigate to="/signin" replace />
                    )
                  }
                />
                <Route path="/track" element={<Track lang={lang} />} />
                <Route
                  path="/location-data"
                  element={
                    <main className="wrap">
                      <h1>Location data and terms</h1>
                      <h2>How the portal uses your location</h2>
                      <p>
                        The portal requests your device location when you choose
                        Share current location. You can enter the incident
                        location manually instead.
                      </p>
                      <p>
                        For eligible reports, the staging portal sends the
                        shared coordinates and response language to Google Maps
                        to display an address suggestion. The suggestion is
                        displayed for reference. The grievance record stores the
                        incident details you enter and the pin you shared.
                      </p>
                      <h2>Google Maps terms and privacy</h2>
                      <p>
                        Google Maps address suggestions are subject to the{" "}
                        <a href="https://maps.google.com/help/terms_maps/">
                          Google Maps terms
                        </a>{" "}
                        and the{" "}
                        <a href="https://policies.google.com/privacy">
                          Google Privacy Policy
                        </a>
                        . Check that the reported location matches the incident
                        before filing.
                      </p>
                    </main>
                  }
                />
                <Route
                  path="/cases"
                  element={
                    account ? (
                      <MyCases lang={lang} />
                    ) : (
                      <Navigate to="/signin" replace />
                    )
                  }
                />
                <Route
                  path="*"
                  element={
                    <main className="wrap empty">
                      <h1>Page not found</h1>
                      <p>
                        Return to the citizen portal to file or track a
                        grievance.
                      </p>
                      <Link className="button primary" to="/">
                        {t("home")}
                      </Link>
                    </main>
                  }
                />
              </Routes>
              {(entered || account) && (
                <div hidden={location.pathname !== "/report"}>
                  <Report
                    key={`${anonymous}-${account?.email || "guest"}`}
                    lang={lang}
                    anonymous={anonymous}
                    account={account}
                    newReportRef={newReport}
                    onFiled={recordFiled}
                    visible={location.pathname === "/report"}
                  />
                </div>
              )}
            </Suspense>
          )}
        </div>
      </div>
      {!workspace && (
        <footer className="site-footer wrap">
          <p>Nanded City Municipal Corporation · Citizen grievance portal</p>
          <p>
            Report thoughtfully. Keep your receipt. Help make your neighbourhood
            better.
          </p>
          <nav aria-label="Footer">
            <Link to="/track">{t("track")}</Link>
            <Link to="/location-data">Location data and terms</Link>
          </nav>
        </footer>
      )}
    </>
  );
}
