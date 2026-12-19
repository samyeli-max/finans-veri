// Finans asistanı aracısı (Cloudflare Worker) — Google Gemini ile çalışır.
// Uygulama buraya konuşur; Gemini API anahtarı yalnız burada (Cloudflare "Secret" olarak) durur, telefonda değil.
// Uygulama istekleri eski (Anthropic) biçimde gönderir; bu Worker onları Gemini biçimine çevirir, cevabı geri çevirir.
// Gerekli gizli değişkenler (Settings → Variables and Secrets → Secret):
//   GEMINI_API_KEY : aistudio.google.com → Get API key ile aldığın anahtar
//   APP_KEY        : uygulamanın asistan kurulum ekranında ürettiği uzun şifre
// İsteğe bağlı: GEMINI_MODEL (varsayılan aşağıda) — ör. daha ucuzu için gemini-3.5-flash-lite
// İsteğe bağlı: DAILY_LIMIT (varsayılan 200) — günlük istek sınırı
// İsteğe bağlı (önerilir): SAYAC adında bir KV bağlaması (Settings → Bindings → KV namespace).
//   Varsa günlük sayaç KV'de tutulur ve Cloudflare'in çalıştırdığı tüm kopyalarda ortak olur.
//   Yoksa sayaç yalnız o anki kopyanın belleğindedir (kaba).

const DEFAULT_MODEL = 'gemini-3.8-flash';
const API = 'https://generativelanguage.googleapis.com/v1beta/models/';
const MAX_BODY = 200_000; // bayt
const MAX_ANSWER = 2048; // cevap için token; düşünme payı ayrıca eklenir
const THINK_ROOM = 4096; // Gemini'de düşünme tokenleri de çıktı sınırına sayılır
const SKIP_SIG = 'skip_thought_signature_validator'; // imzasız eski geçmiş için Google'ın belgelediği değer
let day = '';
let count = 0;

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { 'content-type': 'application/json; charset=utf-8' } });

