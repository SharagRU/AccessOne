"use client";

import React, { useEffect, useRef, useState } from "react";

type VoiceState = "idle" | "listening" | "processing" | "demo_checkout" | "demo_scanned" | "demo_approved";
type Vendor = {
  name: string;
  description?: string;
  product_or_service?: string;
  price?: string;
  moq?: string;
  availability?: string;
  location?: string;
  url?: string;
};
type Citation = { title: string; url: string };
type DemoVendor = { id: string; name: string; unit_price_inr: number; moq: number; delivery_days: number };
type DemoCheckout = {
  vendor: { name: string; unit_price_inr: number; moq: number; delivery_days: number };
  quantity: number;
  unit_price_inr: number;
  subtotal_inr: number;
  tax_inr: number;
  reference: string;
  amount_inr: number;
  currency: string;
  qr_data_uri: string;
  scan_text: string;
  notice: string;
};
type DemoReceipt = {
  reference: string;
  transaction_id: string;
  payer_vpa: string;
  payee_vpa: string;
  timestamp: string;
  note: string;
  status: string;
  amount_inr: number;
};

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  [index: number]: { transcript: string };
}
interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<SpeechRecognitionResultLike>;
}
interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

type SpeechWindow = Window & {
  SpeechRecognition?: new () => SpeechRecognitionLike;
  webkitSpeechRecognition?: new () => SpeechRecognitionLike;
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";
const DEV_TOKEN = process.env.NEXT_PUBLIC_DEV_TOKEN || "dev-token-shopkeeper";
const SPECIAL_DEMO_PROMPT = "Choose top 2 vendors available for buying 100 notebook";
const DEMO_VENDORS: DemoVendor[] = [
  { id: "metro", name: "Metro Stationery Mart", unit_price_inr: 38, moq: 50, delivery_days: 2 },
  { id: "deccan", name: "Deccan Paper Wholesale", unit_price_inr: 34.5, moq: 100, delivery_days: 3 },
];
const LANGUAGES = [
  { id: "en", label: "English", speech: "en-IN" },
  { id: "hinglish", label: "Hinglish", speech: "hi-IN" },
  { id: "hi", label: "Hindi", speech: "hi-IN" },
  { id: "kn", label: "Kannada", speech: "kn-IN" },
  { id: "ta", label: "Tamil", speech: "ta-IN" },
  { id: "te", label: "Telugu", speech: "te-IN" },
  { id: "mr", label: "Marathi", speech: "mr-IN" },
  { id: "bn", label: "Bengali", speech: "bn-IN" },
];

function isSpecialDemoPrompt(value: string) {
  const normalized = value.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  return /choose top 2 vendors available for buying 100 notebooks?/.test(normalized)
    || /choose the top 2 vendors available for buying 100 notebooks?/.test(normalized);
}

async function readError(response: Response) {
  try {
    const data = await response.json();
    return data.detail || data.message || `Request failed (${response.status})`;
  } catch {
    return `Request failed (${response.status})`;
  }
}

export default function VoiceOperator() {
  const [voiceState, setVoiceState] = useState<VoiceState>("idle");
  const [language, setLanguage] = useState("en");
  const [query, setQuery] = useState(SPECIAL_DEMO_PROMPT);
  const [interim, setInterim] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [speechSupported, setSpeechSupported] = useState(true);
  const [steps, setSteps] = useState<string[]>([]);
  const [answer, setAnswer] = useState("");
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [caveats, setCaveats] = useState<string[]>([]);
  const [grounded, setGrounded] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [demo, setDemo] = useState<DemoCheckout | null>(null);
  const [selectedDemoVendor, setSelectedDemoVendor] = useState<DemoVendor | null>(null);
  const [selectedVendor, setSelectedVendor] = useState<Vendor | null>(null);
  const [normalActionApproved, setNormalActionApproved] = useState(false);
  const [normalActionStatus, setNormalActionStatus] = useState("");
  const [demoMode, setDemoMode] = useState(false);
  const [receipt, setReceipt] = useState<DemoReceipt | null>(null);
  const [demoBusy, setDemoBusy] = useState(false);
  const [mobileScanSimulated, setMobileScanSimulated] = useState(false);
  const [wisprFocus, setWisprFocus] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const queryRef = useRef<HTMLTextAreaElement | null>(null);
  const finalTranscriptRef = useRef("");
  const baseQueryRef = useRef("");

  useEffect(() => {
    const speechWindow = window as SpeechWindow;
    setSpeechSupported(Boolean(speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition));
    return () => recognitionRef.current?.abort();
  }, []);

  const selectedLanguage = LANGUAGES.find((item) => item.id === language) || LANGUAGES[0];

  function startMic() {
    setErrorMsg("");
    const speechWindow = window as SpeechWindow;
    const Recognition = speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition;
    if (!Recognition) {
      setSpeechSupported(false);
      setErrorMsg("This browser does not support built-in speech recognition. Try the latest Chrome or Edge, or type your request.");
      return;
    }
    try {
      const recognition = new Recognition();
      recognition.lang = selectedLanguage.speech;
      recognition.continuous = true;
      recognition.interimResults = true;
      finalTranscriptRef.current = "";
      baseQueryRef.current = query.trim() === SPECIAL_DEMO_PROMPT ? "" : query.trim();
      recognition.onresult = (event) => {
        let live = "";
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          const result = event.results[index];
          const transcript = result[0]?.transcript || "";
          if (result.isFinal) finalTranscriptRef.current += `${transcript} `;
          else live += transcript;
        }
        setInterim(live);
        const combined = `${finalTranscriptRef.current}${live}`.trim();
        if (combined) setQuery(`${baseQueryRef.current}${baseQueryRef.current ? " " : ""}${combined}`.trim());
      };
      recognition.onerror = (event) => {
        setErrorMsg(event.error === "not-allowed" ? "Microphone permission was denied. Allow microphone access in your browser and try again." : `Microphone error: ${event.error}`);
        setIsRecording(false);
        setVoiceState("idle");
      };
      recognition.onend = () => {
        setIsRecording(false);
        setInterim("");
        setVoiceState((current) => current === "listening" ? "idle" : current);
      };
      recognitionRef.current = recognition;
      setQuery(baseQueryRef.current);
      setIsRecording(true);
      setVoiceState("listening");
      recognition.start();
    } catch (error) {
      setIsRecording(false);
      setVoiceState("idle");
      setErrorMsg(error instanceof Error ? error.message : "Could not start the microphone.");
    }
  }

  function stopMic() {
    recognitionRef.current?.stop();
    setIsRecording(false);
    setInterim("");
    setVoiceState("idle");
  }

  function focusWisprInput() {
    setWisprFocus(true);
    queryRef.current?.focus();
  }

  async function submitQuery(event?: React.FormEvent) {
    event?.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) {
      setErrorMsg("Say something with the microphone or type a request first.");
      return;
    }
    if (isRecording) stopMic();
    setErrorMsg("");
    setAnswer("");
    setVendors([]);
    setCitations([]);
    setCaveats([]);
    setDemo(null);
    setSelectedDemoVendor(null);
    setSelectedVendor(null);
    setNormalActionApproved(false);
    setNormalActionStatus("");
    setDemoMode(false);
    setReceipt(null);
    setMobileScanSimulated(false);
    setSteps(["Understanding request", "Selecting research path"]);
    setVoiceState("processing");

    try {
      if (isSpecialDemoPrompt(trimmed)) {
        setDemoMode(true);
        setSteps(["Special demo prompt detected", "Loading two hardcoded sample vendors", "Waiting for vendor selection"]);
        setAnswer("Choose a sample vendor, review the proposed action, and explicitly approve it. Only then will AccessOne generate the demo-only QR simulation.");
        setVoiceState("demo_checkout");
        return;
      }
      setDemoMode(false);

      setSteps(["Understanding request", "Searching the live web with Groq", "Comparing source-backed information", "Preparing answer and citations"]);
      const response = await fetch(`${API_BASE}/api/v1/research`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${DEV_TOKEN}` },
        body: JSON.stringify({ query: trimmed, language }),
      });
      if (!response.ok) throw new Error(await readError(response));
      const data = await response.json();
      setAnswer(data.answer || "Groq returned no answer.");
      setVendors(Array.isArray(data.vendors) ? data.vendors : []);
      setSelectedVendor(null);
      setNormalActionApproved(false);
      setNormalActionStatus("");
      setCitations(Array.isArray(data.citations) ? data.citations : []);
      setCaveats(Array.isArray(data.caveats) ? data.caveats : []);
      setGrounded(Boolean(data.grounded));
      setSteps((previous) => [...previous, "Research complete"]);
      setVoiceState("idle");
    } catch (error) {
      setErrorMsg(error instanceof Error ? error.message : "AccessOne could not complete the request.");
      setVoiceState("idle");
    }
  }

  function chooseDemoVendor(vendor: DemoVendor) {
    setSelectedDemoVendor(vendor);
    setDemo(null);
    setReceipt(null);
    setMobileScanSimulated(false);
    setSteps(["Special demo prompt detected", `Selected ${vendor.name}`, "Awaiting explicit action approval"]);
  }

  async function approveDemoAction() {
    if (!selectedDemoVendor) return;
    setDemoBusy(true);
    setErrorMsg("");
    try {
      const headers = { "Content-Type": "application/json", Authorization: `Bearer ${DEV_TOKEN}` };
      const prepareResponse = await fetch(`${API_BASE}/api/v1/actions/prepare`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          action_type: "demo_checkout",
          payload: {
            vendor_id: selectedDemoVendor.id,
            vendor_name: selectedDemoVendor.name,
            quantity: 100,
            demo_only: true,
          },
        }),
      });
      if (!prepareResponse.ok) throw new Error(await readError(prepareResponse));
      const prepared = await prepareResponse.json();

      const approvalResponse = await fetch(`${API_BASE}/api/v1/actions/${encodeURIComponent(prepared.action_id)}/approve`, {
        method: "POST",
        headers,
        body: JSON.stringify({ approved: true }),
      });
      if (!approvalResponse.ok) throw new Error(await readError(approvalResponse));

      const checkoutResponse = await fetch(`${API_BASE}/api/v1/demo/checkout`, {
        method: "POST",
        headers,
        body: JSON.stringify({ vendor_id: selectedDemoVendor.id, action_id: prepared.action_id }),
      });
      if (!checkoutResponse.ok) throw new Error(await readError(checkoutResponse));
      const data = await checkoutResponse.json() as DemoCheckout;
      setDemo(data);
      setSteps(["Special demo prompt detected", `Selected ${selectedDemoVendor.name}`, "Prepared demo approval record", "Action explicitly approved", "Generated demo-only bill and non-payment QR"]);
    } catch (error) {
      setErrorMsg(error instanceof Error ? error.message : "Could not prepare the approved demo simulation.");
    } finally {
      setDemoBusy(false);
    }
  }

  function chooseResearchVendor(vendor: Vendor) {
    setSelectedVendor(vendor);
    setNormalActionApproved(false);
    setNormalActionStatus("");
    setSteps((previous) => [...previous, `Selected vendor: ${vendor.name}`, "Awaiting explicit action approval"]);
  }

  async function approveResearchAction() {
    if (!selectedVendor) return;
    setDemoBusy(true);
    setErrorMsg("");
    try {
      const headers = { "Content-Type": "application/json", Authorization: `Bearer ${DEV_TOKEN}` };
      const prepareResponse = await fetch(`${API_BASE}/api/v1/actions/prepare`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          action_type: "vendor_selection",
          payload: {
            vendor_id: selectedVendor.name,
            vendor_name: selectedVendor.name,
            source_url: selectedVendor.url || "",
            description: selectedVendor.description || selectedVendor.product_or_service || "Not provided",
            price: selectedVendor.price || "Not confirmed",
            moq: selectedVendor.moq || "Not confirmed",
            availability: selectedVendor.availability || "Not confirmed",
            location: selectedVendor.location || "Not confirmed",
          },
        }),
      });
      if (!prepareResponse.ok) throw new Error(await readError(prepareResponse));
      const prepared = await prepareResponse.json();

      const approvalResponse = await fetch(`${API_BASE}/api/v1/actions/${encodeURIComponent(prepared.action_id)}/approve`, {
        method: "POST",
        headers,
        body: JSON.stringify({ approved: true }),
      });
      if (!approvalResponse.ok) throw new Error(await readError(approvalResponse));

      const selectionResponse = await fetch(`${API_BASE}/api/v1/actions/${encodeURIComponent(prepared.action_id)}/select-vendor`, {
        method: "POST",
        headers,
        body: JSON.stringify({ vendor_id: selectedVendor.name, vendor_name: selectedVendor.name }),
      });
      if (!selectionResponse.ok) throw new Error(await readError(selectionResponse));
      const result = await selectionResponse.json();
      setNormalActionApproved(true);
      setNormalActionStatus(result.message || "Vendor selected. No order has been placed.");
      setSteps((previous) => [...previous, "Prepared approval record", "Action explicitly approved", "Vendor selection recorded · no order placed"]);
    } catch (error) {
      setErrorMsg(error instanceof Error ? error.message : "Could not complete the approval flow.");
    } finally {
      setDemoBusy(false);
    }
  }

  function simulatePhoneScan() {
    setMobileScanSimulated(true);
    setVoiceState("demo_scanned");
  }

  async function approveDemo() {
    if (!demo) return;
    setDemoBusy(true);
    setErrorMsg("");
    try {
      const response = await fetch(`${API_BASE}/api/v1/demo/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${DEV_TOKEN}` },
        body: JSON.stringify({ reference: demo.reference, amount_inr: demo.amount_inr }),
      });
      if (!response.ok) throw new Error(await readError(response));
      setReceipt(await response.json() as DemoReceipt);
      setVoiceState("demo_approved");
    } catch (error) {
      setErrorMsg(error instanceof Error ? error.message : "Could not simulate approval.");
    } finally {
      setDemoBusy(false);
    }
  }

  function reset() {
    recognitionRef.current?.abort();
    setIsRecording(false);
    setVoiceState("idle");
    setQuery("");
    setInterim("");
    setSteps([]);
    setAnswer("");
    setVendors([]);
    setCitations([]);
    setCaveats([]);
    setErrorMsg("");
    setDemo(null);
    setSelectedDemoVendor(null);
    setSelectedVendor(null);
    setNormalActionApproved(false);
    setNormalActionStatus("");
    setDemoMode(false);
    setReceipt(null);
    setMobileScanSimulated(false);
    setGrounded(false);
    setDemoBusy(false);
    setWisprFocus(false);
  }

  return (
    <main className="neo-app min-h-screen overflow-hidden bg-[#080B12] text-slate-100">
      <div className="pointer-events-none fixed inset-0 opacity-30" style={{ backgroundImage: "linear-gradient(rgba(73,104,143,.12) 1px, transparent 1px), linear-gradient(90deg, rgba(73,104,143,.12) 1px, transparent 1px)", backgroundSize: "42px 42px" }} />
      <div className="pointer-events-none fixed -left-32 top-24 h-80 w-80 rounded-full bg-cyan-500/10 blur-[100px]" />
      <div className="pointer-events-none fixed -right-24 bottom-0 h-96 w-96 rounded-full bg-violet-500/10 blur-[110px]" />

      <header className="relative z-10 border-b border-white/10 bg-[#090D16]/90 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1500px] items-center justify-between px-5 py-4 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-cyan-300/40 bg-cyan-300/10 text-xl font-black text-cyan-200 shadow-[0_0_28px_rgba(34,211,238,.14)]">A</div>
            <div>
              <div className="text-lg font-black tracking-[.16em]">ACCESSONE<span className="text-cyan-300">/</span></div>
              <div className="text-[10px] font-semibold uppercase tracking-[.24em] text-slate-500">Voice-first procurement intelligence</div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1.5 text-[10px] font-bold uppercase tracking-widest text-emerald-300 sm:inline-flex">Local operator</span>
            <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1.5 font-mono text-[10px] uppercase tracking-widest text-slate-300">{voiceState.replaceAll("_", " ")}</span>
          </div>
        </div>
      </header>

      <div className="relative z-10 mx-auto grid max-w-[1500px] grid-cols-1 gap-5 px-4 py-6 lg:grid-cols-[230px_minmax(0,1fr)_250px] lg:px-8 lg:py-8">
        <aside className="hidden space-y-4 lg:block">
          <div className="rounded-2xl border border-white/10 bg-white/[.035] p-4 backdrop-blur">
            <div className="mb-4 text-[10px] font-black uppercase tracking-[.22em] text-slate-500">Workspace</div>
            <div className="space-y-2 text-sm">
              <div className="flex items-center gap-3 rounded-xl border border-cyan-300/20 bg-cyan-300/10 px-3 py-3 text-cyan-100"><span>◈</span><span className="font-semibold">Research console</span></div>
              <div className="flex items-center gap-3 rounded-xl px-3 py-3 text-slate-500"><span>⌘</span><span>Vendor intelligence</span></div>
              <div className="flex items-center gap-3 rounded-xl px-3 py-3 text-slate-500"><span>▦</span><span>Demo checkout</span></div>
            </div>
          </div>
          <div className="rounded-2xl border border-white/10 bg-white/[.035] p-4">
            <div className="mb-3 text-[10px] font-black uppercase tracking-[.22em] text-slate-500">System modules</div>
            {[["01", "Native speech input", "cyan"], ["02", "Groq + live web research", "violet"], ["03", "Source verification", "emerald"], ["04", "Explicit action approval", "amber"]].map(([num, label]) => <div key={num} className="mb-3 flex gap-3"><span className="font-mono text-[10px] text-slate-600">{num}</span><span className="text-xs text-slate-400">{label}</span></div>)}
          </div>
          <div className="rounded-2xl border border-cyan-300/15 bg-cyan-300/[.04] p-4"><div className="mb-2 text-[10px] font-black uppercase tracking-[.2em] text-cyan-200">Privacy note</div><p className="text-xs leading-5 text-slate-500">Speech is transcribed through your browser's speech service. AccessOne does not save audio recordings.</p></div>
        </aside>

        <section className="min-w-0 space-y-5">
          <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-br from-[#141D2B] via-[#111827] to-[#10101C] p-6 shadow-2xl sm:p-8">
            <div className="absolute -right-10 -top-16 h-64 w-64 rounded-full border border-cyan-300/10" />
            <div className="absolute -right-2 -top-8 h-48 w-48 rounded-full border border-cyan-300/10" />
            <div className="relative max-w-2xl">
              <div className="neo-stamp mb-4 inline-flex items-center gap-2"><span className="h-1.5 w-1.5 rounded-full bg-cyan-300 shadow-[0_0_10px_#67e8f9]" /> Autonomous research workspace</div>
              <h1 className="text-3xl font-black leading-tight tracking-tight sm:text-5xl">Tell AccessOne<br /><span className="bg-gradient-to-r from-cyan-200 via-blue-300 to-violet-300 bg-clip-text text-transparent">what you need.</span></h1>
              <p className="mt-4 max-w-xl text-sm leading-6 text-slate-400">Speak or type naturally. Groq researches the live web, compares supplier information and returns source-backed evidence.</p>
            </div>
          </div>

          <form onSubmit={submitQuery} className="rounded-3xl border border-white/10 bg-[#111824]/90 p-4 shadow-xl sm:p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div><div className="text-xs font-black uppercase tracking-[.2em] text-slate-200">Command interface</div><div className="mt-1 text-xs text-slate-500">Native microphone · text input · optional Wispr Flow</div></div>
              <label className="flex items-center gap-2 text-xs text-slate-400">Language<select value={language} onChange={(event) => setLanguage(event.target.value)} className="rounded-lg border border-white/10 bg-[#0B111B] px-2 py-2 text-xs text-slate-200 outline-none focus:border-cyan-300/50">{LANGUAGES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
            </div>
            <textarea ref={queryRef} value={query} onChange={(event) => setQuery(event.target.value)} rows={4} placeholder="e.g. Find wholesale notebook suppliers in Bengaluru for 500 units..." className="w-full resize-y rounded-2xl border border-white/10 bg-[#080E18] p-4 text-sm leading-6 text-slate-100 outline-none placeholder:text-slate-600 focus:border-cyan-300/40 focus:ring-2 focus:ring-cyan-300/10" />
            {isRecording && <div className="neo-wave mt-3" role="status" aria-label="Microphone is listening"><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /></div>}
            {interim && <div className="mt-2 text-xs text-cyan-200">Listening: {interim}</div>}
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <button type="button" onClick={isRecording ? stopMic : startMic} className={`neo-button inline-flex items-center gap-2 ${isRecording ? "neo-button-red" : "neo-button-blue"}`}><span className={`h-2 w-2 rounded-full ${isRecording ? "animate-pulse bg-rose-300" : "bg-cyan-300"}`} />{isRecording ? "Stop microphone" : "Use microphone"}</button>
              <button type="button" onClick={focusWisprInput} className={`rounded-xl border px-3 py-3 text-xs font-bold ${wisprFocus ? "border-violet-300/40 bg-violet-300/10 text-violet-200" : "border-white/10 bg-white/[.04] text-slate-400 hover:text-slate-200"}`}>Wispr Flow (optional)</button>
              <div className="flex-1" />
              <button type="button" onClick={reset} className="rounded-xl border border-white/10 px-4 py-3 text-xs font-bold text-slate-400 hover:bg-white/5 hover:text-white">Reset</button>
              <button type="submit" disabled={voiceState === "processing" || isRecording} className="neo-button neo-button-yellow px-6">{voiceState === "processing" ? "Researching..." : "Run AccessOne ↗"}</button>
            </div>
            {!speechSupported && <p className="mt-3 text-xs text-amber-300">Native speech recognition is unavailable in this browser. Use Chrome/Edge or type your request.</p>}
            <div className="mt-4 border-t border-white/5 pt-4"><div className="mb-2 text-[10px] font-bold uppercase tracking-[.18em] text-slate-600">Quick demo scenario</div><button type="button" onClick={() => setQuery(SPECIAL_DEMO_PROMPT)} className="rounded-lg border border-amber-300/20 bg-amber-300/[.06] px-3 py-2 text-left text-xs text-amber-100 hover:bg-amber-300/10">{SPECIAL_DEMO_PROMPT} <span className="ml-1 text-[9px] uppercase tracking-widest text-amber-300/70">demo only</span></button></div>
          </form>

          {errorMsg && <div className="rounded-2xl border border-rose-400/20 bg-rose-400/10 p-4 text-sm text-rose-200">{errorMsg}</div>}

          {steps.length > 0 && <div className="neo-terminal rounded-2xl border border-white/10 bg-[#111824]/80 p-5"><div className="mb-3 flex items-center justify-between gap-3"><div className="text-[10px] font-black uppercase tracking-[.2em] text-slate-500">Execution trace</div><span className="text-[9px] font-black uppercase tracking-widest text-lime-300">● LIVE LOG</span></div><div className="mb-3 font-mono text-[10px] text-lime-300">$ accessone --trace --approval-gated</div><div className="flex flex-wrap gap-2">{steps.map((step, index) => <span key={`${step}-${index}`} className="rounded-lg border border-white/10 bg-white/[.04] px-3 py-2 text-[11px] text-slate-300"><span className="mr-2 text-cyan-300">✓</span>{step}</span>)}</div></div>}

          {answer && !demo && !demoMode && <div className="space-y-4 rounded-3xl border border-white/10 bg-[#111824]/90 p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-2"><div className="text-xs font-black uppercase tracking-[.2em] text-slate-200">Research brief</div><span className={`rounded-full px-3 py-1 text-[10px] font-bold uppercase tracking-widest ${grounded ? "border border-emerald-300/20 bg-emerald-300/10 text-emerald-200" : "border border-amber-300/20 bg-amber-300/10 text-amber-200"}`}>{grounded ? "Live web sources attached" : "Sources not confirmed"}</span></div><p className="whitespace-pre-wrap text-sm leading-7 text-slate-300">{answer}</p>
            {vendors.length > 0 && <div className="space-y-3"><div className="text-[10px] font-black uppercase tracking-[.2em] text-slate-500">Vendor shortlist · {vendors.length}</div><div className="text-sm font-black text-white">Which vendor would you like to proceed with?</div>{vendors.map((vendor, index) => <article key={`${vendor.name}-${index}`} className={`neo-vendor-card rounded-2xl border border-white/10 bg-[#0B111B] p-4 ${selectedVendor?.name === vendor.name ? "neo-selected" : ""}`}><div className="flex flex-wrap items-start justify-between gap-3"><div><div className="text-sm font-bold text-white">{String(index + 1).padStart(2, "0")} / {vendor.name}</div><div className="mt-1 text-xs leading-5 text-slate-400">{vendor.description || vendor.product_or_service}</div></div>{vendor.url && <a href={vendor.url} target="_blank" rel="noreferrer" className="rounded-lg border border-cyan-300/20 px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-cyan-200 hover:bg-cyan-300/10">Visit source ↗</a>}</div><div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">{[["Price", vendor.price], ["MOQ", vendor.moq], ["Availability", vendor.availability], ["Location", vendor.location]].map(([label, value]) => <div key={label} className="rounded-lg bg-white/[.035] p-2"><div className="text-[9px] font-bold uppercase tracking-widest text-slate-600">{label}</div><div className="mt-1 text-xs text-slate-300">{value || "Not confirmed"}</div></div>)}</div><button type="button" onClick={() => chooseResearchVendor(vendor)} className="neo-button neo-button-blue mt-4 w-full">{selectedVendor?.name === vendor.name ? "Selected vendor ✓" : "Select this vendor"}</button></article>)}</div>}
            {selectedVendor && <div className="neo-approval-panel space-y-3 p-4"><div className="text-xs font-black uppercase tracking-[.18em]">Proposed action · review before approval</div><div className="text-lg font-black">Select {selectedVendor.name}</div><p className="text-xs leading-5">AccessOne will record your vendor selection for this research session only. No purchase order, message, payment or external account action will be created.</p><div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">{[["Price / quote", selectedVendor.price], ["MOQ", selectedVendor.moq], ["Availability", selectedVendor.availability], ["Location", selectedVendor.location], ["Product", selectedVendor.product_or_service]].map(([label, value]) => <div key={label} className="border border-black/40 bg-black/20 p-2"><div className="text-[9px] font-black uppercase tracking-widest text-slate-500">{label}</div><div className="mt-1 font-bold">{value || "Not confirmed"}</div></div>)}</div>{selectedVendor.url && <a className="inline-block text-xs font-bold text-cyan-200 underline" href={selectedVendor.url} target="_blank" rel="noreferrer">Review vendor source ↗</a>}{normalActionApproved ? <div className="neo-status-ok p-3 text-sm font-bold">{normalActionStatus}</div> : <button type="button" disabled={demoBusy} onClick={approveResearchAction} className="neo-button neo-button-yellow w-full">{demoBusy ? "Recording approval…" : "APPROVE ACTION"}</button>}</div>}
            {caveats.length > 0 && <div className="rounded-xl border border-amber-300/15 bg-amber-300/[.05] p-4"><div className="mb-2 text-[10px] font-black uppercase tracking-widest text-amber-200">Before you buy</div><ul className="list-disc space-y-1 pl-4 text-xs leading-5 text-slate-400">{caveats.map((item, index) => <li key={index}>{item}</li>)}</ul></div>}
            {citations.length > 0 && <div className="border-t border-white/5 pt-4"><div className="mb-2 text-[10px] font-black uppercase tracking-[.2em] text-slate-500">Web sources</div><div className="flex flex-wrap gap-2">{citations.map((source, index) => <a key={`${source.url}-${index}`} href={source.url} target="_blank" rel="noreferrer" className="max-w-full truncate rounded-lg border border-white/10 bg-white/[.03] px-3 py-2 text-[10px] text-slate-400 hover:border-cyan-300/30 hover:text-cyan-200">{source.title || source.url} ↗</a>)}</div></div>}
          </div>}

          {demoMode && !demo && <div className="neo-demo-panel rounded-3xl border border-amber-300/20 bg-[#151923] p-5 sm:p-6"><div className="mb-4 flex items-center justify-between gap-3"><div><div className="text-xs font-black uppercase tracking-[.2em] text-amber-200">Hardcoded demo vendor shortlist</div><p className="mt-1 text-xs text-slate-500">Sample data for this one prompt only · 100 notebooks</p></div><span className="neo-stamp">DEMO DATA</span></div><div className="grid gap-3 sm:grid-cols-2">{DEMO_VENDORS.map((vendor, index) => <article key={vendor.id} className={`neo-vendor-card rounded-2xl border border-white/10 bg-[#0B111B] p-4 ${selectedDemoVendor?.id === vendor.id ? "neo-selected" : ""}`}><div className="text-[10px] font-bold uppercase tracking-widest text-slate-600">Vendor 0{index + 1}</div><h3 className="mt-2 text-base font-bold text-white">{vendor.name}</h3><div className="mt-3 text-2xl font-black text-cyan-200">₹{vendor.unit_price_inr.toFixed(2)}<span className="ml-1 text-xs font-medium text-slate-500">/ notebook</span></div><div className="mt-3 space-y-1 text-xs text-slate-400"><div>MOQ: {vendor.moq} units</div><div>Delivery estimate: {vendor.delivery_days} days</div><div>Quantity requested: 100 notebooks</div></div><button type="button" onClick={() => chooseDemoVendor(vendor)} className="neo-button neo-button-blue mt-4 w-full">{selectedDemoVendor?.id === vendor.id ? "Selected ✓" : "Choose this vendor"}</button></article>)}</div><p className="mt-4 text-[10px] leading-5 text-slate-600">These fixed vendors and illustrative prices are mock data, not live supplier offers.</p>{selectedDemoVendor && <div className="neo-approval-panel mt-5 space-y-3 p-4"><div className="text-xs font-black uppercase tracking-[.18em]">Proposed action · demo only</div><div className="text-lg font-black">Prepare a simulated 100-notebook checkout with {selectedDemoVendor.name}</div><div className="grid grid-cols-2 gap-3 text-xs"><div>Unit price <strong>₹{selectedDemoVendor.unit_price_inr.toFixed(2)}</strong></div><div>Quantity <strong>100 notebooks</strong></div><div>MOQ <strong>{selectedDemoVendor.moq}</strong></div><div>Delivery estimate <strong>{selectedDemoVendor.delivery_days} days</strong></div></div><p className="text-xs leading-5">Approval only generates a local demo bill and a QR containing non-payment text. It does not place an order or initiate a payment.</p><button type="button" disabled={demoBusy} onClick={approveDemoAction} className="neo-button neo-button-yellow w-full">{demoBusy ? "Preparing demo…" : "APPROVE ACTION"}</button></div>}</div>}

          {demo && <div className="overflow-hidden rounded-3xl border border-amber-300/20 bg-[#151923] shadow-2xl"><div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-amber-300/[.06] p-5"><div><div className="text-xs font-black uppercase tracking-[.2em] text-amber-200">Approved demo simulation · not a real checkout</div><div className="mt-1 text-xs text-slate-500">{demo.vendor.name} · 100 units · simulated only</div></div><span className="rounded-full border border-amber-300/25 bg-amber-300/10 px-3 py-1.5 text-[9px] font-black uppercase tracking-widest text-amber-200">No real payment</span></div><div className="grid gap-6 p-5 md:grid-cols-[1fr_240px] md:p-6"><div><div className="text-[10px] font-bold uppercase tracking-widest text-slate-500">Illustrative demo amount · not payable</div><div className="mt-2 text-4xl font-black tracking-tight text-white">₹{demo.amount_inr.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</div><div className="mt-3 space-y-2 text-xs text-slate-400"><div className="flex justify-between gap-4"><span>Vendor</span><span className="text-slate-200">{demo.vendor.name}</span></div><div className="flex justify-between gap-4"><span>Quantity × unit price</span><span className="text-slate-200">100 × ₹{demo.unit_price_inr.toFixed(2)}</span></div><div className="flex justify-between gap-4"><span>Subtotal</span><span className="text-slate-200">₹{demo.subtotal_inr.toFixed(2)}</span></div><div className="flex justify-between gap-4"><span>Demo tax (5%)</span><span className="text-slate-200">₹{demo.tax_inr.toFixed(2)}</span></div><div className="flex justify-between gap-4"><span>Reference</span><span className="font-mono text-slate-200">{demo.reference}</span></div><div className="flex justify-between gap-4"><span>Purpose</span><span className="text-slate-200">100 notebooks · demo</span></div><div className="flex justify-between gap-4"><span>Status</span><span className="text-amber-200">Awaiting demo scan</span></div></div><div className="mt-5 rounded-xl border border-amber-300/15 bg-amber-300/[.05] p-3 text-[11px] leading-5 text-amber-100/80">{demo.notice} This QR contains demo text only; it is not a UPI QR and cannot debit an account.</div></div><div className="mx-auto w-full max-w-[230px] rounded-2xl bg-white p-4 text-center"><div className="mx-auto flex aspect-square items-center justify-center overflow-hidden rounded-lg bg-white p-2">{demo.qr_data_uri ? <img src={demo.qr_data_uri} alt="Demo-only QR code containing non-payment text" className="h-full w-full object-contain" /> : <div className="p-4 text-xs text-slate-600">QR library not installed. Run pip install -r requirements.txt</div>}</div><div className="mt-3 text-[10px] font-black uppercase tracking-widest text-slate-900">Demo scan panel</div><div className="mt-1 text-[9px] text-slate-500">Scan text only · no payment action</div></div></div><div className="border-t border-white/10 p-5"><div className="flex flex-wrap items-center justify-between gap-3"><div><div className="text-xs font-bold text-white">Simulated mobile scan</div><p className="mt-1 text-[11px] text-slate-500">After viewing the demo-only QR, simulate a scan here to unlock the fake receipt step.</p></div>{!mobileScanSimulated ? <button onClick={simulatePhoneScan} className="rounded-xl border border-cyan-300/30 bg-cyan-300/10 px-4 py-3 text-xs font-black uppercase tracking-wider text-cyan-100 hover:bg-cyan-300/20">Simulate mobile scan</button> : <span className="rounded-xl border border-emerald-300/20 bg-emerald-300/10 px-4 py-3 text-xs font-bold text-emerald-200">✓ Demo scan detected</span>}</div>{mobileScanSimulated && !receipt && <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-300/15 bg-emerald-300/[.04] p-4"><div><div className="text-xs font-bold text-emerald-100">Generate simulated receipt?</div><div className="mt-1 text-[11px] text-slate-500">This only prints fake transaction details inside AccessOne.</div></div><button disabled={demoBusy} onClick={approveDemo} className="rounded-xl bg-emerald-300 px-5 py-3 text-xs font-black uppercase tracking-wider text-[#06140F] disabled:opacity-50">{demoBusy ? "Approving..." : "Generate demo receipt"}</button></div>}{receipt && <div className="mt-4 rounded-2xl border border-emerald-300/20 bg-emerald-300/[.06] p-4"><div className="flex items-center justify-between"><div className="text-xs font-black uppercase tracking-widest text-emerald-200">Simulated approval receipt</div><span className="rounded-full bg-emerald-300/15 px-3 py-1 text-[9px] font-black text-emerald-200">DEMO APPROVED</span></div><div className="mt-4 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">{[["Transaction ID", receipt.transaction_id], ["Amount", `₹${receipt.amount_inr.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`], ["Payer", receipt.payer_vpa], ["Payee", receipt.payee_vpa], ["Reference", receipt.reference], ["Timestamp", new Date(receipt.timestamp).toLocaleString()]].map(([label, value]) => <div key={label}><div className="text-[9px] font-bold uppercase tracking-widest text-slate-500">{label}</div><div className="mt-1 break-all font-mono text-slate-200">{value}</div></div>)}</div><p className="mt-4 border-t border-white/10 pt-3 text-[10px] text-emerald-200/80">{receipt.note}</p></div>}</div></div>}
        </section>

        <aside className="hidden space-y-4 lg:block">
          <div className="rounded-2xl border border-white/10 bg-white/[.035] p-4"><div className="mb-4 text-[10px] font-black uppercase tracking-[.22em] text-slate-500">Live system</div><div className="space-y-4">{[["MIC INPUT", isRecording ? "Listening" : "Standby", isRecording], ["GROQ RESEARCH CORE", "Server-side API key", false], ["WEB GROUNDING", grounded ? "Sources attached" : "On demand", grounded], ["PAYMENT", "Demo-only sandbox", false]].map(([label, value, active]) => <div key={String(label)}><div className="flex items-center justify-between text-[9px] font-bold tracking-widest text-slate-500"><span>{label}</span><span className={active ? "text-emerald-300" : "text-slate-500"}>{active ? "● ACTIVE" : "○ READY"}</span></div><div className="mt-1 text-xs text-slate-300">{value}</div></div>)}</div></div>
          <div className="rounded-2xl border border-violet-300/15 bg-violet-300/[.04] p-4"><div className="mb-2 text-[10px] font-black uppercase tracking-[.2em] text-violet-200">Research protocol</div><ol className="list-decimal space-y-2 pl-4 text-xs leading-5 text-slate-500"><li>Interpret the request</li><li>Search current web sources</li><li>Extract supplier evidence</li><li>Compare caveats and links</li><li>Leave purchase decisions to you</li></ol></div>
          <div className="rounded-2xl border border-white/10 bg-white/[.035] p-4"><div className="text-[10px] font-black uppercase tracking-[.2em] text-slate-500">Build note</div><p className="mt-2 text-xs leading-5 text-slate-500">Vendor prices, stock and MOQs can change. Confirm them with the seller before placing an order.</p></div>
        </aside>
      </div>
      <footer className="relative z-10 border-t border-white/5 px-5 py-5 text-center text-[9px] font-semibold uppercase tracking-[.22em] text-slate-700">AccessOne · Research before action · No live orders or payments</footer>
    </main>
  );
}
