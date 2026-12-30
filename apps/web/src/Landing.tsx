import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  ShieldCheck,
  MapPin,
  Search,
  MoveHorizontal,
  MessageSquare,
  Mail,
  Send,
  CheckCircle2,
  Users,
  Landmark,
} from "lucide-react";
import content from "./content.json";
import { imageProps } from "./images";
import { Lang, local, translator } from "./i18n";
function useNearViewport(eager = false) {
  const ref = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(eager);
  useEffect(() => {
    if (near) return;
    if (!("IntersectionObserver" in window)) {
      setNear(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setNear(true);
          observer.disconnect();
        }
      },
      { rootMargin: "240px" },
    );
    if (ref.current) observer.observe(ref.current);
    return () => observer.disconnect();
  }, [near]);
  return { ref, near };
}
export function Image({
  src,
  alt,
  className = "",
  priority = false,
}: {
  src: string;
  alt: string;
  className?: string;
  priority?: boolean;
}) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const { ref, near } = useNearViewport(priority);
  return (
    <div
      ref={ref}
      className={`image-box ${loaded || failed ? "loaded" : "skeleton"} ${className}`}
    >
      {near &&
        (failed ? (
          <p className="image-fallback">{alt} · Image unavailable</p>
        ) : (
          <img
            {...imageProps(
              src,
              priority ? "(max-width: 800px) 100vw, 720px" : undefined,
            )}
            fetchPriority={priority ? "high" : undefined}
            alt={alt}
            loading={priority ? "eager" : "lazy"}
            decoding="async"
            onLoad={() => setLoaded(true)}
            onError={() => setFailed(true)}
          />
        ))}
    </div>
  );
}
export function Comparison({ id, lang }: { id: string; lang: Lang }) {
  const [reveal, setReveal] = useState(50);
  const [imageFailed, setImageFailed] = useState(false);
  const { ref: box, near } = useNearViewport();
  const story = content.stories.find((s) => s.id === id)!;
  const comparisonImage =
    id === "water" ? "/images/impact-water-v2.png" : `/images/impact-${id}.jpg`;
  const t = (key: keyof typeof content.words) =>
    content.words[key]?.[lang] || "";
  function drag(x: number) {
    const bounds = box.current?.getBoundingClientRect();
    if (bounds)
      setReveal(
        Math.max(0, Math.min(100, ((x - bounds.left) / bounds.width) * 100)),
      );
  }
  return (
    <article className="impact-card">
      <div
        className="comparison"
        ref={box}
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).closest("input")) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          drag(e.clientX);
        }}
        onPointerMove={(e) => {
          if (e.currentTarget.hasPointerCapture(e.pointerId)) drag(e.clientX);
        }}
      >
        <div className="comparison-plane after">
          {near && (
            <img
              {...imageProps(
                comparisonImage,
                "(max-width: 700px) 200vw, 1100px",
              )}
              alt={story.after[lang]}
              loading="lazy"
              decoding="async"
              onError={() => setImageFailed(true)}
            />
          )}
        </div>
        <div
          className="before-mask"
          style={{ clipPath: `inset(0 ${100 - reveal}% 0 0)` }}
        >
          <div className="comparison-plane before">
            {near && (
              <img
                {...imageProps(
                  comparisonImage,
                  "(max-width: 700px) 200vw, 1100px",
                )}
                alt={story.before[lang]}
                loading="lazy"
                decoding="async"
                onError={() => setImageFailed(true)}
              />
            )}
          </div>
        </div>
        {imageFailed && (
          <p className="comparison-fallback" role="status">
            {local(
              lang,
              "This illustration could not load. Refresh the page to try again.",
              "यह उदाहरण लोड नहीं हो सका। फिर कोशिश करने के लिए पेज रीफ़्रेश करें।",
              "हे उदाहरण लोड होऊ शकले नाही. पुन्हा प्रयत्न करण्यासाठी पृष्ठ रिफ्रेश करा.",
            )}
          </p>
        )}
        <span className="image-label before-label">{t("before")}</span>
        <span className="image-label after-label">{t("after")}</span>
        <div className="reveal-line" style={{ left: `${reveal}%` }}>
          <span>
            <MoveHorizontal size={20} />
          </span>
        </div>
        <div className="comparison-controls">
          <input
            type="range"
            min="0"
            max="100"
            value={reveal}
            disabled={imageFailed}
            onChange={(e) => setReveal(Number(e.target.value))}
            aria-label={`${story.title[lang]} — ${t("slider")}`}
            aria-valuetext={`${reveal}% ${t("before")}`}
          />
          <div>
            <span>{t("demo")}</span>
            <b>{t("drag")}</b>
          </div>
        </div>
      </div>
      <div className="impact-copy">
        <p className="eyebrow">{story.team[lang]}</p>
        <h3>{story.title[lang]}</h3>
        <p>{story.impact[lang]}</p>
        <div className="report-tip">
          <Users size={20} />
          <span>{story.report[lang]}</span>
        </div>
      </div>
    </article>
  );
}
export default function Landing({
  lang,
  anonymous,
}: {
  lang: Lang;
  anonymous: () => void;
}) {
  const t = translator(lang);
  const c = (en: string, hi: string, mr: string) => local(lang, en, hi, mr);
  const w = (key: keyof typeof content.words) =>
    content.words[key]?.[lang] || "";
  return (
    <main className="landing wrap">
      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow">
            <MapPin size={15} />
            {c(
              "NANDED · CITIZEN GRIEVANCE PORTAL",
              "नांदेड़ · नागरिक शिकायत पोर्टल",
              "नांदेड · नागरिक तक्रार पोर्टल",
            )}
          </p>
          <h1>
            {c("Your voice.", "आपकी आवाज़।", "तुमचा आवाज.")}
            <br />
            {c("A better Nanded.", "बेहतर नांदेड़।", "अधिक सुंदर नांदेड.")}
          </h1>
          <p className="hero-description">
            {c(
              "Report a civic problem in your neighbourhood. Share where it happened, add optional photos, and review your details before you submit.",
              "अपने मोहल्ले की समस्या बताएँ। स्थान और तस्वीरें जोड़ें, विवरण जाँचें और विभाग की कार्रवाई की प्रगति देखें।",
              "आपल्या परिसरातील समस्या कळवा. ठिकाण व फोटो जोडा, तपशील तपासा आणि विभागाच्या कार्यवाहीची प्रगती पाहा.",
            )}
          </p>
          <div className="hero-actions">
            <Link className="button primary" to="/signin">
              <ArrowRight size={19} />
              {t("signIn")} · {t("file")}
            </Link>
            <button className="button secondary" onClick={anonymous}>
              <ShieldCheck size={19} />
              {t("anonymous")}
            </button>
          </div>
          <small>
            {c(
              "No account needed for anonymous reports. Save your receipt to track progress.",
              "गुमनाम शिकायत के लिए खाता ज़रूरी नहीं। रसीद सहेजें।",
              "निनावी तक्रारीसाठी खाते आवश्यक नाही. पावती जतन करा.",
            )}
          </small>
          <Link className="tracking-cta" to="/track">
            <Search />
            <span>
              <strong>{t("track")}</strong>
              <small>
                {c(
                  "Have a grievance ID? Check its latest status.",
                  "शिकायत ID से ताज़ा स्थिति देखें।",
                  "तक्रार क्रमांकाने ताजी स्थिती पाहा.",
                )}
              </small>
            </span>
            <ArrowRight size={19} />
          </Link>
        </div>
        <div className="hero-photo">
          <Image
            priority
            src="/images/civic-before-after-overview.png"
            alt={c(
              "Illustration of the same neighbourhood before and after a leaking water pipe is repaired",
              "पानी की पाइप की मरम्मत से पहले और बाद में एक ही मोहल्ले का उदाहरण",
              "पाण्याच्या नळाची दुरुस्ती करण्यापूर्वी आणि नंतरच्या एकाच परिसराचे उदाहरण",
            )}
          />
          <div className="photo-caption">
            <Landmark />
            <h2>
              {c(
                "An everyday issue. A visible improvement.",
                "रोज़ की समस्या। दिखने वाला सुधार।",
                "रोजची समस्या. दिसणारी सुधारणा.",
              )}
            </h2>
            <small className="illustration-credit">
              {c(
                "AI-generated illustration · Before / after, not a completed project",
                "AI-निर्मित उदाहरण · पहले / बाद में, पूर्ण परियोजना का प्रमाण नहीं",
                "AI-निर्मित उदाहरण · आधी / नंतर, पूर्ण झालेल्या प्रकल्पाचा पुरावा नाही",
              )}
            </small>
            <p>
              {c(
                "Working together for our city.",
                "अपने शहर के लिए, साथ मिलकर।",
                "आपल्या शहरासाठी, एकत्र.",
              )}
            </p>
          </div>
        </div>
      </section>
      <section className="section">
        <h2>
          {c(
            "One report. A clear path forward.",
            "एक शिकायत। समाधान की स्पष्ट राह।",
            "एक तक्रार. निराकरणाची स्पष्ट वाट.",
          )}
        </h2>
        <p>
          {c(
            "Know what happens next, and where your voice matters.",
            "अगला कदम जानें और हर चरण में अपनी बात रखें।",
            "पुढचा टप्पा जाणून घ्या आणि सहभागी व्हा.",
          )}
        </p>
        <div className="journey">
          {[
            c("Report", "शिकायत", "तक्रार"),
            c("Review", "समीक्षा", "तपासा"),
            c("Assign", "विभाग", "विभाग"),
            c("Action", "कार्रवाई", "कार्यवाही"),
            c("Verify", "पुष्टि", "पुष्टी"),
          ].map((title, i) => (
            <article key={i}>
              <span className="step">0{i + 1}</span>
              <h3>{title}</h3>
              <p>
                {
                  [
                    c(
                      "Describe the issue, location and photos.",
                      "समस्या, स्थान और तस्वीरें दें।",
                      "समस्या, ठिकाण आणि फोटो द्या.",
                    ),
                    c(
                      "Edit your details, then confirm submission.",
                      "विवरण जाँचकर शिकायत की पुष्टि करें।",
                      "तपशील तपासा व पुष्टी करा.",
                    ),
                    c(
                      "The report reaches the responsible department.",
                      "शिकायत संबंधित विभाग तक पहुँचती है।",
                      "तक्रार संबंधित विभागाकडे पोहोचते.",
                    ),
                    c(
                      "Officers assess it and teams carry out the work.",
                      "अधिकारी जाँचते हैं और टीम काम करती है।",
                      "अधिकारी तपासतात व पथके काम करतात.",
                    ),
                    c(
                      "Track the result. Confirm the fix or dispute it.",
                      "समाधान की पुष्टि या आपत्ति करें।",
                      "निकालाची पुष्टी किंवा आक्षेप नोंदवा.",
                    ),
                  ][i]
                }
              </p>
            </article>
          ))}
        </div>
      </section>
      <section className="channel-grid">
        {[
          [
            MessageSquare,
            "ChatGPT",
            c(
              "Connect Nivaran MCP in a supported ChatGPT account to file and track grievances. Setup is required.",
              "समर्थित ChatGPT खाते में Nivaran MCP जोड़कर शिकायत दर्ज करें।",
              "समर्थित ChatGPT खात्यात Nivaran MCP जोडून तक्रार नोंदवा.",
            ),
          ],
          [
            Send,
            "Telegram",
            c(
              "You can also report civic issues through the Nivaran Telegram bot.",
              "Nivaran Telegram बॉट से भी शिकायत दर्ज कर सकते हैं।",
              "Nivaran Telegram बॉटद्वारेही तक्रार नोंदवू शकता.",
            ),
          ],
          [
            Mail,
            c("Email updates", "ईमेल अपडेट", "ईमेल अपडेट"),
            c(
              "Sign in and verify your email for updates on account-linked cases. Anonymous reports use receipt tracking.",
              "खाते से जुड़ी शिकायतों के अपडेट के लिए ईमेल सत्यापित करें।",
              "खात्याशी जोडलेल्या तक्रारींच्या अपडेटसाठी ईमेल पडताळा.",
            ),
          ],
        ].map(([Icon, title, body], i) => {
          const Symbol = Icon as typeof Mail;
          return (
            <article key={i}>
              <Symbol size={23} />
              <div>
                <h3>{title as string}</h3>
                <p>{body as string}</p>
              </div>
            </article>
          );
        })}
      </section>
      <details className="landing-detail section">
        <summary>{w("title")}</summary>
        <p className="eyebrow">{w("eyebrow")}</p>
        <h2 className="large-title">{w("title")}</h2>
        <p>{w("intro")}</p>
        <div className="role-grid">
          {["notice", "care", "verify"].map((key, i) => (
            <article key={key}>
              <CheckCircle2 />
              <h3>{w(key as keyof typeof content.words)}</h3>
              <p>{w((key + "Body") as keyof typeof content.words)}</p>
              <span className="step">0{i + 1}</span>
            </article>
          ))}
        </div>
      </details>
      <details className="landing-detail section">
        <summary>{w("examples")}</summary>
        <h2>{w("examples")}</h2>
        <p className="caption">{w("illustration")}</p>
        <div className="impact-grid">
          {content.stories.map((s) => (
            <Comparison key={s.id} id={s.id} lang={lang} />
          ))}
        </div>
      </details>
      <details className="landing-detail section">
        <summary>{w("roleTitle")}</summary>
        <section className="municipal">
          <Image
            src="/images/nwcmc-official-building.jpg"
            alt="Municipal office and cleanliness campaign"
          />
          <div className="municipal-copy">
            <h2>{w("roleTitle")}</h2>
            <p>{w("roleBody")}</p>
            <Image
              src="/images/nanded-official-landmarks.jpg"
              alt="Nanded landmarks published by the municipal corporation"
            />
            <h2>{w("nandedTitle")}</h2>
            <p>{w("nandedBody")}</p>
            {["river", "heritage", "local"].map((key) => (
              <div className="city-detail" key={key}>
                <h3>{w((key + "Title") as keyof typeof content.words)}</h3>
                <p>{w((key + "Body") as keyof typeof content.words)}</p>
              </div>
            ))}
            <p className="caption">
              {w("source")}{" "}
              <a href="https://nwcmc.gov.in/" target="_blank" rel="noreferrer">
                nwcmc.gov.in
              </a>
              <br />
              {w("citySource")}{" "}
              <a
                href="https://maharashtratourism.gov.in/districts/nanded/"
                target="_blank"
                rel="noreferrer"
              >
                Maharashtra Tourism
              </a>
            </p>
          </div>
        </section>
      </details>
      <section className="closing">
        <Users />
        <h2>{w("residents")}</h2>
        <p>{w("residentsBody")}</p>
        <div className="actions">
          <Link className="button primary" to="/signin">
            {t("signIn")} <ArrowRight size={18} />
          </Link>
          <button className="button secondary" onClick={anonymous}>
            {t("anonymous")}
          </button>
        </div>
      </section>
    </main>
  );
}
