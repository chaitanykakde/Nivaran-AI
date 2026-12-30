import { motion, useReducedMotion } from "framer-motion";
import type { ComponentProps, ReactNode } from "react";
import { Sparkles } from "lucide-react";
import "./ai-chat.css";

function useEntrance() {
  const reduced = useReducedMotion();
  return {
    initial: reduced ? false : { opacity: 0, y: 5 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: 0.18 },
  };
}

export function AIMessage(props: ComponentProps<"div">) {
  const entrance = useEntrance();
  return (
    <motion.div {...entrance} className={props.className}>
      {props.children}
    </motion.div>
  );
}

export function AIActionCard({
  children,
  className,
  label,
  role,
}: {
  children: ReactNode;
  className: string;
  label?: string;
  role?: string;
}) {
  const entrance = useEntrance();
  return (
    <motion.section
      {...entrance}
      className={className}
      aria-label={label}
      role={role}
    >
      {children}
    </motion.section>
  );
}

export function AIThinkingIndicator({ children }: { children: ReactNode }) {
  return (
    <span className="ai-thinking">
      <Sparkles size={15} aria-hidden="true" />
      <span>{children}</span>
    </span>
  );
}

export function AIChatComposer({ children, ...props }: ComponentProps<"form">) {
  return (
    <form {...props} className="composer ai-composer">
      {children}
    </form>
  );
}

export function AIAttachment({ children }: { children: ReactNode }) {
  const entrance = useEntrance();
  return <motion.figure {...entrance}>{children}</motion.figure>;
}

export function VoiceWave({ level }: { level: number | null }) {
  return (
    <span className="ai-wave" aria-hidden="true">
      {[0.5, 0.8, 1, 0.8, 0.5].map((scale, i) => (
        <i key={i} style={{ height: `${4 + (level ?? 0.2) * 18 * scale}px` }} />
      ))}
    </span>
  );
}

export function AISendButton(props: ComponentProps<"button">) {
  const reduced = useReducedMotion();
  return (
    <motion.button
      type="submit"
      disabled={props.disabled}
      className={props.className}
      aria-label={props["aria-label"]}
      title={props.title}
      whileHover={
        reduced || props.disabled ? undefined : { y: -2, scale: 1.025 }
      }
      whileTap={reduced || props.disabled ? undefined : { scale: 0.96 }}
    >
      {props.children}
    </motion.button>
  );
}
