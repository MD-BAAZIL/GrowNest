"use client";
import PhoneField from "../PhoneField";
import { useEffect, useState, useRef } from "react";
import {
  Zap,
  LayoutDashboard,
  Users,
  GitBranch,
  Workflow,
  PhoneCall,
  MessageCircle,
  ScrollText,
  Plug,
  CheckSquare,
  Plus,
  Search,
  Download,
  ArrowRight,
  ChevronRight,
  Clock,
  Menu,
  X,
  LogOut,
  Send,
  Pause,
  Play,
  RefreshCw,
  Trash2,
  ArrowUp,
  UserRound,
  Clipboard,
  ExternalLink,
  Check,
  Activity,
  ListFilter,
} from "lucide-react";
const nav = {
  Overview: { Dashboard: LayoutDashboard },
  CRM: { Leads: Users, "Sales tasks": CheckSquare },
  Automation: {
    Journeys: GitBranch,
    Workflows: Workflow,
    "Call logs": PhoneCall,
  },
  Channels: { WhatsApp: MessageCircle },
  Workspace: { "Audit log": ScrollText, Integrations: Plug },
};
const phases = [
  "New",
  "Calling",
  "Waiting",
  "Nurturing",
  "Callback",
  "Interested",
  "Closed",
  "Review",
];
const triggers = [
    "lead_created",
    "interested",
    "callback",
    "no_answer",
    "inactive",
    "declined",
    "unknown",
  ],
  actions = [
    "call",
    "followup",
    "reactivate",
    "callback",
    "handoff",
    "review",
    "finish",
  ];
const date = (t) =>
  t
    ? new Date(t * 1000).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
