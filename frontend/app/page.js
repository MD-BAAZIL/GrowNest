"use client";
import PhoneField from "./PhoneField";
import { useEffect, useRef, useState } from "react";
import {
  Sprout,
  ArrowRight,
  MessageCircle,
  PhoneCall,
  PhoneOff,
  AudioLines,
  GitBranch,
  ChartNoAxesCombined,
  CheckCheck,
  Send,
  Mic,
  Users,
  Clock,
  Menu,
  X,
  Check,
  CircleCheck,
  ArrowUpRight,
  Inbox,
} from "lucide-react";
import "./home.css";
const steps = [
  [
    PhoneCall,
    "Voice AI",
    "Call at the right time",
    "Invite a customer to a demo or arrange a callback. If the call goes unanswered, the journey can move to WhatsApp.",
    "voice",
  ],
  [
    MessageCircle,
    "WhatsApp",
    "Pick up the conversation",
    "See messages in a shared inbox. When a customer replies during a call, GrowNest gives the message priority and stops pending follow-ups.",
    "whatsapp",
  ],
  [
    GitBranch,
    "Journeys",
    "Give sales the full story",
    "A demo request creates a sales task. A callback request sets a reminder. An opt-out stops outreach across channels.",
    "journeys",
  ],
];
function Brand() {
  return (
    <a className="gnBrand" href="/">
      <Sprout />
      grownest
    </a>
  );
}
function Preview() {
  return (
    <div
      className="gnPreview"
      role="img"
      aria-label="Example journey connecting a voice call, a WhatsApp demo request, analytics and a sales handoff"
    >
      <div className="gnRing" />
      <div className="gnNode gnTop">
        <ChartNoAxesCombined />
        <span>Analytics</span>
      </div>
      <div className="gnCall">
        <div className="gnOrb">
          <AudioLines />
        </div>
        <strong>Nila · Voice AI</strong>
        <small>00:18</small>
        <div className="gnWave">
          {[
            6, 12, 22, 8, 19, 33, 23, 12, 17, 9, 22, 34, 13, 25, 19, 7, 14, 8,
            5,
          ].map((n, i) => (
            <i key={i} style={{ height: n + "px" }} />
          ))}
        </div>
        <div>
          <PhoneOff />
          <Mic />
        </div>
      </div>
      <div className="gnHub">
        <Sprout />
        grownest
      </div>
      <div className="gnPhone">
        <div>
          <MessageCircle />
          GrowNest
        </div>
        <small>Today</small>
        <span>Hi! How can we help?</span>
        <span>
          I'd like a demo.
          <CheckCheck />
        </span>
        <span>Great! I'll connect you with our team.</span>
        <div>
          Message <Send />
        </div>
      </div>
      <div className="gnNode gnBot">
        <GitBranch />
        <span>Customer journeys</span>
      </div>
    </div>
  );
}
function contactLink(phone) {
  return (
    "https://wa.me/" +
    phone.replace(/\D/g, "") +
    "?text=" +
    encodeURIComponent("Hello GrowNest, please continue my enquiry")
  );
}
export default function Site() {
  const [options, set] = useState({}),
    [sent, done] = useState(null),
    [error, fail] = useState(""),
    [pending, busy] = useState(false),
    [menu, toggle] = useState(false);
  const key = useRef("");
  useEffect(() => {
    fetch("/api/contact-options", { cache: "no-store" })
      .then((r) => r.json())
      .then(set)
      .catch(() =>
        fail("Could not reach the enquiry service. Please refresh."),
      );
  }, []);
  async function submit(e) {
    e.preventDefault();
    if (pending) return;
    const f = Object.fromEntries(new FormData(e.currentTarget));
    const phone = f.phone.replace(/[\s()-]/g, "");
    f.phone = /^[6-9]\d{9}$/.test(phone) ? "+91" + phone : phone;
    if (!/^\+[1-9]\d{7,14}$/.test(f.phone)) {
      fail("Enter 10 Indian mobile digits or a number with +country code.");
      return;
    }
    busy(true);
    fail("");
    try {
      key.current ||= crypto.randomUUID();
      const res = await fetch("/api/enquiries", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...f,
          request_id: key.current,
          consented: !!f.consented,
        }),
      });
      const result = await res.json().catch(() => {
      throw Error("API returned a non-JSON response (HTTP " + res.status + "). Check FastAPI on port 8000 and the journey before retrying.");
    });
      if (!res.ok)
        throw Error(
          Array.isArray(result.detail)
            ? result.detail.map((d) => d.loc.at(-1) + " " + d.msg).join(", ")
            : result.detail || "Please check your details.",
        );
      done({ ...result, preferred: f.preferred });
    } catch (err) {
      fail(err.message);
    } finally {
      busy(false);
    }
  }
  return (
    <div className="gn">
      <div className="gnNav">
        <div className="gnWidth">
          <Brand />
          <nav className={menu ? "gnOpen" : ""} onClick={() => toggle(false)}>
            <a href="#home">Home</a>
            {steps.map(([, n, , , s]) => (
              <a href={"#" + s} key={s}>
                {n}
              </a>
            ))}
            <a href="/admin">Admin login</a>
          </nav>
          <a className="gnBtn" href="#enquiry">
            Book a demo <ArrowRight />
          </a>
          <button
            aria-label="Toggle menu"
            className="gnMenu"
            onClick={() => toggle(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>
      </div>
      <div id="home" className="gnHero">
        <div className="gnWidth">
          <div className="gnSplit">
            <div className="gnIntro">
              <div className="gnTag">AI customer engagement</div>
              <h1>
                One journey for
                <br />
                <em>every customer.</em>
              </h1>
              <p>
                Connect website enquiries, AI calls and WhatsApp replies. Give
                your sales team the context to follow up at the right time.
              </p>
              <div className="gnActions">
                <a className="gnBtn" href="#enquiry">
                  Get started <ArrowRight />
                </a>
                <a href="#platform">
                  Explore the platform <ArrowUpRight />
                </a>
              </div>
            </div>
            <Preview />
          </div>
          <div className="gnStrip">
            {[
              [Inbox, "Lead capture", "Website enquiries"],
              [AudioLines, "AI voice", "Call outcomes"],
              [MessageCircle, "WhatsApp", "Shared inbox"],
              [Clock, "Reminders", "Timed follow-ups"],
              [Users, "Sales handoff", "Assigned tasks"],
            ].map(([I, n, d]) => (
              <div key={n}>
                <I />
                <strong>{n}</strong>
                <small>{d}</small>
              </div>
            ))}
          </div>
        </div>
      </div>
      <section className="gnWidth gnFeatures" id="platform">
        <div className="gnTag">How it works</div>
        <h2>Follow the customer’s lead.</h2>
        <div className="gnCards">
          {steps.map(([I, n, h, p, s]) => (
            <div key={s} id={s}>
              <I />
              <small>{n}</small>
              <h3>{h}</h3>
              <p>{p}</p>
              <a href="#enquiry">
                Ask about {n}
                <ArrowRight />
              </a>
            </div>
          ))}
        </div>
      </section>
      <section id="enquiry">
        <div className="gnWidth gnSplit">
          <div>
            <div className="gnTag">Contact us</div>
            <h2>
              Let’s plan your
              <br />
              first journey.
            </h2>
            <p>
              Tell us what you want to automate, from the first enquiry to the
              next sales conversation.
            </p>
            {[
              "Share your goals",
              "Choose a contact method",
              "Continue with our team",
            ].map((x) => (
              <div className="gnTick" key={x}>
                <CircleCheck />
                {x}
              </div>
            ))}
          </div>
          {sent ? (
            <div className="gnForm" role="status">
              <CircleCheck />
              <h3>Enquiry received</h3>
              {sent.whatsapp && sent.preferred !== "voice" ? (
                <>
                  <p>
                    Already chatting with us? Check WhatsApp for our reply.
                    Otherwise, open WhatsApp and send the prefilled message from
                    the number you entered.
                  </p>
                  <a
                    className="gnBtn"
                    href={contactLink(sent.whatsapp)}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <MessageCircle />
                    Continue on WhatsApp
                  </a>
                </>
              ) : (
                <p>
                  {sent.voice
                    ? "Your call request has been recorded. Please keep your phone nearby."
                    : "Thanks for sharing your details. Your enquiry is saved."}
                </p>
              )}
              <button
                type="button"
                onClick={() => {
                  done(null);
                  key.current = "";
                }}
              >
                New enquiry
              </button>
            </div>
          ) : (
            <form className="gnForm" onSubmit={submit}>
              <h3>Send an enquiry</h3>
              <div className="gnFields">
                <label>
                  Full name
                  <input
                    name="name"
                    placeholder="Arjun Kumar"
                    autoComplete="name"
                    maxLength={100}
                    required
                  />
                </label>
                <label>
                  WhatsApp number
                  <PhoneField/>
                </label>
              </div>
              <label>
                Email (optional)
                <input
                  name="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@company.com"
                />
              </label>
              <div className="gnFields">
                <label>
                  Interested in
                  <select name="product">
                    {[
                      "Website",
                      "Commerce",
                      "Voice AI",
                      "WhatsApp",
                      "Journeys",
                      "Consulting",
                    ].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Language
                  <select name="language">
                    <option>English</option>
                    <option>Tamil</option>
                    <option>Hindi</option>
                  </select>
                </label>
              </div>
              {options.voice ? (
                <label>
                  Contact preference
                  <select name="preferred">
                    <option value="voice">
                      AI call first, WhatsApp if missed
                    </option>
                    <option value="whatsapp">WhatsApp only</option>
                  </select>
                </label>
              ) : (
                <input
                  type="hidden"
                  name="preferred"
                  value={options.whatsapp ? "whatsapp" : "auto"}
                />
              )}
              <label>
                How can we help?
                <textarea
                  name="question"
                  placeholder="I’d like to automate missed-call follow-ups…"
                  maxLength={1000}
                />
              </label>
              <label className="gnConsent">
                <input name="consented" type="checkbox" required />I agree to{" "}
                {options.voice
                  ? "AI calls and WhatsApp follow-ups according to my preference"
                  : "WhatsApp follow-ups"}{" "}
                about my enquiry and AI processing of my replies.
              </label>
              {error && <div role="alert">{error}</div>}
              <button className="gnBtn" disabled={pending}>
                {pending ? "Submitting…" : "Submit enquiry"}
                <ArrowRight />
              </button>
            </form>
          )}
        </div>
      </section>
      <footer className="gnWidth">
        <Brand />
        <a href="#home">Back to top ↑</a>
        <a href="/admin">Admin login</a>
      </footer>
      {options.whatsapp && (
        <a
          className="gnFloat"
          aria-label="Chat on WhatsApp"
          href={contactLink(options.whatsapp)}
          target="_blank"
          rel="noopener noreferrer"
        >
          <MessageCircle />
        </a>
      )}
    </div>
  );
}
