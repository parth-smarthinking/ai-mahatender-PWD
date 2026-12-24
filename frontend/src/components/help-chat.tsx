"use client";

import { Bot, BookOpen, SendHorizontal, User } from "lucide-react";
import { Fragment, useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

import { Button } from "./ui/button";
import { Input } from "./ui/input";

export interface HelpEntry {
  id: string;
  keywords: string[];
  question: string;
  answer: string;
  source?: string;
  forBidders?: boolean; // listed apart on the officer's page
}

interface Message {
  from: "user" | "bot";
  text: string;
  source?: string;
}

/** English keywords match as whole words ("rate" is not in "generate"), also in the plural. */
function has(question: string, keyword: string): boolean {
  if (/^[\w ]+$/.test(keyword)) return new RegExp(`\\b${keyword}(s|es)?\\b`, "i").test(question);
  return question.includes(keyword);
}

/**
 * Help desk chat. For now ready answers are picked by keyword match (no AI); the
 * backend help desk (step 12) will search the real manuals and cite the section.
 */
export function HelpChat({
  entries,
  labels,
}: {
  entries: HelpEntry[];
  labels: { greeting: string; placeholder: string; send: string; suggestions: string; bidderQuestions: string; fallback: string; source: string };
}) {
  const [messages, setMessages] = useState<Message[]>([{ from: "bot", text: labels.greeting }]);
  const [input, setInput] = useState("");
  const [thinking, setThinking] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, thinking]);

  function findAnswer(text: string): HelpEntry | undefined {
    let best: { entry: HelpEntry; score: number } | undefined;
    for (const entry of entries) {
      const score = entry.keywords.filter((k) => has(text, k)).length + (entry.question === text ? 10 : 0);
      if (score > 0 && (!best || score > best.score)) best = { entry, score };
    }
    return best?.entry;
  }

  function ask(text: string) {
    const question = text.trim();
    if (!question || thinking) return;
    setMessages((m) => [...m, { from: "user", text: question }]);
    setInput("");
    setThinking(true);
    setTimeout(() => {
      const hit = findAnswer(question);
      setMessages((m) => [
        ...m,
        hit ? { from: "bot", text: hit.answer, source: hit.source } : { from: "bot", text: labels.fallback },
      ]);
      setThinking(false);
    }, 600);
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="flex h-[min(640px,70svh)] flex-col overflow-hidden rounded-2xl border bg-card shadow-xs lg:col-span-2">
        <div className="flex-1 space-y-4 overflow-y-auto p-5" aria-live="polite">
          {messages.map((m, i) => (
            <div key={i} className={cn("flex gap-3", m.from === "user" && "flex-row-reverse")}>
              <span
                className={cn(
                  "grid size-9 shrink-0 place-items-center rounded-full",
                  m.from === "bot" ? "bg-primary text-primary-foreground" : "bg-secondary text-primary",
                )}
              >
                {m.from === "bot" ? <Bot className="size-5" aria-hidden /> : <User className="size-5" aria-hidden />}
              </span>
              <div
                className={cn(
                  "max-w-[85%] rounded-2xl px-4 py-3 text-[15px] leading-relaxed whitespace-pre-line",
                  m.from === "bot" ? "rounded-tl-sm bg-muted" : "rounded-tr-sm bg-primary text-primary-foreground",
                )}
              >
                {m.text}
                {m.source && (
                  <p className="mt-2 flex items-center gap-1.5 border-t pt-2 text-xs text-muted-foreground">
                    <BookOpen className="size-3.5" aria-hidden />
                    {labels.source}: {m.source}
                  </p>
                )}
              </div>
            </div>
          ))}
          {thinking && (
            <div className="flex gap-3">
              <span className="grid size-9 place-items-center rounded-full bg-primary text-primary-foreground">
                <Bot className="size-5" aria-hidden />
              </span>
              <div className="flex items-center gap-1 rounded-2xl bg-muted px-4 py-3">
                {[0, 150, 300].map((d) => (
                  <span key={d} className="size-2 animate-bounce rounded-full bg-muted-foreground/60" style={{ animationDelay: `${d}ms` }} />
                ))}
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>
        <form
          className="flex gap-2 border-t p-3"
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
        >
          <Input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={labels.placeholder}
            className="h-12 text-[15px]"
            aria-label={labels.placeholder}
          />
          <Button type="submit" size="lg" disabled={!input.trim() || thinking} aria-label={labels.send}>
            <SendHorizontal className="size-5" aria-hidden />
            <span className="hidden sm:inline">{labels.send}</span>
          </Button>
        </form>
      </div>

      <aside className="space-y-3">
        {[false, true].map((forBidders) => {
          const list = entries.filter((e) => !!e.forBidders === forBidders);
          return list.length > 0 && (
            <Fragment key={String(forBidders)}>
              <h2 className={cn("font-semibold", forBidders && "pt-3")}>{forBidders ? labels.bidderQuestions : labels.suggestions}</h2>
              {list.map((e) => (
                <button suppressHydrationWarning
                  key={e.id}
                  type="button"
                  onClick={() => ask(e.question)}
                  className="block w-full rounded-xl border bg-card px-4 py-3 text-left text-[15px] transition-colors hover:border-primary/40 hover:bg-secondary/50"
                >
                  {e.question}
                </button>
              ))}
            </Fragment>
          );
        })}
      </aside>
    </div>
  );
}
