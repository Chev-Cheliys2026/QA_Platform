"use client";

import { useState, type FormEvent } from "react";

import { translate, type Locale } from "@/lib/i18n";

export function FirstCheckDemo({ locale }: { locale: Locale }) {
  const [answer, setAnswer] = useState<"include" | "exclude" | null>(null);
  function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const choice = new FormData(event.currentTarget).get("price");
    if (choice === "include" || choice === "exclude") setAnswer(choice);
  }
  return (
    <form className="home-demo" onSubmit={verify}>
      <fieldset>
        <legend>{translate(locale, "home.demoQuestion")}</legend>
        <label><input type="radio" name="price" value="include" required onChange={() => setAnswer(null)} />
          {translate(locale, "home.demoInclude")}
        </label>
        <label><input type="radio" name="price" value="exclude" onChange={() => setAnswer(null)} />
          {translate(locale, "home.demoExclude")}
        </label>
      </fieldset>
      <button className="home-outline" type="submit">{translate(locale, "home.demoCheck")}</button>
      <p role="status" className="home-demo-result" data-correct={answer === "include"}>
        {answer && translate(locale, answer === "include" ? "home.demoCorrect" : "home.demoRetry")}
      </p>
    </form>
  );
}
