"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { translate, type Locale } from "@/lib/i18n";

export function FirstCheckDemo({ locale }: { locale: Locale }) {
  const [submission, setSubmission] = useState<{ answer: "include" | "exclude" } | null>(null);
  const result = useRef<HTMLDivElement>(null);
  const answer = submission?.answer;
  const message = answer ? translate(locale, answer === "include" ? "home.demoCorrect" : "home.demoRetry") : undefined;

  useEffect(() => {
    if (submission) result.current?.focus();
  }, [submission]);
  function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const choice = new FormData(event.currentTarget).get("price");
    if (choice === "include" || choice === "exclude") setSubmission({ answer: choice });
  }
  return (
    <form className="home-demo" onSubmit={verify}>
      <fieldset>
        <legend>{translate(locale, "home.demoQuestion")}</legend>
        <label><input type="radio" name="price" value="include" required onChange={() => setSubmission(null)} />
          {translate(locale, "home.demoInclude")}
        </label>
        <label><input type="radio" name="price" value="exclude" onChange={() => setSubmission(null)} />
          {translate(locale, "home.demoExclude")}
        </label>
      </fieldset>
      <button className="home-outline" type="submit">{translate(locale, "home.demoCheck")}</button>
      <div ref={result} role={message ? "group" : undefined} aria-label={message}
        tabIndex={message ? -1 : undefined} className="home-demo-result" data-correct={answer === "include"}>
        {message && <span aria-hidden="true">{message}</span>}
      </div>
    </form>
  );
}