const title = (s) => s?.replaceAll("_", " ") || "—";
const id = () => crypto.randomUUID();
async function api(path, data) {
  const multipart = data instanceof FormData;
  const res = await fetch("/api/" + path, {
    cache: "no-store",
    headers: {
      ...(!multipart ? { "Content-Type": "application/json" } : {}),
      "X-GrowNest-Console": "1",
    },
    ...(data
      ? { method: "POST", body: multipart ? data : JSON.stringify(data) }
      : {}),
  });
  const out = await res.json().catch(() => {
    throw Error(
      "API returned a non-JSON response (HTTP " +
        res.status +
        "). Check FastAPI on port 8000 and the journey before retrying.",
    );
  });
  if (res.status === 404 && path.startsWith("admin/leads/") && !data)
    throw Object.assign(new Error("Enquiry no longer exists"), { status: 404 });
  if (
    res.status === 404 &&
    (path.endsWith("/delete") || path.endsWith("/sync-twilio")) &&
    out.detail === "Not Found"
  )
    throw Error(
      "Route missing. Restart the updated GrowNest API on port 8000.",
    );
  if (!res.ok)
    throw Error(
      Array.isArray(out.detail)
        ? out.detail.map((i) => i.loc.at(-1) + " " + i.msg).join(", ")
        : out.detail || "Request failed",
    );
  return out;
}
function Logo() {
  return (
    <div className="logo">
      <Zap />
      <div>
        GrowNest<small>GrowNest HQ</small>
      </div>
    </div>
  );
}
function Badge({ v }) {
  return <span className={"badge " + v}>{title(v)}</span>;
}
function Avatar({ name }) {
  return (
    <span className={"avatar a" + ((name.charCodeAt(0) + name.length) % 5)}>
      {name[0]}
    </span>
  );
}
function Select({ v, set, items }) {
  return (
    <select value={v} onChange={(e) => set(e.target.value)}>
      {items.map((i) => (
        <option key={i} value={i}>
          {title(i)}
        </option>
      ))}
    </select>
  );
}
function SearchBox({ v, set }) {
  return (
    <label className="search">
      <Search />
      <input
        placeholder="Search name, phone, email…"
        value={v}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  );
}
function Enquiry({ done }) {
  const [msg, M] = useState(""),
    [busy, B] = useState(false),
    key = useRef("");
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        B(true);
        try {
          const f = Object.fromEntries(new FormData(e.currentTarget));
          key.current ||= id();
          const r = await api("enquiries", {
            ...f,
            consented: !!f.consented,
            request_id: key.current,
          });
          done(r.id);
        } catch (err) {
          M(err.message);
        } finally {
          B(false);
        }
      }}
    >
      <label>
        Full name
        <input name="name" required maxLength={100} />
      </label>
      <label>
        Phone number
        <PhoneField />
      </label>
      <label>
        Email
        <input type="email" name="email" />
      </label>
      <div className="pair">
        <label>
          Product
          <input name="product" defaultValue="Website" required />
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
      <label>
        Enquiry
        <textarea name="question" placeholder="How can we help?" />
      </label>
      <label className="inline">
        <input type="checkbox" name="consented" required /> I agree to AI calls
        and WhatsApp follow-ups about this enquiry.
      </label>
      {msg && <em>{msg}</em>}
      <button disabled={busy} className="primary">
        Submit enquiry <ArrowRight />
      </button>
    </form>
  );
}
function Editor({ data, save, result, publishing }) {
  const [cfg, C] = useState(data.config);
  const editor = useRef();
  function publish() {
    for (const field of editor.current.querySelectorAll("textarea")) {
      if (
        field.value
          .split("\n")
          .some((l) => l.trim() && !/^[^=]+=[^=]+$/.test(l.trim()))
      ) {
        field.focus();
        alert("Enter one mapping per line, e.g. Website = Web solutions");
        return;
      }
    }
    save(cfg);
  }
  function rule(i, x) {
    C({
      ...cfg,
      rules: cfg.rules.map((r, j) => (i === j ? { ...r, ...x } : r)),
    });
  }
  function list(rules) {
    C({ ...cfg, rules });
  }
  return (
    <>
      <div className="bar">
        <div>
          <h1>Journey workflow</h1>
          <small>
            Version {data.version} · Publishing applies to new leads only
          </small>
        </div>
        <button
          type="button"
          className="primary"
          disabled={publishing}
          onClick={publish}
        >
          <Check />
          {publishing ? "Publishing…" : "Publish workflow"}
        </button>
      </div>
      {result && (
        <div className="publishNotice" role="status">
          {result}
        </div>
      )}
      <section aria-label="Available lifecycle steps" className="flow">
        {[
          ["Enquiry", Users],
          ["Assign team", Workflow],
          ["Match event", GitBranch],
          ["Run action", Activity],
          ["Update CRM", CheckSquare],
        ].map(([name, Icon], i) => (
          <div key={name}>
            {i > 0 && <ChevronRight />}
            <span>
              <Icon />
              {name}
            </span>
          </div>
        ))}
      </section>
      <div className="panel">
        <h3>Lead assignment</h3>
        <p>
          Match product first, then language. Unmatched leads go to the default
          team.
        </p>
        <div className="pair">
          <label>
            Default team
            <input
              value={cfg.default_team}
              onChange={(e) => C({ ...cfg, default_team: e.target.value })}
            />
          </label>
          <label>
            Inactivity delay (minutes)
            <input
              type="number"
              min={1}
              value={cfg.inactivity_minutes}
              onChange={(e) =>
                C({ ...cfg, inactivity_minutes: +e.target.value })
              }
            />
          </label>
        </div>
        <div className="pair" style={{ marginBlock: 16 }}>
          <label>
            Response reminders
            <select
              value={String(cfg.auto_reminders ?? true)}
              onChange={(e) =>
                C({ ...cfg, auto_reminders: e.target.value === "true" })
              }
            >
              <option value="true">Automatic sales task</option>
              <option value="false">Off</option>
            </select>
          </label>
          <label>
            Reminder delay (minutes)
            <input
              type="number"
              min={1}
              max={525600}
              value={cfg.reminder_minutes ?? 30}
              onChange={(e) => C({ ...cfg, reminder_minutes: +e.target.value })}
            />
          </label>
          <label>
            Inactive customers
            <select
              value={String(cfg.auto_reactivation ?? true)}
              onChange={(e) =>
                C({ ...cfg, auto_reactivation: e.target.value === "true" })
              }
            >
              <option value="true">Start reactivation</option>
              <option value="false">Off</option>
            </select>
          </label>
        </div>
        <p>
          Unclear replies and callback requests without a confirmed time create
          sales reminders. Interested replies use the handoff rule and team
          representative. Set the inactive branch to reactivate. Without an
          eligible WhatsApp message, sales receives a task.
        </p>
        <div className="maps" ref={editor}>
          {["product_teams", "language_teams", "representatives"].map(
            (k, i) => (
              <label key={k}>
                {
                  [
                    "Product → team",
                    "Language → team",
                    "Team → representative",
                  ][i]
                }
                <textarea
                  placeholder="Tamil = South"
                  defaultValue={Object.entries(cfg[k])
                    .map((p) => p.join(" = "))
                    .join("\n")}
                  onChange={(e) =>
                    C({
                      ...cfg,
                      [k]: Object.fromEntries(
                        e.target.value
                          .split("\n")
                          .filter((l) => l.trim())
                          .map((l) => l.split("=").map((x) => x.trim())),
                      ),
                    })
                  }
                />
              </label>
            ),
          )}
        </div>
      </div>
      <div className="panel">
        <div className="bar">
          <h3>IF / ELSE branches</h3>
          <button
            onClick={() =>
              list([
                ...cfg.rules,
                {
                  trigger: "unknown",
                  phase: "*",
                  product: "",
                  language: "",
                  delay_minutes: 0,
                  retries: 2,
                  action: "review",
                },
              ])
            }
          >
            <Plus />
            Rule
          </button>
        </div>
        <p>
          First match wins. Blank fields and * match all. Otherwise, send to
          review. STOP always closes the journey.
        </p>
        <div className="scroll">
          <table className="rules">
            <thead>
              <tr>
                {[
                  "IF event",
                  "Stage",
                  "Product",
                  "Language",
                  "THEN",
                  "Delay (min)",
                  "Retries",
                  "Order",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cfg.rules.map((r, i) => (
                <tr key={i}>
                  <td>
                    <Select
                      v={r.trigger}
                      items={triggers}
                      set={(trigger) => rule(i, { trigger })}
                    />
                  </td>
                  <td>
                    <Select
                      v={r.phase}
                      items={["*", ...phases]}
                      set={(phase) => rule(i, { phase })}
                    />
                  </td>
                  {["product", "language"].map((k) => (
                    <td key={k}>
                      <input
                        placeholder="Any"
                        value={r[k]}
                        onChange={(e) => rule(i, { [k]: e.target.value })}
                      />
                    </td>
                  ))}
                  <td>
                    <Select
                      v={r.action}
                      items={actions}
                      set={(action) => rule(i, { action })}
                    />
                  </td>
                  {["delay_minutes", "retries"].map((k) => (
                    <td key={k}>
                      <input
                        type="number"
                        min={0}
                        value={r[k]}
                        onChange={(e) => rule(i, { [k]: +e.target.value })}
                      />
                    </td>
                  ))}
                  <td>
                    <div className="row">
                      <button
                        title="Move up"
                        disabled={!i}
                        onClick={() => {
                          const a = [...cfg.rules];
                          a.splice(i - 1, 0, ...a.splice(i, 1));
                          list(a);
                        }}
                      >
                        <ArrowUp />
                      </button>
                      <button
                        title="Remove"
                        onClick={() =>
                          list(cfg.rules.filter((_, j) => j !== i))
                        }
                      >
                        <Trash2 />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
function Connections({ data }) {
  const [active, A] = useState({}),
    [panel, P] = useState(""),
    [busy, B] = useState(false),
    [note, N] = useState(""),
    [target, T] = useState("");
  useEffect(() => {
    api("admin/crm")
      .then(A)
      .catch((e) => N(e.message));
  }, []);
  const leads = data.leads.filter(
    (l) =>
      !l.request_id.startsWith("sample-") &&
      !l.opted_out &&
      l.control !== "cancelled" &&
      l.email?.trim(),
  );
  const lead = leads.find((l) => l.id === target);
  async function act(id, op, body = {}) {
    B(true);
    N("");
    try {
      const out = await api("admin/crm/" + id + "/" + op, body);
      if (op.startsWith("sync/")) N("Contact synced · Record " + out.record);
      else {
        A(out);
        P("");
        T("");
        N(
          op === "connect"
            ? "Connected. Choose a contact to sync."
            : "Disconnected.",
        );
      }
    } catch (e) {
      N(e.message);
    } finally {
      B(false);
    }
  }
  return (
    <section className="connections">
      <h2>Customer relationship management</h2>
      <p>Connect your CRM and choose which contact to create or update.</p>
      <div className="crmGrid">
        {["hubspot", "zoho"].map((id) => {
          const hub = id === "hubspot",
            name = hub ? "HubSpot" : "Zoho CRM",
            connected = active[id]?.expires > Date.now() / 1000;
          return (
            <section className="crmCard" key={id}>
              <div className="row">
                <span className={"brandTile " + id}>{hub ? "H" : "Z"}</span>
                <div className="grow">
                  <h2>{name}</h2>
                  <small>
                    {connected
                      ? "Connected until " + date(active[id].expires) + " IST"
                      : "Contacts"}
                  </small>
                </div>
                {connected && <Check />}
              </div>
              <p>
                {hub
                  ? "Match contacts by email using a private app."
                  : "Match contacts by email in your Zoho region."}
              </p>
              <div className="row">
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => {
                    P(panel === id ? "" : id);
                    N("");
                    T("");
                  }}
                >
                  {panel === id
                    ? "Close"
                    : connected
                      ? "Choose contact"
                      : "Connect"}
                </button>
                {connected && (
                  <button disabled={busy} onClick={() => act(id, "disconnect")}>
                    Disconnect
                  </button>
                )}
              </div>
              {panel === id &&
                (connected ? (
                  <div className="crmForm">
                    <label>
                      Contact
                      <select
                        value={target}
                        onChange={(e) => {
                          T(e.target.value);
                          N("");
                        }}
                      >
                        <option value="">Select a contact</option>
                        {leads.map((l) => (
                          <option key={l.id} value={l.id}>
                            {l.name} · {l.email}
                          </option>
                        ))}
                      </select>
                    </label>
                    {lead ? (
                      <p>
                        Send {lead.name}, {lead.phone} and {lead.email} to{" "}
                        {name}. Matching contacts will be updated.
                      </p>
                    ) : (
                      <small>
                        Only real enquiries with an email are listed. Opt-outs
                        and cancelled journeys are excluded.
                      </small>
                    )}
                    <button
                      className="primary"
                      disabled={busy || !lead}
                      onClick={() => act(id, "sync/" + target)}
                    >
                      <RefreshCw />
                      {busy ? "Syncing…" : "Sync contact"}
                    </button>
                  </div>
                ) : (
                  <form
                    className="crmForm"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const f = e.currentTarget;
                      const body = Object.fromEntries(new FormData(f));
                      f.elements.token.value = "";
                      act(id, "connect", body);
                    }}
                  >
                    {!hub && (
                      <label>
                        Data centre
                        <select name="region">
                          <option value="in">India</option>
                          <option value="us">US</option>
                          <option value="eu">EU</option>
                          <option value="au">Australia</option>
                        </select>
                      </label>
                    )}
                    <label>
                      {hub ? "Private app access token" : "OAuth access token"}
                      <input
                        required
                        name="token"
                        type="password"
                        autoComplete="off"
                        placeholder="Paste access token"
                      />
                    </label>
                    <small>
                      Requires contact read and write permissions. The server
                      keeps this token in memory for up to one hour. Sign out or
                      disconnect to clear it.
                    </small>
                    <button className="primary" disabled={busy}>
                      {busy ? "Checking…" : "Verify connection"}
                    </button>
                  </form>
                ))}
            </section>
          );
        })}
      </div>
      {note && (
        <p className="crmNote" role="status">
          {note}
        </p>
      )}
      <h2>Communication channels</h2>
      <div className="crmCard">
        {[
          [MessageCircle, "WhatsApp", data.live ? "Enabled" : "Off"],
          [PhoneCall, "Twilio Voice", data.voice ? "Enabled" : "Off"],
          [
            Zap,
            data.ai_name === "gemini" ? "Gemini" : "AI assistant",
            data.ai ? "Configured" : "Off",
          ],
        ].map(([Icon, name, state]) => (
          <div key={name} className="line">
            <Icon />
            <b className="grow">{name}</b>
            <Badge v={state} />
          </div>
        ))}
      </div>
    </section>
  );
}

function GeminiOverview({ d }) {
  const [busy, B] = useState(false),
    [summary, S] = useState(""),
    [error, E] = useState("");
  const lead = d.lead;
  async function generate() {
    B(true);
    E("");
    try {
      const out = await api("admin/leads/" + lead.id + "/overview", {});
      S(out.summary);
    } catch (err) {
      E(err.message);
    } finally {
      B(false);
    }
  }
  return (
    <section className="journeyBrief">
      <div className="row">
        <Zap />
        <b>Gemini overview</b>
      </div>
      <small>
        {lead.phase} · {lead.owner || lead.team} · {lead.control}
      </small>
      {summary ? (
        <p>{summary}</p>
      ) : (
        <p>
          Summarize recent calls, WhatsApp replies and pending tasks with
          Gemini.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <button type="button" disabled={busy} onClick={generate}>
        {busy
          ? "Summarizing…"
          : summary
            ? "Refresh overview"
            : "Generate overview"}
      </button>
    </section>
  );
}
function Details({ d, run, close, chat, remove }) {
  const l = d.lead;
  const entries = [
    ...d.audit,
    ...(d.wa?.history || d.saved_wa || []).map((m) => ({
      created: m.created,
      message:
        (m.incoming ? "Customer · WhatsApp" : "Business · WhatsApp") +
        " · " +
        m.body +
        " (" +
        m.state +
        ", synced)",
    })),
    ...d.events.map((e) => {
      let p = JSON.parse(e.payload);
      return {
        created: e.received,
        message:
          (e.kind === "whatsapp_reply"
            ? "Customer · WhatsApp"
            : title(e.kind)) +
          " · " +
          [
            p.question,
            p.speech ?? p.text,
            p.outcome,
            e.state !== "processed" ? e.state : "",
          ]
            .filter(Boolean)
            .join(" "),
      };
    }),
    ...d.interactions.map((x) => ({ ...x, message: x.body })),
  ].sort((a, b) => b.created - a.created);
  return (
    <>
      <div className="bar">
        <h2>Journey details</h2>
        <button onClick={close}>
          <X />
        </button>
      </div>
      <div className="row">
        <Avatar name={l.name} />
        <div>
          <h3>{l.name}</h3>
          <small>
            {l.phone} · {l.email}
          </small>
        </div>
      </div>
      <p>
        {l.product} · {l.team} · {l.language} · v{l.workflow}
      </p>
      <div className="row">
        <Badge v={l.crm} />
        <Badge v={l.control} />
        <button onClick={chat}>
          <MessageCircle />
          Inbox
        </button>
      </div>
      {l.control !== "cancelled" && (
        <div className="row pad">
          <button
            onClick={() =>
              run("control", {
                op: l.control === "paused" ? "resume" : "pause",
              })
            }
          >
            {l.control === "paused" ? (
              <>
                <Play />
                Resume
              </>
            ) : (
              <>
                <Pause />
                Pause
              </>
            )}
          </button>
          <button
            onClick={() =>
              confirm("Cancel this journey and its pending actions?") &&
              run("control", { op: "cancel" })
            }
          >
            Cancel journey
          </button>
        </div>
      )}
      <GeminiOverview d={d} />
      <div style={{ margin: "16px 0" }}>
        <DeleteFromInbox lead={l} remove={remove} />
      </div>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          run("assign", { owner: e.target.owner.value });
        }}
      >
        <input
          name="owner"
          defaultValue={l.owner}
          placeholder="Representative"
          required
        />
        <button>Assign</button>
      </form>
      {d.sales_tasks
        .filter((t) => t.status === "Open")
        .map((t) => (
          <p key={t.id}>
            <b>{t.owner}</b> · {t.note}
          </p>
        ))}
      {d.sales_tasks.some((t) => t.status === "Open") && (
        <button
          className="pad primary"
          onClick={() =>
            confirm("Complete the sales task and close this journey?") &&
            run("complete", {})
          }
        >
          <Check />
          Complete sales task
        </button>
      )}
      <h3 className="pad">Actions</h3>
      {d.actions.map((a) => (
        <div className="line" key={a.id}>
          <div>
            {title(a.kind)}
            <small>
              {date(a.due)} ·{" "}
              {a.error || d.receipts.find((r) => r.action === a.id)?.status}
            </small>
          </div>
          {a.state === "failed" ? (
            <button
              onClick={() => run("control", { op: "retry", action_id: a.id })}
            >
              Retry
            </button>
          ) : (
            <Badge v={a.state} />
          )}
        </div>
      ))}
      <h3 className="pad">Interaction timeline</h3>
      {d.wa && !l.request_id.startsWith("sample-") && (
        <SyncTwilio d={d} run={run} />
      )}
      {entries.map((x, i) => (
        <div key={i} className="entry">
          {x.message}
          <small>{date(x.created)}</small>
        </div>
      ))}
    </>
  );
}
function ReplyEditor({ d, msg, change, sending, free }) {
  const [busy, B] = useState(false),
    [note, N] = useState("");
  async function draft() {
    B(true);
    N("");
    try {
      const out = await api("admin/leads/" + d.lead.id + "/gemini-draft", {
        text: msg,
      });
      change(out.text);
      N("Gemini draft · Review before sending");
    } catch (e) {
      N(e.message);
    } finally {
      B(false);
    }
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(msg);
      N("Draft copied");
    } catch {
      N("Select the text and copy it manually.");
    }
  }
  return (
    <div className="replyEditor">
      <div className="row">
        <b className="grow">Your reply</b>
        <button type="button" disabled={busy || sending} onClick={draft}>
          <Zap />
          {busy
            ? "Drafting…"
            : msg.trim()
              ? "Polish with Gemini"
              : "Draft with Gemini"}
        </button>
      </div>
      <textarea
        aria-label="WhatsApp reply"
        rows={2}
        maxLength={1500}
        disabled={busy || sending}
        placeholder="Type a message…"
        value={msg}
        onChange={(e) => {
          N("");
          change(e.target.value);
        }}
        onKeyDown={(e) => {
          if (
            free &&
            e.key === "Enter" &&
            !e.shiftKey &&
            !e.nativeEvent.isComposing
          ) {
            e.preventDefault();
            e.currentTarget.form.requestSubmit();
          }
        }}
      />
      <small role="status">
        {note ||
          "Gemini uses up to 8 recent messages and your draft when clicked."}
      </small>
      <div className="row replyButtons">
        <button type="button" disabled={busy || !msg.trim()} onClick={copy}>
          <Clipboard />
          Copy
        </button>
        {free ? (
          <button className="primary" disabled={sending || busy || !msg.trim()}>
            <Send />
            {sending ? "Queuing…" : "Send via Twilio"}
          </button>
        ) : (
          <button
            type="button"
            className="primary"
            disabled={busy || !msg.trim()}
            onClick={() => {
              window.open(
                "https://wa.me/" +
                  d.lead.phone.replace(/\D/g, "") +
                  "?text=" +
                  encodeURIComponent(msg.trim()),
                "_blank",
                "noopener,noreferrer",
              );
            }}
          >
            <ExternalLink />
            Open WhatsApp
          </button>
        )}
      </div>
      {!free && (
        <small>
          Opens your own WhatsApp. Press Send there. These messages won’t sync
          to Twilio.
        </small>
      )}
    </div>
  );
}

function WhatsAppComposer({ d, run }) {
  const [tab, setTab] = useState("write");
  const l = d.lead,
    w = d.wa;
  const [msg, M] = useState(""),
    [sending, S] = useState(false),
    [values, V] = useState({}),
    [copied, C] = useState("");
  const request = useRef("");
  const reason =
    !w || l.request_id.startsWith("sample-")
      ? "Read only · Select a real contact with Twilio enabled"
      : l.opted_out || w.blocked
        ? "Customer opted out"
        : l.control !== "active"
          ? "Journey " + l.control
          : l.phase === "Calling"
            ? "Call status pending. If the call ended, click Sync Twilio above."
            : d.events.some((e) => e.state === "pending")
              ? "Processing customer response…"
              : "";
  const free = w?.open && !w?.trial;
  const template =
    !free && w?.template && w?.can_template !== false && w.template;
  const preview =
    template &&
    template.text.replace(/{{(\d+)}}/g, (all, k) => values[k]?.trim() || all);
  const valid = template
    ? template.keys.every((k) => values[k]?.trim())
    : free && msg.trim();
  const link =
    w?.sender &&
    "https://wa.me/" +
      w.sender.replace(/^\+/, "") +
      "?text=" +
      encodeURIComponent(
        w.join || "Hello GrowNest, please continue my enquiry",
      );
  async function submit(e) {
    e.preventDefault();
    if (reason || sending || !valid) return;
    S(true);
    request.current ||= id();
    try {
      const body = template
        ? { template_sid: template.sid, variables: values }
        : { text: msg };
      if (await run("reply", { id: request.current, ...body })) {
        M("");
        V({});
        request.current = "";
      }
    } finally {
      S(false);
    }
  }
  if (reason) return <div className="waInfo">{reason}</div>;
  const writing = free || (w.trial && tab === "write");
  return (
    <form
      className="waSend"
      onSubmit={(e) => {
        if (writing && !free) e.preventDefault();
        else submit(e);
      }}
    >
      {w.trial && (
        <div className="row waTabs">
          <button
            type="button"
            className={writing ? "dark" : "quiet"}
            onClick={() => setTab("write")}
          >
            Write reply
          </button>
          <button
            type="button"
            className={!writing ? "dark" : "quiet"}
            onClick={() => setTab("template")}
          >
            Twilio template
          </button>
        </div>
      )}
      {writing ? (
        <>
          {free && (
            <div className="waInfo">Free replies until {date(w.until)} IST</div>
          )}
          <ReplyEditor
            d={d}
            msg={msg}
            change={(v) => {
              request.current = "";
              M(v);
            }}
            sending={sending}
            free={free}
          />
        </>
      ) : w.trial && !template ? (
        <div className="waInfo">
          {!w.template
            ? "No approved WhatsApp template is available."
            : "Recorded consent or a recent customer reply is required."}
        </div>
      ) : (
        <>
          <div className="waInfo">
            {free ? (
              <b>Free replies until {date(w.until)} IST</b>
            ) : (
              <>
                <b>
                  {template
                    ? w.trial
                      ? "Twilio trial · Send an approved message"
                      : "Approved template"
                    : "Waiting for a customer message"}
                </b>
                {template ? (
                  <>
                    <p>{preview}</p>
                    {template.keys.map((k) => (
                      <input
                        key={k}
                        required
                        maxLength={200}
                        disabled={sending}
                        placeholder={"Value for {{" + k + "}}"}
                        value={values[k] || ""}
                        onChange={(e) => {
                          request.current = "";
                          V({ ...values, [k]: e.target.value });
                        }}
                      />
                    ))}
                  </>
                ) : (
                  <p>
                    {w.join
                      ? "Ask the customer to join the Sandbox, then send Hi."
                      : "Ask the customer to send Hi on WhatsApp after joining the Sandbox."}{" "}
                    Their message opens a 24-hour reply window.
                  </p>
                )}
                {link && !w.trial && (
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(link);
                        C("Link copied");
                      } catch {
                        C(link);
                      }
                    }}
                  >
                    <Clipboard />
                    {copied ||
                      (w.join
                        ? "Copy Sandbox join link"
                        : "Copy customer chat link")}
                  </button>
                )}
              </>
            )}
          </div>
          {template && (
            <div className="row compose">
              <span className="grow">To {l.phone}</span>
              <button className="primary" disabled={sending || !valid}>
                <Send />
                {sending ? "Queuing…" : "Send template"}
              </button>
            </div>
          )}
        </>
      )}
    </form>
  );
}
function DeleteFromInbox({ lead, remove, compact = false }) {
  const [error, E] = useState("");
  const [shown, show] = useState(false);
  useEffect(() => {
    if (shown) box.current?.showModal();
  }, [shown]);
  const box = useRef(null);
  const [busy, setBusy] = useState(false);
  return (
    <>
      <button
        type="button"
        className={compact ? "waRemove rowDelete" : "waRemove"}
        title="Delete enquiry"
        aria-label="Delete enquiry"
        onClick={(e) => {
          e.stopPropagation();
          E("");
          show(true);
        }}
      >
        <Trash2 />
        <span>{compact ? "Delete" : "Delete enquiry"}</span>
      </button>
      {shown && (
        <dialog
          onClose={() => show(false)}
          onClick={(e) => e.stopPropagation()}
          className="waPicker waConfirm"
          ref={box}
          aria-label="Confirm enquiry deletion"
          onCancel={(e) => {
            if (busy) e.preventDefault();
          }}
        >
          <h2>Delete this enquiry?</h2>
          <b>
            {lead.name} · {lead.phone}
          </b>
          <p>
            This permanently removes the local enquiry, messages, tasks and
            journey history. Twilio and external CRM records stay unchanged.
            Opt-outs are kept.
          </p>
          {error && <p role="alert">{error}</p>}
          <div className="row">
            <button
              type="button"
              disabled={busy}
              onClick={() => box.current.close()}
            >
              Keep enquiry
            </button>
            <button
              className="waDanger"
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                E("");
                const ok = await remove(lead.id, E);
                if (ok) box.current?.close();
                else {
                  setBusy(false);
                }
              }}
            >
              {busy ? "Deleting…" : "Delete permanently"}
            </button>
          </div>
        </dialog>
      )}
    </>
  );
}
function SyncTwilio({ d, run }) {
  const [busy, setBusy] = useState(false);
  const reason = d.lead.request_id.startsWith("sample-")
    ? "Sample chat · Select a real enquiry"
    : !d.wa
      ? d.live === false
        ? "Local mode · Enable Twilio on the API server"
        : "Update the backend on port 8000 and restart it"
      : "";
  return (
    <div className="row waSync">
      <span className="grow">
        {reason ||
          (d.wa.trial ? "Try out WhatsApp" : "WhatsApp") + " · " + d.wa.sender}
      </span>
      <button
        disabled={busy || !!reason}
        onClick={async () => {
          setBusy(true);
          try {
            await run("sync-twilio", {});
          } finally {
            setBusy(false);
          }
        }}
      >
        <RefreshCw />
        {busy ? "Checking…" : "Sync Twilio"}
      </button>
    </div>
  );
}
function Inbox({ d, leads, choose, open, run, remove }) {
  const [q, Q] = useState(""),
    [filter, F] = useState("All"),
    [search, find] = useState("");
  const l = d?.lead,
    ref = useRef(),
    picker = useRef();
  const candidates = leads.filter(
    (x) =>
      x.control === "active" &&
      !x.opted_out &&
      !x.request_id.startsWith("sample-") &&
      [x.name, x.phone]
        .join(" ")
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  const msgs = d
    ? [
        ...(d.wa?.history || d.saved_wa || []),
        ...d.events
          .filter((e) => e.kind === "whatsapp_reply")
          .map((e) => ({
            created: e.received,
            body: JSON.parse(e.payload).text,
            incoming: true,
          })),
        ...d.interactions.filter((i) => i.kind !== "call"),
        ...d.actions
          .filter((a) => a.kind === "operator_reply" && a.state !== "done")
          .map((a) => ({
            created: a.created || a.due,
            body: JSON.parse(a.payload).body,
            state:
              a.state === "pending"
                ? "Queued"
                : a.state === "uncertain"
                  ? "Confirming with Twilio · check logs before retry"
                  : a.state + " " + (a.error || ""),
          })),
      ].sort((a, b) => a.created - b.created)
    : [];
  useEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [msgs.at(-1)?.created, l?.id]);
  return (
    <div className={"inbox " + (l ? "chosen" : "")}>
      <section className="chats">
        <div className="row waHead">
          <h2 className="grow">Inbox</h2>
          <button
            className="primary"
            onClick={() => {
              find("");
              picker.current.showModal();
            }}
          >
            <Plus />
            New message
          </button>
        </div>
        <dialog className="waPicker" ref={picker}>
          <div className="row waHead">
            <h2 className="grow">New message</h2>
            <button aria-label="Close" onClick={() => picker.current.close()}>
              <X />
            </button>
          </div>
          <input
            autoFocus
            value={search}
            placeholder="Search by name or phone"
            onChange={(e) => find(e.target.value)}
          />
          <p>Choose a customer to message on WhatsApp.</p>
          {!candidates.length && (
            <p>
              No matching active contacts. Ask a new customer to send Hi to your
              WhatsApp sender to appear here.
            </p>
          )}
          {candidates.map((x) => (
            <button
              key={x.id}
              className="chat"
              onClick={() => {
                choose(x.id);
                picker.current.close();
              }}
            >
              <Avatar name={x.name} />
              <span>
                <b>{x.name}</b>
                <small>{x.phone}</small>
              </span>
              <ChevronRight />
            </button>
          ))}
        </dialog>
        <SearchBox v={q} set={Q} />
        <div className="row pad">
          {["All", "Open", "Closed"].map((x) => (
            <button
              key={x}
              className={x === filter ? "dark" : "quiet"}
              onClick={() => F(x)}
            >
              {x}
            </button>
          ))}
        </div>
        {leads
          .filter(
            (x) =>
              [x.name, x.phone, x.body, x.email]
                .join(" ")
                .toLowerCase()
                .includes(q.toLowerCase()) &&
              (filter === "All" ||
                (filter === "Closed") === (x.phase === "Closed")),
          )
          .sort((a, b) => b.ts - a.ts)
          .map((x) => (
            <button
              key={x.id}
              className={"chat " + (l?.id === x.id ? "on" : "")}
              onClick={() => choose(x.id)}
            >
              <Avatar name={x.name} />
              <span>
                <b>{x.name}</b>
                <small>{x.body || x.phone}</small>
              </span>
              <small>{date(x.ts).split(",")[0]}</small>
            </button>
          ))}
      </section>
      {l ? (
        <section className="thread">
          <div className="bar">
            <button className="mobile" onClick={() => choose("")}>
              <X />
            </button>
            <Avatar name={l.name} />
            <div className="grow">
              <b>{l.name}</b>
              <small>{l.phone}</small>
            </div>
            <Badge v={l.phase} />
            <button onClick={open}>
              <UserRound />
              Journey
            </button>
            <DeleteFromInbox key={l.id} lead={l} remove={remove} />
          </div>
          <SyncTwilio key={"sync-" + l.id} d={d} run={run} />
          <div
            className="messages"
            ref={ref}
            role="log"
            aria-label="WhatsApp conversation"
          >
            {msgs.length === 0 && (
              <p>
                {d.wa && !l.request_id.startsWith("sample-")
                  ? "Use Sync Twilio to load this conversation."
                  : "No messages yet"}
              </p>
            )}
            {msgs.map((m, i) => (
              <div
                key={i}
                className={m.incoming ? "bubble incoming" : "bubble"}
              >
                {m.body?.replace(/^\[Twilio\] /, "")}
                <small>
                  {m.state ? m.state + " · " : ""}
                  {date(m.created)}{" "}
                  {d.receipts.find((r) => r.action === m.action)?.status}
                </small>
              </div>
            ))}
          </div>
          <WhatsAppComposer key={l.id} d={d} run={run} />
        </section>
      ) : (
        <p className="empty">Select a conversation</p>
      )}
    </div>
  );
}
export default function Home() {
  const [publishResult, reportPublish] = useState(""),
    [publishing, setPublishing] = useState(false);
  const readGeneration = useRef(0);
  const [page, P] = useState("Journeys"),
    [data, D] = useState(),
    [auth, A] = useState("loading"),
    [q, Q] = useState(""),
    [stage, F] = useState("All stages"),
    [tab, T] = useState("All"),
    [key, K] = useState(""),
    [detail, H] = useState(),
    [modal, O] = useState(""),
    [menu, U] = useState(false),
    [toast, N] = useState(""),
    [count, B] = useState(50);
  const timer = useRef();
  const selected = useRef(key);
  selected.current = key;
  const d = detail?.lead.id === key ? detail : null;
  function notice(t) {
    N(t);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => N(""), 4000);
  }
  async function refresh() {
    try {
      const stamp = readGeneration.current;
      const latest = await api("admin/workspace");
      if (stamp !== readGeneration.current) return;
      D(latest);
      A("ok");
    } catch (e) {
      if (e.message.includes("sign-in")) A("login");
      else {
        notice(e.message);
        A((a) => (a === "loading" ? "login" : a));
      }
    }
  }
  async function load(k) {
    try {
      const item = await api("admin/leads/" + k);
      if (selected.current === k) H(item);
    } catch (e) {
      if (selected.current !== k) return;
      if (e.status === 404) {
        selected.current = "";
        K("");
        H(undefined);
        O((m) => (m === "detail" ? "" : m));
        refresh();
        return;
      }
      notice(e.message);
    }
  }
  useEffect(() => {
    if (location.pathname === "/enquiry" || location.search === "?enquiry") {
      A("form");
      return;
    }
    refresh();
  }, []);
  useEffect(() => {
    if (auth !== "ok") return;
    let stopped = false,
      timer;
    async function poll() {
      if (!document.hidden)
        await Promise.all([refresh(), key ? load(key) : null]);
      if (!stopped) timer = setTimeout(poll, 6500);
    }
    timer = setTimeout(poll, 6500);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [key, auth]);
  useEffect(() => {
    if (key) load(key);
  }, [key]);
  useEffect(() => {
    const esc = (e) => {
      if (e.key === "Escape" && !document.querySelector("dialog[open]")) {
        O("");
        U(false);
      }
    };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, []);
  async function run(path, body) {
    try {
      const result = await api("admin/leads/" + key + "/" + path, body);
      await load(key);
      refresh();
      notice(
        path === "sync-twilio"
          ? result.summary
          : path === "reply"
            ? "WhatsApp message queued"
            : "Journey updated",
      );
      return true;
    } catch (e) {
      notice(e.message);
    }
  }
  async function removeEnquiry(target, report = notice) {
    try {
      await api("admin/leads/" + target + "/delete", { confirm_id: target });
      O("");
      K("");
      H(undefined);
      await refresh();
      notice("Enquiry deleted");
      return true;
    } catch (err) {
      report(err.message);
      return false;
    }
  }
  function open(k) {
    K(k);
    O("detail");
  }
  function go(p, k = "") {
    P(p);
    O("");
    U(false);
    Q("");
    T("All");
    F("All stages");
    B(50);
    K(
      k ||
        (p === "WhatsApp" && innerWidth > 760
          ? [...data.leads].sort(
              (a, b) =>
                Number(a.request_id.startsWith("sample-")) -
                  Number(b.request_id.startsWith("sample-")) || b.ts - a.ts,
            )[0]?.id
          : "") ||
        "",
    );
  }
  const note = toast && (
    <div className="toast" role="status">
      {toast}
    </div>
  );
  if (auth !== "ok")
    return (
      <main className="center">
        <div className="card">
          <Logo />
          {auth === "loading" ? (
            <p>Opening workspace…</p>
          ) : auth === "form" ? (
            <>
              <h2>Talk to our team</h2>
              <Enquiry done={() => A("thanks")} />
            </>
          ) : auth === "thanks" ? (
            <h2>Thanks! We received your enquiry.</h2>
          ) : (
            <form
              className="stack"
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await api(
                    "login",
                    Object.fromEntries(new FormData(e.target)),
                  );
                  await refresh();
                } catch (e) {
                  notice(e.message);
                }
              }}
            >
              <h2>Sign in to your workspace</h2>
              <label>
                Username
                <input name="username" defaultValue="admin" required />
              </label>
              <label>
                Password
                <input type="password" name="password" required />
              </label>
              <button className="primary">
                Sign in <ArrowRight />
              </button>
              <a href="/enquiry">Open website enquiry form ↗</a>
            </form>
          )}
        </div>
        {note}
      </main>
    );
  const { leads, logs, calls, failures } = data;
  const active = (x) => x.control === "active" && x.phase !== "Closed";
  const tabs = {
    All: () => true,
    Active: active,
    Paused: (x) => x.control === "paused",
    Scheduled: (x) => !!x.due,
    "Needs review": (x) => x.phase === "Review",
    Closed: (x) => x.phase === "Closed" || x.control === "cancelled",
  };
  const filtered = leads.filter(
    (l) =>
      (page !== "Sales tasks" || l.task === "Open") &&
      tabs[tab](l) &&
      (stage === "All stages" || l.phase === stage) &&
      [l.name, l.email, l.phone, l.team, l.owner, l.product]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  function csv() {
    const fields = [
      "name",
      "phone",
      "email",
      "product",
      "team",
      "phase",
      "owner",
      "control",
    ];
    const rows = [fields, ...filtered.map((l) => fields.map((f) => l[f]))]
      .map((r) =>
        r
          .map(
            (x) =>
              '"' +
              String(x)
                .replace(/^[=+@-]/, "'$&")
                .replaceAll('"', '""') +
              '"',
          )
          .join(","),
      )
      .join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([rows], { type: "text/csv" }));
    a.download = "GrowNest.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  }
  const stats = [
    ["Active journeys", leads.filter(active).length, Activity, "Active"],
    ["Scheduled", leads.filter(tabs.Scheduled).length, Clock, "Scheduled"],
    [
      "Sales handoffs",
      leads.filter((l) => l.task === "Open").length,
      Users,
      "sales",
    ],
    [
      "Needs review",
      leads.filter(tabs["Needs review"]).length,
      ListFilter,
      "Needs review",
    ],
  ];
  const layout = page === "Journeys" || page === "Dashboard";
  const table = ["Leads", "Sales tasks", "Journeys", "Dashboard"].includes(
    page,
  );
  return (
    <div className="shell">
      {menu && <div className="shade" onClick={() => U(false)} />}
      <aside className={menu ? "show" : ""}>
        <Logo />
        {Object.entries(nav).map(([group, links]) => (
          <div key={group}>
            <div className="group">{group}</div>
            {Object.entries(links).map(([name, Icon]) => (
              <button
                key={name}
                className={name === page ? "selected" : ""}
                onClick={() => go(name)}
              >
                <Icon />
                {name}
                {name === "Sales tasks" && <small>{stats[2][1]}</small>}
              </button>
            ))}
          </div>
        ))}
        <div className="bottom">
          <button onClick={() => go("Integrations")} className="status">
            <i />
            {data.live ? "Twilio enabled" : "Local workspace"}
          </button>
          <button
            onClick={async () => {
              await api("admin/logout", {});
              location.reload();
            }}
          >
            <LogOut />
            Sign out
          </button>
        </div>
      </aside>
      <main>
        <header>
          <button className="mobile" onClick={() => U(true)}>
            <Menu />
          </button>
          <span>GrowNest HQ</span>
          <ChevronRight />
          {page}
          <div className="grow" />
          <button
            title="Refresh"
            onClick={() => {
              refresh();
              if (key) load(key);
            }}
          >
            <RefreshCw />
          </button>
          <a href="/enquiry" target="_blank">
            Enquiry form <ExternalLink />
          </a>
          <span className="avatar">A</span>
        </header>
        <article className={page === "WhatsApp" ? "wa" : ""}>
          {page !== "Workflows" && (
            <div className="bar heading">
              <div>
                <h1>{page}</h1>
                <small>
                  {table
                    ? filtered.length + " records · All times in IST"
                    : page === "WhatsApp"
                      ? "Shared inbox · Twilio"
                      : page === "Integrations"
                        ? "CRM connections and messaging channels"
                        : "Latest activity · IST"}
                </small>
              </div>
              <div className="grow" />
              {layout && (
                <button onClick={() => go("Workflows")}>
                  <Workflow />
                  Edit workflow
                </button>
              )}
              {page === "Leads" && (
                <button onClick={csv}>
                  <Download />
                  Export CSV
                </button>
              )}
              {table && (
                <button className="primary" onClick={() => O("add")}>
                  <Plus />
                  Add lead
                </button>
              )}
            </div>
          )}
          {layout && (
            <section className="stats">
              {stats.map(([label, n, Icon, t], i) => (
                <button
                  key={label}
                  onClick={() => {
                    if (t === "sales") go("Sales tasks");
                    else {
                      go("Journeys");
                      T(t);
                    }
                  }}
                >
                  <span className={"box b" + i}>
                    <Icon />
                  </span>
                  <div>
                    <small>{label}</small>
                    <strong>{n}</strong>
                  </div>
                </button>
              ))}
            </section>
          )}
          {page === "Dashboard" && (
            <div className="panel">
              <h3>Leads by stage</h3>
              {phases.map((x) => {
                const n = leads.filter((l) => l.phase === x).length;
                return (
                  <button
                    className="meter"
                    key={x}
                    onClick={() => {
                      go("Journeys");
                      F(x);
                    }}
                  >
                    {x}
                    <span>
                      <i
                        style={{ width: (100 * n) / (leads.length || 1) + "%" }}
                      />
                    </span>
                    {n}
                  </button>
                );
              })}
            </div>
          )}
          {table && (
            <>
              <div className="tools">
                {Object.keys(tabs).map((t) => (
                  <button
                    key={t}
                    className={tab === t ? "primary" : "quiet"}
                    onClick={() => T(t)}
                  >
                    {t}
                  </button>
                ))}
                <div className="grow" />
                <SearchBox v={q} set={Q} />
                <Select v={stage} items={["All stages", ...phases]} set={F} />
              </div>
              <div className="scroll">
                <table className={layout ? "journeyTable" : "leadTable"}>
                  <thead>
                    <tr>
                      {(layout
                        ? [
                            "Customer",
                            "Lifecycle stage",
                            "Status",
                            "Next action",
                            "Due (IST)",
                            "Owner / team",
                            "",
                          ]
                        : [
                            "Name",
                            "Product",
                            "Phone",
                            "Email",
                            "Lifecycle stage",
                            "Owner / team",
                            "",
                          ]
                      ).map((x) => (
                        <th key={x}>{x}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.slice(0, count).map((l) => (
                      <tr key={l.id} onClick={() => open(l.id)}>
                        <td>
                          <div className="row">
                            <Avatar name={l.name} />
                            <div>
                              <b>{l.name}</b>
                              {layout && <small>{l.product}</small>}
                              {page === "Journeys" && (
                                <DeleteFromInbox
                                  lead={l}
                                  remove={removeEnquiry}
                                  compact
                                />
                              )}
                            </div>
                          </div>
                        </td>
                        {layout ? (
                          <>
                            <td>
                              <Badge v={l.phase} />
                            </td>
                            <td>
                              <span className={"dot " + l.control} />
                              {l.phase === "Closed" ? "closed" : l.control}
                            </td>
                            <td>
                              {l.task === "Open"
                                ? l.task_note || "Sales follow-up"
                                : title(l.next_action)}
                            </td>
                            <td>{date(l.due)}</td>
                          </>
                        ) : (
                          <>
                            <td>{l.product}</td>
                            <td>{l.phone}</td>
                            <td>{l.email || "—"}</td>
                            <td>
                              <Badge v={l.phase} />
                            </td>
                          </>
                        )}
                        <td>{l.owner || l.team}</td>
                        <td>
                          <button
                            className="quiet"
                            aria-label={"Open " + l.name}
                          >
                            <ChevronRight />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!filtered.length && (
                  <p className="empty">No matching records</p>
                )}
              </div>
              {filtered.length > count && (
                <button onClick={() => B(count + 50)}>Show more</button>
              )}
            </>
          )}
          {page === "Workflows" && (
            <Editor
              key={data.version}
              data={data}
              publishing={publishing}
              result={publishResult}
              save={async (cfg) => {
                if (publishing) return;
                setPublishing(true);
                reportPublish("");
                try {
                  const out = await api("admin/workflows/publish", cfg);
                  const active = await api("admin/workspace");
                  readGeneration.current++;
                  D(active);
                  reportPublish(
                    active.version === out.version && out.published
                      ? "Published version " +
                          out.version +
                          " · Active for new enquiries. Existing journeys keep their original rules."
                      : "The active workflow is " +
                          active.version +
                          ". Refresh before making more changes.",
                  );
                } catch (e) {
                  reportPublish("Publish could not be confirmed. " + e.message);
                } finally {
                  setPublishing(false);
                }
              }}
            />
          )}
          {page === "WhatsApp" && (
            <Inbox
              remove={removeEnquiry}
              leads={leads}
              d={d}
              choose={K}
              open={() => open(key)}
              run={run}
            />
          )}
          {page === "Call logs" && (
            <div className="panel">
              {calls.map((c, i) => (
                <button className="line" key={i} onClick={() => open(c.lead)}>
                  <PhoneCall />
                  <div className="grow">
                    <b>{c.name}</b>
                    <small>{c.body}</small>
                  </div>
                  <Badge v={c.outcome || c.status || "requested"} />
                  <small>{date(c.created)}</small>
                </button>
              ))}
              {!calls.length && "No calls yet"}
            </div>
          )}
          {page === "Audit log" && (
            <div className="panel">
              <h3>Delivery exceptions ({failures.length})</h3>
              {failures.map((a) => (
                <button
                  className="line"
                  key={a.id}
                  onClick={() => open(a.lead)}
                >
                  {a.kind} · {a.error}
                  <Badge v={a.state} />
                </button>
              ))}
              <h3 className="pad">Recent events</h3>
              {logs.map((x) => (
                <button
                  key={x.id}
                  className="line"
                  onClick={() => open(x.lead)}
                >
                  <b>{x.name}</b>
                  <div className="grow">{x.message}</div>
                  <small>{date(x.created)}</small>
                </button>
              ))}
            </div>
          )}
          {page === "Integrations" && <Connections data={data} />}
        </article>
      </main>
      {modal && (
        <div className="shade front" onClick={() => O("")}>
          <div className="drawer" onClick={(e) => e.stopPropagation()}>
            {modal === "add" ? (
              <>
                <div className="bar">
                  <h2>Add lead</h2>
                  <button onClick={() => O("")}>
                    <X />
                  </button>
                </div>
                <Enquiry
                  done={(k) => {
                    refresh();
                    open(k);
                  }}
                />
              </>
            ) : d ? (
              <Details
                remove={removeEnquiry}
                key={key}
                d={d}
                run={run}
                close={() => O("")}
                chat={() => go("WhatsApp", key)}
              />
            ) : (
              <p>Loading…</p>
            )}
          </div>
        </div>
      )}
      {note}
    </div>
  );
}
