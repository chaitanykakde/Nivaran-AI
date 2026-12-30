import { useEffect, useRef, useState, type ReactNode } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  ShieldCheck,
  MapPin,
  Search,
  Users,
  ChevronsLeftRight,
} from "lucide-react";
import content from "./content.json";
import { imageProps } from "./images";
import { Lang, local, translator } from "./i18n";
import "./landing-illustrations.css";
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
  const [imageFailed, setImageFailed] = useState(false);
  const [before, setBefore] = useState(50);
  const { ref: box, near } = useNearViewport();
  const story = content.stories.find((s) => s.id === id)!;
  const comparisonImage =
    id === "water" ? "/images/impact-water-v2.png" : `/images/impact-${id}.jpg`;
  const t = (key: keyof typeof content.words) =>
    content.words[key]?.[lang] || "";
  return (
    <article
      className={`impact-card ${id === "water" ? "impact-featured" : ""}`}
    >
      {id === "water" ? (
        <div className="featured-comparison" ref={box}>
          <div className="comparison">
            {(["after", "before"] as const).map((side) => (
              <div
                key={side}
                className={`comparison-plane ${side}`}
                style={
                  side === "before"
                    ? { clipPath: `inset(0 ${100 - before}% 0 0)` }
                    : undefined
                }
              >
                {near && !imageFailed && (
                  <img
                    {...imageProps(
                      comparisonImage,
                      "(max-width: 700px) 100vw, 1120px",
                    )}
                    alt={story[side][lang]}
                    loading="lazy"
                    decoding="async"
                    onError={() => setImageFailed(true)}
                  />
                )}
              </div>
            ))}
            {!imageFailed && (
              <>
                <span className="image-label before-label">{t("before")}</span>
                <span className="image-label after-label">{t("after")}</span>
                <div
                  className="reveal-line"
                  style={{ left: `${before}%` }}
                  aria-hidden="true"
                >
                  <span>
                    <ChevronsLeftRight size={19} />
                  </span>
                </div>
                <input
                  className="featured-comparison-slider"
                  type="range"
                  min={5}
                  max={95}
                  value={before}
                  onChange={(event) =>
                    setBefore(Number(event.currentTarget.value))
                  }
                  aria-label={local(
                    lang,
                    "Compare before and after the repair",
                    "मरम्मत से पहले और बाद की तुलना",
                    "दुरुस्तीपूर्वीची व नंतरची तुलना",
                  )}
                  aria-valuetext={`${t("before")} ${before}%, ${t("after")} ${100 - before}%`}
                />
              </>
            )}
            {imageFailed && (
              <p className="image-fallback">
                {local(
                  lang,
                  "Illustration unavailable",
                  "उदाहरण उपलब्ध नहीं",
                  "उदाहरण उपलब्ध नाही",
                )}
              </p>
            )}
          </div>
        </div>
      ) : (
        <div className="comparison-pair" ref={box}>
          {(["before", "after"] as const).map((side) => (
            <figure key={side}>
              <div className={`comparison-half ${side}`}>
                {near && !imageFailed && (
                  <img
                    {...imageProps(
                      comparisonImage,
                      "(max-width: 700px) 100vw, 1200px",
                    )}
                    alt={story[side][lang]}
                    loading="lazy"
                    decoding="async"
                    onError={() => setImageFailed(true)}
                  />
                )}
                {imageFailed && (
                  <p className="image-fallback">
                    {local(
                      lang,
                      "Illustration unavailable",
                      "उदाहरण उपलब्ध नहीं",
                      "उदाहरण उपलब्ध नाही",
                    )}
                  </p>
                )}
              </div>
              <figcaption>{t(side)}</figcaption>
            </figure>
          ))}
        </div>
      )}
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
type IllustrationItem = readonly [title: string, body: string];
type Channel = readonly [title: string, body: string, action?: ReactNode];

function ReportingJourney({
  heading,
  intro,
  steps,
}: {
  heading: string;
  intro: string;
  steps: IllustrationItem[];
}) {
  const list = useRef<HTMLOListElement>(null);
  const [active, setActive] = useState(0);
  const reduced = useReducedMotion();

  useEffect(() => {
    const element = list.current;
    if (!element) return;
    const items = Array.from(element.children);
    let frame: number | null = null;

    function chooseStep() {
      frame = null;
      if (!element) return;
      const bounds = element.getBoundingClientRect();
      if (bounds.bottom < 0 || bounds.top > window.innerHeight) return;
      const line = window.innerHeight / 2;
      const current = items.findIndex(
        (item) => item.getBoundingClientRect().bottom >= line,
      );
      setActive(current === -1 ? items.length - 1 : current);
    }

    const schedule = () => {
      if (frame === null) frame = window.requestAnimationFrame(chooseStep);
    };
    const geometry =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(schedule);
    geometry?.observe(element);
    const landing = element.closest("main");
    if (landing) geometry?.observe(landing);
    const visibility =
      typeof IntersectionObserver === "undefined"
        ? null
        : new IntersectionObserver(schedule, { threshold: [0, 0.5, 1] });
    items.forEach((item) => visibility?.observe(item));
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    schedule();
    return () => {
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      geometry?.disconnect();
      visibility?.disconnect();
      if (frame !== null) window.cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <section
      className="landing-illustration landing-illustration--journey"
      aria-labelledby="landing-journey-heading"
    >
      <header className="landing-illustration-heading">
        <h2 id="landing-journey-heading">{heading}</h2>
        <p>{intro}</p>
      </header>
      <div className="journey-layout">
        <div className="journey-stage" aria-hidden="true">
          <div className="journey-artboard">
            <motion.div
              key={active}
              className={`journey-art journey-art--${active + 1}`}
              initial={reduced ? false : { opacity: 0.3, y: 9, scale: 0.985 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: reduced ? 0 : 0.28, ease: "easeOut" }}
            />
          </div>
          <div className="journey-stage-position">
            <strong>{steps[active][0]}</strong>
            <span>
              {String(active + 1).padStart(2, "0")} /{" "}
              {String(steps.length).padStart(2, "0")}
            </span>
          </div>
          <div className="journey-progress">
            <motion.div
              initial={false}
              animate={{ scaleX: (active + 1) / steps.length }}
              transition={{ duration: reduced ? 0 : 0.3, ease: "easeOut" }}
            />
          </div>
        </div>
        <ol className="illustrated-journey" ref={list}>
          {steps.map(([title, body], index) => (
            <li key={index}>
              <button
                type="button"
                aria-current={active === index ? "step" : undefined}
                onClick={(event) => {
                  setActive(index);
                  event.currentTarget.scrollIntoView({
                    behavior: reduced ? "instant" : "smooth",
                    block: "center",
                  });
                }}
              >
                <span className="journey-step-number" aria-hidden="true">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span className="journey-step-copy">
                  <strong>{title}</strong>
                  <span>{body}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function IllustratedChannels({
  heading,
  channels,
}: {
  heading: string;
  channels: Channel[];
}) {
  const reduced = useReducedMotion();
  return (
    <section
      className="landing-illustration landing-illustration--channels"
      aria-labelledby="landing-channels-heading"
    >
      <header className="landing-illustration-heading">
        <h2 id="landing-channels-heading">{heading}</h2>
      </header>
      <ul className="illustrated-channels">
        {channels.map(([title, body, action], index) => (
          <motion.li
            key={title}
            initial={reduced ? false : { opacity: 0.6, y: 28 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.25 }}
            transition={{ duration: reduced ? 0 : 0.45, ease: "easeOut" }}
          >
            <div className="channel-picture" aria-hidden="true">
              <motion.div
                className={`channel-art channel-art--${index + 1}`}
                initial={
                  reduced
                    ? false
                    : { x: index % 2 ? 22 : -22, rotate: index % 2 ? 5 : -5 }
                }
                whileInView={{ x: 0, rotate: 0 }}
                viewport={{ once: true, amount: 0.35 }}
                transition={{ duration: reduced ? 0 : 0.62, ease: "easeOut" }}
              />
            </div>
            <div className="channel-copy">
              <h3>{title}</h3>
              <p>{body}</p>
              {action}
            </div>
          </motion.li>
        ))}
      </ul>
    </section>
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
  const reduced = useReducedMotion();
  const c = (en: string, hi: string, mr: string) => local(lang, en, hi, mr);
  const w = (key: keyof typeof content.words) =>
    content.words[key]?.[lang] || "";
  return (
    <main className="landing wrap">
      <section className="hero">
        <div className="hero-copy">
          <div className="hero-copy-main">
            <p className="eyebrow">
              <MapPin size={14} />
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
                "Report a water, road, sanitation, or other civic issue in Nanded. Use your grievance ID to follow the response.",
                "नांदेड़ में पानी, सड़क, सफ़ाई या किसी अन्य नागरिक समस्या की शिकायत करें। उसकी स्थिति शिकायत क्रमांक से देखें।",
                "नांदेडमधील पाणी, रस्ते, स्वच्छता किंवा इतर नागरी समस्या कळवा. तक्रार क्रमांकाने तिची स्थिती पाहा.",
              )}
            </p>
            <div className="hero-actions">
              <Link className="button primary" to="/signin">
                <ArrowRight size={19} />
                {t("file")}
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
          </div>
          <div className="hero-copy-side">
            <Link className="tracking-cta" to="/track">
              <Search size={18} />
              <span>
                <strong>{t("track")}</strong>
                <small>
                  {c(
                    "Enter your grievance ID to see the latest update.",
                    "शिकायत ID से ताज़ा स्थिति देखें।",
                    "तक्रार क्रमांकाने ताजी स्थिती पाहा.",
                  )}
                </small>
              </span>
              <ArrowRight size={16} />
            </Link>
          </div>
        </div>
        <div className="hero-banner">
          <Image
            priority
            src="/images/nwcmc-official-building.jpg"
            alt={c(
              "Nanded City Municipal Corporation building",
              "नांदेड़ महानगरपालिका कार्यालय",
              "नांदेड महानगरपालिका कार्यालय",
            )}
          />
          <div className="hero-banner-credit">
            <small>
              {w("source")}{" "}
              <a href="https://nwcmc.gov.in/" target="_blank" rel="noreferrer">
                nwcmc.gov.in
              </a>
            </small>
          </div>
        </div>
      </section>
      <ReportingJourney
        heading={c(
          "One report. A clear path forward.",
          "एक शिकायत। समाधान की स्पष्ट राह।",
          "एक तक्रार. निराकरणाची स्पष्ट वाट.",
        )}
        intro={c(
          "Know what happens next, and where your voice matters.",
          "अगला कदम जानें और हर चरण में अपनी बात रखें।",
          "पुढचा टप्पा जाणून घ्या आणि सहभागी व्हा.",
        )}
        steps={[
          [
            c("Report", "शिकायत", "तक्रार"),
            c(
              "Describe the issue and location. Add photos if you have them.",
              "समस्या और स्थान बताएँ। तस्वीरें हों तो जोड़ें।",
              "समस्या व ठिकाण सांगा. फोटो असल्यास जोडा.",
            ),
          ],
          [
            c("Review", "समीक्षा", "तपासा"),
            c(
              "Edit your details, then confirm submission.",
              "विवरण जाँचकर शिकायत की पुष्टि करें।",
              "तपशील तपासा व पुष्टी करा.",
            ),
          ],
          [
            c("Assign", "विभाग", "विभाग"),
            c(
              "The report reaches the responsible department.",
              "शिकायत संबंधित विभाग तक पहुँचती है।",
              "तक्रार संबंधित विभागाकडे पोहोचते.",
            ),
          ],
          [
            c("Action", "कार्रवाई", "कार्यवाही"),
            c(
              "Officers assess it and teams carry out the work.",
              "अधिकारी जाँचते हैं और टीम काम करती है।",
              "अधिकारी तपासतात व पथके काम करतात.",
            ),
          ],
          [
            c("Verify", "पुष्टि", "पुष्टी"),
            c(
              "Track the result. Confirm the fix or dispute it.",
              "समाधान की पुष्टि या आपत्ति करें।",
              "निकालाची पुष्टी किंवा आक्षेप नोंदवा.",
            ),
          ],
        ]}
      />
      <section
        className="landing-detail section landing-examples"
        aria-labelledby="landing-examples-heading"
      >
        <h2 id="landing-examples-heading">{w("examples")}</h2>
        <p className="caption">{w("illustration")}</p>
        <div className="impact-grid">
          <Comparison id="water" lang={lang} />
        </div>
        <details className="landing-more-examples">
          <summary>
            {c(
              "See more repair examples",
              "मरम्मत के और उदाहरण देखें",
              "दुरुस्तीची आणखी उदाहरणे पाहा",
            )}
          </summary>
          <div className="impact-grid">
            {content.stories
              .filter((story) => story.id !== "water")
              .map((story) => (
                <Comparison key={story.id} id={story.id} lang={lang} />
              ))}
          </div>
        </details>
      </section>
      <IllustratedChannels
        heading={c(
          "Ways to use Nivaran",
          "निवारण के उपयोग के तरीके",
          "निवारण वापरण्याचे मार्ग",
        )}
        channels={[
          [
            "ChatGPT",
            c(
              "Connect Nivaran MCP in a supported ChatGPT account to file and track grievances from a chat.",
              "समर्थित ChatGPT खाते में Nivaran MCP जोड़कर शिकायत दर्ज करें।",
              "समर्थित ChatGPT खात्यात Nivaran MCP जोडून तक्रार नोंदवा.",
            ),
          ],
          [
            "Telegram",
            c(
              "Use the Nivaran bot in Telegram to describe a civic issue and share its location.",
              "Nivaran Telegram बॉट से भी शिकायत दर्ज कर सकते हैं।",
              "Nivaran Telegram बॉटद्वारेही तक्रार नोंदवू शकता.",
            ),
          ],
          [
            c("Email updates", "ईमेल अपडेट", "ईमेल अपडेट"),
            c(
              "Verify your email to receive updates on grievances filed through your account.",
              "खाते से जुड़ी शिकायतों के अपडेट के लिए ईमेल सत्यापित करें।",
              "खात्याशी जोडलेल्या तक्रारींच्या अपडेटसाठी ईमेल पडताळा.",
            ),
            <Link className="channel-action" to="/signin">
              {c(
                "Sign in for updates",
                "अपडेट के लिए साइन इन करें",
                "अपडेटसाठी साइन इन करा",
              )}
              <ArrowRight size={16} aria-hidden="true" />
            </Link>,
          ],
          [
            c("Voice call", "वॉयस कॉल", "व्हॉइस कॉल"),
            c(
              "Call the AI assistant to describe your complaint by phone.",
              "हमारे AI एजेंट को कॉल करें और अपनी शिकायत बोलें।",
              "आमच्या AI एजंटला कॉल करा आणि तक्रार सांगा.",
            ),
          ],
        ]}
      />
      <section
        className="landing-illustration landing-illustration--nanded"
        aria-labelledby="landing-nanded-heading"
      >
        <div className="illustrated-nanded">
          <div>
            <h2 id="landing-nanded-heading">{w("nandedTitle")}</h2>
            <p>{w("nandedBody")}</p>
            <ul>
              {["river", "heritage", "local"].map((key) => (
                <li key={key}>
                  <h3>{w((key + "Title") as keyof typeof content.words)}</h3>
                  <p>{w((key + "Body") as keyof typeof content.words)}</p>
                </li>
              ))}
            </ul>
          </div>
          <div className="nanded-picture">
            <motion.div
              className="illustrated-nanded-scene"
              role="img"
              aria-label={c(
                "Watercolor of Nanded’s heritage buildings and public spaces along the Godavari",
                "गोदावरी किनारे नांदेड़ की ऐतिहासिक इमारतों और सार्वजनिक स्थानों का चित्र",
                "गोदावरीकाठच्या नांदेडमधील वारसा स्थळे आणि सार्वजनिक जागांचे जलरंगचित्र",
              )}
              initial={reduced ? false : { opacity: 0.7, y: 24, scale: 1.045 }}
              whileInView={{ opacity: 1, y: 0, scale: 1 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: reduced ? 0 : 0.65, ease: "easeOut" }}
            />
          </div>
        </div>
      </section>
      <section
        className="landing-city-note"
        aria-labelledby="landing-municipal-role"
      >
        <div>
          <h2 id="landing-municipal-role">{w("roleTitle")}</h2>
          <p>{w("roleBody")}</p>
        </div>
        <div className="landing-city-sources">
          <a href="https://nwcmc.gov.in/" target="_blank" rel="noreferrer">
            nwcmc.gov.in
          </a>
          <a
            href="https://maharashtratourism.gov.in/districts/nanded/"
            target="_blank"
            rel="noreferrer"
          >
            Maharashtra Tourism
          </a>
        </div>
      </section>
      <section
        className="closing landing-closing"
        aria-labelledby="landing-closing-heading"
      >
        <h2 id="landing-closing-heading">
          {c(
            "Ready to report an issue?",
            "क्या आप कोई समस्या दर्ज करना चाहते हैं?",
            "समस्या नोंदवायची आहे का?",
          )}
        </h2>
        <p>
          {c(
            "Have the location and a short description ready.",
            "स्थान और समस्या का छोटा विवरण तैयार रखें।",
            "ठिकाण आणि समस्येचा थोडक्यात तपशील तयार ठेवा.",
          )}
        </p>
        <div className="actions">
          <Link className="button primary" to="/signin">
            {t("file")} <ArrowRight size={18} />
          </Link>
          <button className="button secondary" onClick={anonymous}>
            {t("anonymous")}
          </button>
        </div>
      </section>
    </main>
  );
}
