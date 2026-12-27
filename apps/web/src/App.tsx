import { Suspense, useEffect, useState } from "react";
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { Menu, X, ArrowUpRight, LogOut } from "lucide-react";
import { api, Account as Session } from "./api";
import Landing from "./Landing";
import { imageProps } from "./images";
import MyCases, { Auth } from "./Account";
import Report from "./Report";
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
  const [anonymous, setAnonymous] = useState(false);
  const [entered, setEntered] = useState(false);
  const [menu, setMenu] = useState(false);
  const [message, setMessage] = useState("");
  const navigate = useNavigate();
  const location = useLocation();
  const t = translator(lang);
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
  }
  function guest() {
    setAnonymous(true);
    setEntered(true);
    navigate("/report");
  }
  function logout() {
    void api.request("/api/citizen/logout", {}, { auth: true }).catch(() => {});
    api.token = "";
    setAccount(null);
    setEntered(false);
    setAnonymous(false);
    saveStore("nivaran-react-account", null);
    navigate("/");
  }
  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <header className="site-header wrap">
        <Link to="/" className="brand" aria-label="Nanded citizen portal home">
          <img
            {...imageProps("/images/nwcmc-emblem.png", "44px")}
            alt="Nanded municipal emblem"
            width="32"
            height="44"
          />
          <span>
            {local(lang, "Nanded", "नांदेड़", "नांदेड")}
            <br />
            {local(
              lang,
              "City Municipal Corporation",
              "शहर महानगरपालिका",
              "शहर महानगरपालिका",
            )}
          </span>
        </Link>
        <div className="header-controls">
          <label className="language">
            <span className="sr-only">{t("language")}</span>
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value as Lang)}
            >
              <option value="en">EN</option>
              <option value="hi">हिन्दी</option>
              <option value="mr">मराठी</option>
            </select>
          </label>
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
          <NavLink to={account || entered ? "/report" : "/signin"}>
            {t("file")}
          </NavLink>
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
      <div id="main-content" tabIndex={-1}>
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
                element={<Auth lang={lang} onAuth={login} anonymous={guest} />}
              />
              <Route
                path="/report"
                element={
                  entered || account ? null : <Navigate to="/signin" replace />
                }
              />
              <Route path="/track" element={<Track lang={lang} />} />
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
                      Return to the citizen portal to file or track a grievance.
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
                />
              </div>
            )}
          </Suspense>
        )}
      </div>
      <footer className="site-footer wrap">
        <p>Nanded City Municipal Corporation · Citizen grievance portal</p>
        <p>
          Report thoughtfully. Keep your receipt. Help make your neighbourhood
          better.
        </p>
        <Link to="/track">{t("track")}</Link>
      </footer>
    </>
  );
}