function same(a, b) {
  // sabit süreli karşılaştırma
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

const MODEL_RE = /^gemini-[a-z0-9.-]{1,60}$/;
export const modelOf = (env) => (MODEL_RE.test(env.GEMINI_MODEL || '') ? env.GEMINI_MODEL : DEFAULT_MODEL);

/** Anthropic biçimindeki araçları Gemini functionDeclarations'a çevirir */
export function toTools(tools) {
  if (!Array.isArray(tools) || !tools.length) return undefined;
  const decls = tools.map((t) => {
    const d = { name: t.name, description: t.description || '' };
    const sch = t.input_schema;
    // Parametresiz araçta şema gönderilmez
    if (sch && sch.properties && Object.keys(sch.properties).length) d.parametersJsonSchema = sch;
    return d;
  });
  return [{ functionDeclarations: decls }];
}

function toResponse(content, isError) {
  if (isError) return { error: String(content) };
  try {
    return { output: JSON.parse(content) };
  } catch {
    return { output: String(content) };
  }
}

/** tool_result bloklarına, eşleşen tool_use'un Gemini kimliğini ekler */
function linkIds(messages) {
  const ids = {};
  for (const m of messages) {
    if (!Array.isArray(m?.content)) continue;
    for (const b of m.content) {
      if (b?.type === 'tool_use' && b.gemini_id) ids[b.id] = b.gemini_id;
      if (b?.type === 'tool_result' && ids[b.tool_use_id]) b.gemini_id = ids[b.tool_use_id];
    }
  }
  return messages;
}

/** Anthropic biçimindeki mesajları Gemini contents'e çevirir */
export function toContents(messages) {
  linkIds(messages);
  const names = {}; // tool_use id → araç adı (functionResponse adı ister)
  const out = [];
  for (const m of messages) {
    if (!m || typeof m !== 'object') continue;
    const role = m.role === 'assistant' ? 'model' : 'user';
    const parts = [];
    if (typeof m.content === 'string') {
      if (m.content) parts.push({ text: m.content });
    } else if (Array.isArray(m.content)) {
      let firstCall = true;
      for (const b of m.content) {
        if (!b || typeof b !== 'object') continue;
        if (b.type === 'text') {
          const p = { text: String(b.text ?? '') };
          if (typeof b.thought_signature === 'string') p.thoughtSignature = b.thought_signature;
          if (p.text || p.thoughtSignature) parts.push(p);
        } else if (b.type === 'tool_use') {
          names[b.id] = b.name;
          const fc = { name: b.name, args: b.input && typeof b.input === 'object' ? b.input : {} };
          if (typeof b.gemini_id === 'string') fc.id = b.gemini_id;
          const p = { functionCall: fc };
          if (typeof b.thought_signature === 'string') p.thoughtSignature = b.thought_signature;
          else if (firstCall) p.thoughtSignature = SKIP_SIG; // Claude döneminden kalan geçmiş
          firstCall = false;
          parts.push(p);
        } else if (b.type === 'tool_result') {
          const text = typeof b.content === 'string' ? b.content
            : Array.isArray(b.content) ? b.content.map((c) => c?.text ?? '').join('\n') : '';
          const fr = { name: names[b.tool_use_id] || 'arac', response: toResponse(text, b.is_error) };
          if (typeof b.gemini_id === 'string') fr.id = b.gemini_id;
          parts.push({ functionResponse: fr });
        }
        // thinking / redacted_thinking blokları atlanır (Claude'a aitler)
      }
    }
    if (!parts.length) continue;
    const last = out[out.length - 1];
    if (last && last.role === role) last.parts.push(...parts);
    else out.push({ role, parts });
  }
  return out;
}

/** Cevap boş mu (metin de araç çağrısı da yok)? Böyle bir cevapta bir kez daha sorulur. */
export const isEmpty = (g) => {
  const parts = g?.candidates?.[0]?.content?.parts ?? [];
  const fr = g?.candidates?.[0]?.finishReason;
  return !g?.promptFeedback?.blockReason && (fr === 'STOP' || fr == null) && !parts.some((p) => !p.thought && (p.functionCall || (typeof p.text === 'string' && p.text.trim())));
};

/** Google'ın önerdiği bekleme (RetryInfo), en çok 8 sn */
function retryWait(g) {
  const d = (g?.error?.details ?? []).find((x) => typeof x?.retryDelay === 'string')?.retryDelay;
  const sec = d ? parseFloat(d) : 2;
  return Math.min(8, Math.max(1, Number.isFinite(sec) ? sec : 2)) * 1000;
}
export const sleep = { ms: (n) => new Promise((r) => setTimeout(r, n)) };

const rid = () => 'gx_' + Math.random().toString(36).slice(2, 12) + Date.now().toString(36);

/** Gemini cevabını uygulamanın beklediği (Anthropic) biçime çevirir */
export function fromGemini(g) {
  const cand = g?.candidates?.[0];
  const parts = cand?.content?.parts ?? [];
  const content = [];
  let calls = 0;
  for (const p of parts) {
    if (p.thought) continue; // düşünme özetleri gösterilmez
    if (p.functionCall) {
      calls++;
      const b = { type: 'tool_use', id: p.functionCall.id || rid(), name: p.functionCall.name, input: p.functionCall.args || {} };
      if (p.functionCall.id) b.gemini_id = p.functionCall.id;
      if (p.thoughtSignature) b.thought_signature = p.thoughtSignature;
      content.push(b);
    } else if (typeof p.text === 'string') {
      const b = { type: 'text', text: p.text };
      if (p.thoughtSignature) b.thought_signature = p.thoughtSignature;
      content.push(b);
    }
  }
  const fr = cand?.finishReason;
  const hasText = content.some((b) => b.type === 'text' && b.text.trim());
  if (!calls && !hasText) {
    const why = g?.promptFeedback?.blockReason || fr;
    if (why === 'MALFORMED_FUNCTION_CALL') content.push({ type: 'text', text: 'Bir adımda takıldım; soruyu biraz farklı sorar mısın? (MALFORMED_FUNCTION_CALL)' });
    else if (why && why !== 'MAX_TOKENS') content.push({ type: 'text', text: `Bu soruya cevap üretemedim; biraz farklı sorar mısın? (${why === 'STOP' ? 'boş cevap' : why})` });
  }
  const stop_reason = calls ? 'tool_use' : fr === 'MAX_TOKENS' ? 'max_tokens' : 'end_turn';
  const u = g?.usageMetadata;
  return { content, stop_reason, ...(u ? { usage: { input_tokens: u.promptTokenCount ?? 0, output_tokens: (u.candidatesTokenCount ?? 0) + (u.thoughtsTokenCount ?? 0) } } : {}) };
}

export default {
  async fetch(request, env) {
    if (request.method === 'GET') return json({ ok: true, service: 'finans-asistan', model: modelOf(env) });
    if (request.method !== 'POST') return json({ error: 'yalnız POST' }, 405);
    if (!env.APP_KEY || !env.GEMINI_API_KEY) return json({ error: 'Worker ayarları eksik: APP_KEY ve GEMINI_API_KEY gizli değişkenlerini ekle' }, 500);
    if (!same(request.headers.get('x-app-key') || '', env.APP_KEY)) return json({ error: 'yetkisiz' }, 401);

    const today = new Date().toISOString().slice(0, 10);
    const limit = Number(env.DAILY_LIMIT || 200);
    if (env.SAYAC) {
      // KV: tüm kopyalarda ortak sayaç (aynı anda gelen birkaç istek bir iki fazla geçebilir; sınır yine korunur)
      const key = `gun:${today}`;
      const n = Number((await env.SAYAC.get(key)) || 0) + 1;
      if (n > limit) return json({ error: 'günlük sınır doldu' }, 429);
      await env.SAYAC.put(key, String(n), { expirationTtl: 2 * 86400 });
    } else {
      if (today !== day) { day = today; count = 0; }
      if (++count > limit) return json({ error: 'günlük sınır doldu' }, 429);
    }

    const text = await request.text();
    if (text.length > MAX_BODY) return json({ error: 'istek çok büyük' }, 413);
    let body;
    try { body = JSON.parse(text); } catch { return json({ error: 'geçersiz JSON' }, 400); }
    if (!Array.isArray(body.messages)) return json({ error: 'messages yok' }, 400);
    if (Array.isArray(body.tools) && body.tools.length > 40) return json({ error: 'çok fazla araç' }, 400);
    if (typeof body.system === 'string' && body.system.length > 20_000) return json({ error: 'sistem metni çok uzun' }, 413);

    // Model ve üst sınırlar burada sabit: uygulama başka model ya da çok uzun cevap isteyemez
    const answer = Math.min(Number(body.max_tokens) || 1024, MAX_ANSWER);
    const tools = toTools(body.tools);
    const contents = toContents(body.messages);
    if (!contents.length) return json({ error: 'boş mesaj' }, 400);
    const payload = {
      contents,
      generationConfig: { maxOutputTokens: answer + THINK_ROOM },
      ...(typeof body.system === 'string' ? { systemInstruction: { parts: [{ text: body.system }] } } : {}),
      ...(tools ? { tools } : {}),
    };

    const model = modelOf(env);
    const call = async () => {
      const r = await fetch(`${API}${model}:generateContent`, {
        method: 'POST',
        headers: { 'x-goog-api-key': env.GEMINI_API_KEY, 'content-type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const raw = await r.text();
      let g = null;
      try { g = JSON.parse(raw); } catch { /* aşağıda */ }
      return { r, raw, g };
    };
    // Kısa süreli yoğunluk/kota (429, 503) ya da boş cevapta bir kez daha dene
    let { r, raw, g } = await call();
    if (r.status === 429 || r.status === 503) { await sleep.ms(retryWait(g)); ({ r, raw, g } = await call()); }
    else if (r.ok && isEmpty(g)) ({ r, raw, g } = await call());
    if (!r.ok) {
      const msg = g?.error?.message || raw.slice(0, 300);
      if ((r.status === 400 || r.status === 403) && /api key|api_key/i.test(msg))
        return json({ type: 'error', error: { type: 'auth', message: "Gemini anahtarı geçersiz: Worker'daki GEMINI_API_KEY'i kontrol et." } }, 502);
      if (r.status === 404) return json({ type: 'error', error: { type: 'model', message: `Model bulunamadı (${model}). GEMINI_MODEL ayarını kontrol et.` } }, 502);
      if (r.status === 429) return json({ type: 'error', error: { type: 'quota', message: "Gemini kota sınırı (ücretsiz katmanda dakikalık/günlük istek sınırı). Biraz bekleyip tekrar dene; sık oluyorsa AI Studio'da faturalandırmayı aç." } }, 429);
      return json({ type: 'error', error: { type: g?.error?.status || 'api', message: msg } }, r.status);
    }
    if (!g) return json({ type: 'error', error: { type: 'api', message: 'Gemini anlaşılmayan cevap verdi' } }, 502);
    return json(fromGemini(g));
  },
};
