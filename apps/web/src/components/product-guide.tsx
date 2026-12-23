"use client";

import { ManualLinks } from "./manual-links";
import { ArrowUpRight, BookOpen, ChevronDown, Compass, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { IsoPicture } from "@resana/ui/iso/picture";
import { chaptersPicture, Station } from "./hiring-scene";
import styles from "./hiring-scene.module.css";

type Props = {
  title: string;
  intro: string;
  sections: ReadonlyArray<readonly [string, string, string]>;
  prefix: string;
  fa: boolean;
};

function selectChapter(index: number) {
  window.location.hash = "step-" + index;
}

export function ProductGuide({ title, intro, sections, prefix, fa }: Props) {
  const [query, setQuery] = useState("");
  const [current, setCurrent] = useState(0);
  const field = useRef<HTMLInputElement>(null);
  const normalized = query.trim().toLocaleLowerCase();
  const entries = sections.map(([label, detail, path], index) => ({ label, detail, path, index }));
  const results = entries.filter(({ label, detail }) =>
    (label + " " + detail).toLocaleLowerCase().includes(normalized),
  );
  const groups = [
    fa ? "شروع کار" : "Getting started",
    fa ? "پیگیری و تصمیم" : "Review and decisions",
  ];
  const placeholder = fa ? "جست‌وجو در راهنما" : "Search the guide";
  useEffect(() => {
    function key(event: KeyboardEvent) {
      if (
        event.key === "/" &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.altKey &&
        document.activeElement !== field.current
      ) {
        event.preventDefault();
        field.current?.focus();
      }
    }
    function readHash() {
      const match = window.location.hash.match(/^#step-([0-3])$/);
      if (match) setCurrent(Number(match[1]));
    }
    readHash();
    window.addEventListener("hashchange", readHash);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("hashchange", readHash);
      window.removeEventListener("keydown", key);
    };
  }, []);
  return (
    <div className={styles.docs}>
      <aside>
        <label className={styles.search}>
          <Search size={17} aria-hidden />
          <input
            ref={field}
            value={query}
            type="search"
            aria-label={placeholder}
            placeholder={placeholder}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                setQuery("");
                field.current?.blur();
              }
              if (event.key === "Enter" && results[0]) {
                selectChapter(results[0].index);
              }
            }}
          />
          <kbd>/</kbd>
        </label>
        {results.length === 0 && (
          <p role="status">{fa ? "موردی پیدا نشد." : "No matching guide sections."}</p>
        )}
        {groups.map((group, i) => {
          const items = results.filter(({ index }) => Math.floor(index / 2) === i);
          if (!items.length) return null;
          return (
            <details open key={group + normalized}>
              <summary>
                {group}
                <ChevronDown size={14} aria-hidden />
              </summary>
              {items.map(({ label, index }) => (
                <a
                  href={"#step-" + index}
                  aria-current={current === index ? "location" : undefined}
                  key={label}
                >
                  <BookOpen size={16} aria-hidden />
                  {label}
                </a>
              ))}
            </details>
          );
        })}
        <a className="col-span-full" href="#resource-map">
          <Compass size={16} aria-hidden />
          {fa ? "راهنمای امکانات، گردش‌های کار و API" : "Handbook, workflows and API"}
        </a>
      </aside>
      <div className={styles.guide}>
        <header>
          <div>
            <h1>{title}</h1>
            <p>{intro}</p>
            <a href={prefix + sections[0]?.[2]}>
              {fa ? "شروع کار" : "Get started"} <ArrowUpRight size={17} aria-hidden />
            </a>
          </div>
          <IsoPicture
            scene={chaptersPicture}
            active={String(current)}
            onPress={(id) => {
              const chapter = entries.find((entry) => String(entry.index) === id);
              if (chapter) selectChapter(chapter.index);
            }}
          >
            {entries.map(({ label, index }) => (
              <a key={index} className="iso-pin" data-pin={index}
                title={label} aria-label={label} href={"#step-" + index}
                aria-current={current === index ? "location" : undefined}>
                {(index + 1).toLocaleString(fa ? "fa-IR" : "en")}
              </a>
            ))}
          </IsoPicture>
        </header>
        <ManualLinks fa={fa} />
        <h2>{fa ? "مراحل کار" : "Explore the workflow"}</h2>
        <nav aria-label={title}>
          {entries.map(({ label, index }) => (
            <a
              key={label}
              href={"#step-" + index}
              aria-current={current === index ? "location" : undefined}
            >
              <Station guide index={index} />
              {label}
            </a>
          ))}
        </nav>
        {entries.map(({ label, detail, path, index }) => (
          <section key={path} id={"step-" + index} tabIndex={-1}>
            <h2>{label}</h2>
            <p>{detail}</p>
            <a href={prefix + path}>
              {fa ? "باز کردن در برنامه" : "Open in app"} <ArrowUpRight size={17} aria-hidden />
            </a>
          </section>
        ))}
      </div>
    </div>
  );
}
