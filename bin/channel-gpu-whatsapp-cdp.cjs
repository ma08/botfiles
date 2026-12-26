#!/usr/bin/env node
"use strict";

/**
 * Loopback CDP client for official WhatsApp Web on research-gpu-01.
 *
 * Connects in-memory over 127.0.0.1:9225 using playwright-core without writing
 * DOM snapshots or message contents to disk. Read subcommands query
 * WAWebCollections / WAWebFtsClient / loadEarlierMsgs directly without opening
 * UI chat threads or sending read receipts, with non-opening DOM fallbacks.
 * Outbound sends require --approved and non-empty stdin, verify the exact active
 * chat model before inserting text, and read back server ack state.
 */

const fs = require("fs");
const path = require("path");
const os = require("os");

const rootDir =
  process.env.ZONE_CHANNEL_ROOT ||
  path.join(os.homedir(), "pro/lab/zone-channel-ingest");
const pwModuleRoot =
  process.env.ZONE_GPU_WHATSAPP_NODE_MODULES ||
  path.join(rootDir, "tools/playwright-cli/0.1.24/node_modules");

let chromium;
try {
  ({ chromium } = require(path.join(pwModuleRoot, "playwright-core")));
} catch (err) {
  ({ chromium } = require("playwright-core"));
}

const endpoint = process.env.ZONE_GPU_WHATSAPP_CDP || "http://127.0.0.1:9225";

class CliExit extends Error {
  constructor(payload, exitCode = 0) {
    super("CLI_EXIT");
    this.payload = payload;
    this.exitCode = exitCode;
  }
}

function emitJson(obj, exitCode = 0) {
  throw new CliExit(obj, exitCode);
}

function emitError(message, exitCode = 1, data = null) {
  throw new CliExit({ success: false, data, error: message }, exitCode);
}

async function writeStdoutAndExit(obj, exitCode = 0) {
  const payload = `${JSON.stringify(obj, null, 2)}\n`;
  await new Promise((resolve) => {
    if (process.stdout.write(payload)) {
      resolve();
    } else {
      process.stdout.once("drain", resolve);
    }
  });
  process.exit(exitCode);
}

function parseTimeArg(raw, isEnd = false) {
  if (!raw) return null;
  const trimmed = String(raw).trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    const iso = isEnd ? `${trimmed}T23:59:59.999Z` : `${trimmed}T00:00:00.000Z`;
    const ms = Date.parse(iso);
    return Number.isFinite(ms) ? Math.floor(ms / 1000) : null;
  }
  const ms = Date.parse(trimmed);
  if (!Number.isFinite(ms)) {
    throw new Error(`Invalid timestamp value: ${raw}`);
  }
  return Math.floor(ms / 1000);
}

function parseFlags(argv) {
  const positional = [];
  const flags = {};
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (!arg.startsWith("--")) {
      positional.push(arg);
      continue;
    }
    const eqIdx = arg.indexOf("=");
    if (eqIdx !== -1) {
      const k = arg.slice(2, eqIdx);
      flags[k] = arg.slice(eqIdx + 1);
      continue;
    }
    const key = arg.slice(2);
    const boolFlags = new Set([
      "archived",
      "no-archived",
      "pinned",
      "no-pinned",
      "muted",
      "no-muted",
      "unread",
      "no-unread",
      "asc",
      "from-me",
      "from-them",
      "starred",
      "forwarded",
      "has-media",
      "json",
      "read-only",
      "full",
      "events",
      "approved",
      "reload-if-update",
      "quiet",
      "require-connected",
      "help",
    ]);
    if (boolFlags.has(key)) {
      flags[key] = true;
    } else if (i + 1 < argv.length) {
      flags[key] = argv[i + 1];
      i += 1;
    } else {
      flags[key] = true;
    }
  }
  return { positional, flags };
}

async function withWhatsAppPage(fn, { allowNavigate = false } = {}) {
  let browser;
  try {
    browser = await chromium.connectOverCDP(endpoint, { timeout: 10000 });
  } catch (err) {
    emitError(
      `Cannot connect to GPU WhatsApp browser at ${endpoint}: ${err.message || err}`,
      69
    );
  }
  try {
    const contexts = browser.contexts();
    const pages = contexts.flatMap((c) => c.pages());
    let page = pages.find((p) => p.url().startsWith("https://web.whatsapp.com"));
    if (!page && allowNavigate && contexts[0]) {
      page = pages[0] || (await contexts[0].newPage());
      await page.goto("https://web.whatsapp.com/", {
        waitUntil: "domcontentloaded",
        timeout: 30000,
      });
    }
    if (!page) {
      emitError(
        "No https://web.whatsapp.com tab is open in the dedicated GPU Chrome profile. Run `channel-gpu-whatsapp open` or `channel-gpu-whatsapp maintain`.",
        69
      );
    }
    return await fn(page);
  } finally {
    try {
      await browser.close();
    } catch {}
  }
}

/**
 * Shared browser-side helper source injected into page.evaluate calls.
 * Strictly read-only unless explicitly invoked by the approved send workflow.
 */
const PAGE_HELPER_SRC = `
(() => {
  const safeReq = (name) => {
    try { return typeof window.require === "function" ? window.require(name) : null; }
    catch { return null; }
  };

  const getDialogInfo = () => Array.from(document.querySelectorAll('[role="dialog"]')).map((d) => ({
    testId: d.getAttribute("data-testid") || null,
    ariaLabel: d.getAttribute("aria-label") || null,
    headings: Array.from(d.querySelectorAll('h1, h2, h3, [role="heading"]'))
      .map((h) => (h.textContent || "").trim().slice(0, 80))
      .filter(Boolean),
    buttons: Array.from(d.querySelectorAll('button, [role="button"]'))
      .map((b) => (b.getAttribute("aria-label") || b.textContent || "").trim().slice(0, 60))
      .filter(Boolean),
  }));

  const dismissBenignModals = () => {
    const dismissed = [];
    for (const d of Array.from(document.querySelectorAll('[role="dialog"]'))) {
      const testId = d.getAttribute("data-testid") || "";
      const headings = Array.from(d.querySelectorAll('h1, h2, h3, [role="heading"]'))
        .map((h) => (h.textContent || "").trim());
      if (testId === "voip-calling-nux-tooltip") {
        const btn = Array.from(d.querySelectorAll('button, [role="button"]'))
          .find((b) => /close|dismiss|got it/i.test((b.getAttribute("aria-label") || b.textContent || "").trim()));
        if (btn) { btn.click(); dismissed.push("voip-calling-nux-tooltip"); }
      } else if (headings.some((h) => /^camera not found$/i.test(h) || /^microphone not found$/i.test(h))) {
        const okBtn = Array.from(d.querySelectorAll('button, [role="button"]'))
          .find((b) => /^ok$/i.test((b.getAttribute("aria-label") || b.textContent || "").trim()));
        if (okBtn) { okBtn.click(); dismissed.push(headings[0]); }
      } else if (/what['’]s new on whatsapp web/i.test(d.textContent || "")) {
        const closeBtn = Array.from(d.querySelectorAll('button, [role="button"]'))
          .find((b) => /close/i.test((b.getAttribute("aria-label") || b.textContent || "").trim()));
        if (closeBtn) { closeBtn.click(); dismissed.push("whats-new-dialog"); }
      }
    }
    return dismissed;
  };

  const buildIdentityMaps = () => {
    const col = safeReq("WAWebCollections");
    const meMod = safeReq("WAWebUserPrefsMeUser");
    const sockMod = safeReq("WAWebSocketModel");
    const loadMod = safeReq("WAWebChatLoadMessages");
    const ftsMod = safeReq("WAWebFtsClient");
    const cmdMod = safeReq("WAWebCmd");

    const mePnWid = meMod && meMod.getMaybeMePnUser ? meMod.getMaybeMePnUser() : null;
    const meLidWid = meMod && meMod.getMaybeMeLidUser ? meMod.getMaybeMeLidUser() : null;
    const mePhone = mePnWid && mePnWid.user ? String(mePnWid.user).replace(/\\D/g, "") : "";
    const meCanonicalJid = mePhone ? (mePhone + "@s.whatsapp.net") : null;
    const meLidStr = meLidWid ? String(meLidWid._serialized || meLidWid) : null;
    const mePnStr = mePnWid ? String(mePnWid._serialized || mePnWid) : null;

    const lidToCanonical = new Map();
    const canonicalToRaw = new Map();
    const jidToName = new Map();

    if (meLidStr && meCanonicalJid) {
      lidToCanonical.set(meLidStr, meCanonicalJid);
      canonicalToRaw.set(meCanonicalJid, meLidStr);
    }
    if (mePnStr && meCanonicalJid) {
      canonicalToRaw.set(meCanonicalJid, mePnStr);
    }

    const widToStr = (w) => {
      if (!w) return "";
      if (typeof w === "string") return w;
      if (typeof w._serialized === "string") return w._serialized;
      if (w.user && w.server) return w.user + "@" + w.server;
      return String(w);
    };

    const normalizeRawJid = (raw) => {
      const s = widToStr(raw);
      if (!s) return "";
      if (lidToCanonical.has(s)) return lidToCanonical.get(s);
      if (s.endsWith("@c.us")) return s.slice(0, -5) + "@s.whatsapp.net";
      return s;
    };

    if (col && col.Contact) {
      for (const c of col.Contact.getModelsArray()) {
        const cid = widToStr(c.id);
        const pn = widToStr(c.phoneNumber);
        const label = c.name || c.shortName || c.pushname || c.verifiedName || "";
        if (cid && pn && cid.endsWith("@lid")) {
          const digits = pn.split("@")[0].replace(/\\D/g, "");
          if (digits) {
            const canon = digits + "@s.whatsapp.net";
            lidToCanonical.set(cid, canon);
            canonicalToRaw.set(canon, cid);
            if (label) jidToName.set(canon, label);
          }
        }
        if (cid && label) {
          jidToName.set(normalizeRawJid(cid), label);
        }
      }
    }

    const canonicalChatJid = (chat) => {
      if (!chat) return "";
      const raw = widToStr(chat.id);
      if ((meLidStr && raw === meLidStr) || (mePnStr && raw === mePnStr) || (chat.contact && chat.contact.isMe)) {
        return meCanonicalJid || normalizeRawJid(raw);
      }
      return normalizeRawJid(raw);
    };

    const chatDisplayName = (chat) => {
      if (!chat) return "";
      const cJid = canonicalChatJid(chat);
      const raw = widToStr(chat.id);
      const isSelf = (meCanonicalJid && cJid === meCanonicalJid) || (meLidStr && raw === meLidStr);
      const base = chat.formattedTitle || chat.name || (chat.contact && (chat.contact.name || chat.contact.pushname || chat.contact.verifiedName)) || jidToName.get(cJid) || cJid;
      return isSelf && !base ? "Me" : String(base || "");
    };

    const chatKind = (chat) => {
      const raw = widToStr(chat && chat.id);
      if (raw.endsWith("@g.us") || Boolean(chat && chat.isGroup)) return "group";
      if (raw.endsWith("@newsletter")) return "newsletter";
      if (raw.endsWith("@broadcast")) return "broadcast";
      return "dm";
    };

    const parseTargetAliases = (input) => {
      if (!input) return new Set();
      const s = String(input).trim();
      const lower = s.toLowerCase();
      const set = new Set([s, lower]);
      if (lower === "self" || lower === "me") {
        if (meCanonicalJid) set.add(meCanonicalJid);
        if (meLidStr) set.add(meLidStr);
        if (mePnStr) set.add(mePnStr);
        if (mePhone) set.add(mePhone);
        return set;
      }
      if (/^\\+?\\d{7,15}$/.test(s)) {
        const digits = s.replace(/\\D/g, "");
        set.add(digits);
        set.add(digits + "@s.whatsapp.net");
        set.add(digits + "@c.us");
        const mapped = canonicalToRaw.get(digits + "@s.whatsapp.net");
        if (mapped) set.add(mapped);
      } else if (s.endsWith("@s.whatsapp.net")) {
        const user = s.slice(0, -"@s.whatsapp.net".length);
        set.add(user + "@c.us");
        const mapped = canonicalToRaw.get(s);
        if (mapped) set.add(mapped);
      } else if (s.endsWith("@c.us")) {
        const user = s.slice(0, -"@c.us".length);
        const canon = user + "@s.whatsapp.net";
        set.add(canon);
        const mapped = canonicalToRaw.get(canon);
        if (mapped) set.add(mapped);
      } else if (s.endsWith("@lid")) {
        const canon = lidToCanonical.get(s);
        if (canon) set.add(canon);
      }
      return set;
    };

    const matchesChat = (chat, targetInput) => {
      if (!chat || !targetInput) return false;
      const aliases = parseTargetAliases(targetInput);
      const raw = widToStr(chat.id);
      const canon = canonicalChatJid(chat);
      return aliases.has(raw) || aliases.has(canon);
    };

    const formatMessage = (m, chatLookup) => {
      const msgIdObj = m && m.id ? m.id : {};
      const remoteRaw = widToStr(msgIdObj.remote || m.from || m.to);
      const chatObj = (chatLookup && chatLookup.get(remoteRaw)) || (col && col.Chat ? col.Chat.get(remoteRaw) : null);
      const chatJid = chatObj ? canonicalChatJid(chatObj) : normalizeRawJid(remoteRaw);
      const chatName = chatObj ? chatDisplayName(chatObj) : (jidToName.get(chatJid) || chatJid);
      const fromMe = Boolean(msgIdObj.fromMe ?? m.self === "out");
      const rawSender = fromMe
        ? (meCanonicalJid || mePnStr || meLidStr || "")
        : widToStr(m.author || m.from || remoteRaw);
      const senderJid = normalizeRawJid(rawSender);
      const senderName = fromMe
        ? "Me"
        : (jidToName.get(senderJid) || (chatJid.endsWith("@g.us") ? senderJid : chatName) || senderJid);
      const mType = String(m.type || "chat");
      const mediaTypes = new Set(["image", "video", "audio", "ptt", "document", "sticker"]);
      const looksLikeBase64Thumb = (val) => {
        if (typeof val !== "string") return false;
        const s = val.trim();
        if (s.length < 64) return false;
        if (/^(?:data:image\\/|\\/9j\\/|iVBORw0KGgo|R0lGOD|UklGR)/.test(s)) return true;
        return s.length >= 200 && !/\\s/.test(s) && /^[A-Za-z0-9+/=]+$/.test(s);
      };
      const safeText = (val) => {
        const s = String(val || "");
        return looksLikeBase64Thumb(s) ? "" : s;
      };
      const textBody = mType === "chat" ? safeText(m.body) : "";
      const caption =
        mType === "chat"
          ? ""
          : mediaTypes.has(mType)
            ? safeText(m.caption)
            : safeText(m.caption || m.body);
      const filename = String(m.filename || "");
      const displayText =
        textBody ||
        caption ||
        (mType === "document" && filename ? filename : mType !== "chat" ? "[" + mType + "]" : "");
      const tsSec = typeof m.t === "number" ? m.t : 0;
      const isoTs = tsSec > 0 ? new Date(tsSec * 1000).toISOString().replace(/\\.000Z$/, "Z") : "";
      return {
        ChatJID: chatJid,
        ChatName: chatName,
        MsgID: String(msgIdObj.id || widToStr(msgIdObj) || ""),
        SenderJID: senderJid,
        SenderName: senderName,
        Timestamp: isoTs,
        FromMe: fromMe,
        Text: textBody,
        DisplayText: displayText,
        IsForwarded: Boolean(m.isForwarded),
        ForwardingScore: Number(m.forwardingScore || 0),
        ReactionToID: "",
        ReactionEmoji: "",
        MediaType: mediaTypes.has(mType) ? (mType === "ptt" ? "audio" : mType) : "",
        MediaCaption: caption,
        Filename: String(m.filename || ""),
        MimeType: String(m.mimetype || ""),
        DirectPath: String(m.directPath || ""),
        LocalPath: "",
        DownloadedAt: "",
        Starred: Boolean(m.isStarred),
        StarredAt: "",
        Revoked: mType === "revoked",
        DeletedForMe: false,
        Snippet: displayText.slice(0, 160),
        _ts: tsSec,
      };
    };

    const stripPrivateTs = (formatted) => {
      const copy = Object.assign({}, formatted);
      delete copy._ts;
      return copy;
    };

    return {
      col, meMod, sockMod, loadMod, ftsMod, cmdMod,
      mePhone, meCanonicalJid, meLidStr, mePnStr,
      widToStr, normalizeRawJid, canonicalChatJid, chatDisplayName, chatKind,
      parseTargetAliases, matchesChat, formatMessage, stripPrivateTs,
      getDialogInfo, dismissBenignModals,
    };
  };

  return { buildIdentityMaps, getDialogInfo, dismissBenignModals };
})()
`;

async function cmdAuthStatus(flags) {
  return withWhatsAppPage(async (page) => {
    const status = await page.evaluate((helperSrc) => {
      const h = eval(helperSrc);
      h.dismissBenignModals();
      const ctx = h.buildIdentityMaps();
      const hasQr = Boolean(
        document.querySelector('canvas[aria-label*="Scan" i], [data-testid="qrcode"]')
      );
      const hasSidePane = Boolean(document.querySelector("#pane-side"));
      const loggedIn = Boolean(
        (ctx.meMod && ctx.meMod.hasLoggedIn && ctx.meMod.hasLoggedIn()) ||
          (hasSidePane && !hasQr)
      );
      const socketState =
        ctx.sockMod && ctx.sockMod.Socket && ctx.sockMod.Socket.state
          ? String(ctx.sockMod.Socket.state)
          : hasSidePane && navigator.onLine
            ? "CONNECTED"
            : "UNKNOWN";
      const connected = socketState === "CONNECTED";
      const chats = ctx.col && ctx.col.Chat ? ctx.col.Chat.getModelsArray() : [];
      const msgs = ctx.col && ctx.col.Msg ? ctx.col.Msg.getModelsArray() : [];
      const maxT = msgs.reduce((acc, m) => Math.max(acc, Number(m.t || 0)), 0);
      const butterbar = document.querySelector('[data-testid="chat-butterbar"]');
      const butterbarText = butterbar ? (butterbar.textContent || "").trim() : "";
      return {
        authenticated: loggedIn && !hasQr,
        needs_relink: hasQr,
        connected,
        socket_state: socketState,
        online: Boolean(navigator.onLine),
        linked_jid: ctx.meCanonicalJid || "",
        phone: ctx.mePhone || "",
        chat_count: chats.length,
        loaded_message_count: msgs.length,
        latest_message_ts: maxT ? new Date(maxT * 1000).toISOString().replace(/\.000Z$/, "Z") : null,
        update_available: /new version of whatsapp is available/i.test(butterbarText),
        dialogs: h.getDialogInfo(),
        backend: "gpu-whatsapp-web",
      };
    }, PAGE_HELPER_SRC);

    if (!status.authenticated || status.needs_relink) {
      emitError(
        status.needs_relink
          ? "GPU WhatsApp Web requires QR relinking in GPU Desktop (`channel-gpu-whatsapp open`)."
          : "GPU WhatsApp Web is not authenticated.",
        69,
        status
      );
    }
    if (flags["require-connected"] && !status.connected) {
      emitError(
        `GPU WhatsApp Web socket is not connected (state=${status.socket_state}).`,
        69,
        status
      );
    }
    emitJson({ success: true, data: status, error: null }, 0);
  });
}

async function cmdMaintain(flags) {
  return withWhatsAppPage(
    async (page) => {
      const before = await page.evaluate((helperSrc) => {
        const h = eval(helperSrc);
        const dismissed = h.dismissBenignModals();
        const butterbar = document.querySelector('[data-testid="chat-butterbar"]');
        const butterbarText = butterbar ? (butterbar.textContent || "").trim() : "";
        const composer = document.querySelector('#main footer [contenteditable="true"]');
        const hasDraft = Boolean(composer && (composer.textContent || "").trim().length > 0);
        return {
          dismissed,
          updateAvailable: /new version of whatsapp is available/i.test(butterbarText),
          hasDraft,
        };
      }, PAGE_HELPER_SRC);

      let reloaded = false;
      if (flags["reload-if-update"] && before.updateAvailable && !before.hasDraft) {
        await page.reload({ waitUntil: "domcontentloaded", timeout: 30000 });
        await page.waitForSelector('#pane-side, canvas[aria-label*="Scan" i], [data-testid="qrcode"]', {
          timeout: 30000,
        });
        await page.waitForTimeout(1500);
        await page.evaluate((helperSrc) => {
          const h = eval(helperSrc);
          h.dismissBenignModals();
        }, PAGE_HELPER_SRC);
        reloaded = true;
      }

      const scratchCliDir = path.join(rootDir, "whatsapp-control/.playwright-cli");
      let cleanedFiles = 0;
      if (fs.existsSync(scratchCliDir)) {
        for (const entry of fs.readdirSync(scratchCliDir)) {
          if (/^(page-.*\.(yml|yaml|png)|console-.*\.log)$/.test(entry)) {
            try {
              fs.unlinkSync(path.join(scratchCliDir, entry));
              cleanedFiles += 1;
            } catch {}
          }
        }
      }

      if (!flags.quiet) {
        emitJson({
          success: true,
          data: {
            dismissed_modals: before.dismissed,
            update_available: before.updateAvailable,
            reloaded,
            cleaned_scratch_files: cleanedFiles,
          },
          error: null,
        });
      }
      return;
    },
    { allowNavigate: true }
  );
}

async function cmdChatsList(flags) {
  const limit = Math.min(Math.max(parseInt(flags.limit || "50", 10) || 50, 1), 500);
  const query = flags.query ? String(flags.query).trim().toLowerCase() : "";

  return withWhatsAppPage(async (page) => {
    const res = await page.evaluate(
      ({ helperSrc, opts }) => {
        const h = eval(helperSrc);
        h.dismissBenignModals();
        const ctx = h.buildIdentityMaps();
        if (ctx.col && ctx.col.Chat) {
          const rawChats = ctx.col.Chat.getModelsArray().slice();
          rawChats.sort((a, b) => Number(b.t || 0) - Number(a.t || 0));
          const items = [];
          for (const c of rawChats) {
            const jid = ctx.canonicalChatJid(c);
            const name = ctx.chatDisplayName(c);
            const kind = ctx.chatKind(c);
            const archived = Boolean(c.archive);
            const pinned = Boolean(c.pin);
            const muteExp = Number(c.muteExpiration || 0);
            const isMuted = muteExp === -1 || muteExp > Math.floor(Date.now() / 1000);
            const unreadCount = Math.max(Number(c.unreadCount || 0), 0);
            const unread = unreadCount > 0 || Number(c.unreadCount || 0) === -1;
            const tsSec = Number(c.t || 0);
            const lastTs = tsSec > 0 ? new Date(tsSec * 1000).toISOString().replace(/\.000Z$/, "Z") : "";

            if (opts.archived && !archived) continue;
            if (opts.noArchived && archived) continue;
            if (opts.pinned && !pinned) continue;
            if (opts.noPinned && pinned) continue;
            if (opts.muted && !isMuted) continue;
            if (opts.noMuted && isMuted) continue;
            if (opts.unread && !unread) continue;
            if (opts.noUnread && unread) continue;
            if (opts.query) {
              const hay = `${name}\n${jid}\n${ctx.widToStr(c.id)}`.toLowerCase();
              if (!hay.includes(opts.query)) continue;
            }

            items.push({
              jid,
              kind,
              name,
              last_message_ts: lastTs,
              archived,
              pinned,
              muted_until: muteExp > 0 ? muteExp : 0,
              unread,
              unread_count: unreadCount,
            });
            if (items.length >= opts.limit) break;
          }
          return { ok: true, items };
        }

        // Non-opening DOM fallback on #pane-side if internal collections are unavailable
        const pane = document.querySelector("#pane-side");
        if (!pane) return { ok: false, err: "WhatsApp Web #pane-side is not available." };
        const rows = Array.from(pane.querySelectorAll('[role="listitem"], [role="row"]'));
        const items = [];
        for (const r of rows) {
          const titleEl = r.querySelector("span[title]");
          const name = titleEl ? (titleEl.getAttribute("title") || "").trim() : "";
          if (!name) continue;
          if (opts.query && !name.toLowerCase().includes(opts.query)) continue;
          items.push({
            jid: `dom:${name}`,
            kind: "dm",
            name,
            last_message_ts: "",
            archived: false,
            pinned: false,
            muted_until: 0,
            unread: false,
            unread_count: 0,
          });
          if (items.length >= opts.limit) break;
        }
        return { ok: true, items };
      },
      {
        helperSrc: PAGE_HELPER_SRC,
        opts: {
          limit,
          query,
          archived: Boolean(flags.archived),
          noArchived: Boolean(flags["no-archived"]),
          pinned: Boolean(flags.pinned),
          noPinned: Boolean(flags["no-pinned"]),
          muted: Boolean(flags.muted),
          noMuted: Boolean(flags["no-muted"]),
          unread: Boolean(flags.unread),
          noUnread: Boolean(flags["no-unread"]),
        },
      }
    );

    if (!res.ok) emitError(res.err || "Failed to list chats", 69);
    emitJson({ success: true, data: res.items, error: null });
  });
}

async function cmdMessagesList(flags) {
  const limit = Math.min(Math.max(parseInt(flags.limit || "50", 10) || 50, 1), 500);
  const afterSec = parseTimeArg(flags.after, false);
  const beforeSec = parseTimeArg(flags.before, true);

  return withWhatsAppPage(async (page) => {
    const res = await page.evaluate(
      async ({ helperSrc, opts }) => {
        const h = eval(helperSrc);
        h.dismissBenignModals();
        const ctx = h.buildIdentityMaps();
        if (!ctx.col || !ctx.col.Msg || !ctx.col.Chat) {
          return { ok: false, err: "WAWebCollections unavailable in WhatsApp Web tab." };
        }

        const chatLookup = new Map();
        for (const c of ctx.col.Chat.getModelsArray()) {
          chatLookup.set(ctx.widToStr(c.id), c);
        }

        let candidateMsgs = [];
        if (opts.chat) {
          const targetChat = ctx.col.Chat.getModelsArray().find((c) => ctx.matchesChat(c, opts.chat));
          if (!targetChat) {
            return { ok: true, messages: [] };
          }
          // Hydrate older messages from IndexedDB without opening UI thread (zero read receipts)
          if (ctx.loadMod && typeof ctx.loadMod.loadEarlierMsgs === "function") {
            for (let pageIdx = 0; pageIdx < 6; pageIdx += 1) {
              const arr = targetChat.msgs ? targetChat.msgs.getModelsArray() : [];
              const oldestT = arr.length ? Number(arr[0].t || 0) : 0;
              const haveEnough =
                arr.length >= opts.limit * 2 &&
                (!opts.afterSec || (oldestT > 0 && oldestT <= opts.afterSec));
              if (haveEnough || targetChat.noEarlierMsgs) break;
              try {
                const loaded = await ctx.loadMod.loadEarlierMsgs(targetChat);
                if (!loaded || (Array.isArray(loaded) && loaded.length === 0)) break;
              } catch {
                break;
              }
            }
          }
          candidateMsgs = targetChat.msgs ? targetChat.msgs.getModelsArray().slice() : [];
        } else {
          candidateMsgs = ctx.col.Msg.getModelsArray().slice();
        }

        const senderAliases = opts.sender ? ctx.parseTargetAliases(opts.sender) : null;
        const formatted = [];
        for (const m of candidateMsgs) {
          if (!m || m.type === "gp2" || m.type === "e2e_notification" || m.type === "notification_template" || m.type === "Ciphertext") {
            continue;
          }
          const fm = ctx.formatMessage(m, chatLookup);
          if (!fm.MsgID) continue;
          if (opts.afterSec !== null && fm._ts < opts.afterSec) continue;
          if (opts.beforeSec !== null && fm._ts > opts.beforeSec) continue;
          if (opts.fromMe && !fm.FromMe) continue;
          if (opts.fromThem && fm.FromMe) continue;
          if (opts.starred && !fm.Starred) continue;
          if (opts.forwarded && !fm.IsForwarded) continue;
          if (senderAliases && !senderAliases.has(fm.SenderJID)) continue;
          formatted.push(fm);
        }

        formatted.sort((a, b) => (opts.asc ? a._ts - b._ts : b._ts - a._ts));
        const sliced = formatted.slice(0, opts.limit).map(ctx.stripPrivateTs);
        return { ok: true, messages: sliced };
      },
      {
        helperSrc: PAGE_HELPER_SRC,
        opts: {
          limit,
          chat: flags.chat ? String(flags.chat) : null,
          afterSec,
          beforeSec,
          asc: Boolean(flags.asc),
          fromMe: Boolean(flags["from-me"]),
          fromThem: Boolean(flags["from-them"]),
          starred: Boolean(flags.starred),
          forwarded: Boolean(flags.forwarded),
          sender: flags.sender ? String(flags.sender) : null,
        },
      }
    );

    if (!res.ok) emitError(res.err || "Failed to list messages", 69);
    emitJson({ success: true, data: { fts: true, messages: res.messages }, error: null });
  });
}

async function cmdMessagesSearch(query, flags) {
  if (!query || !String(query).trim()) {
    emitError("Usage: messages search <query> [--limit N] [--chat JID]", 2);
  }
  const cleanQuery = String(query).trim();
  const limit = Math.min(Math.max(parseInt(flags.limit || "50", 10) || 50, 1), 500);
  const afterSec = parseTimeArg(flags.after, false);
  const beforeSec = parseTimeArg(flags.before, true);

  return withWhatsAppPage(async (page) => {
    const res = await page.evaluate(
      async ({ helperSrc, opts }) => {
        const h = eval(helperSrc);
        h.dismissBenignModals();
        const ctx = h.buildIdentityMaps();
        if (!ctx.col || !ctx.col.Chat || !ctx.col.Msg) {
          return { ok: false, err: "WAWebCollections unavailable in WhatsApp Web tab." };
        }

        const chatLookup = new Map();
        for (const c of ctx.col.Chat.getModelsArray()) {
          chatLookup.set(ctx.widToStr(c.id), c);
        }

        const seenIds = new Set();
        const rawMatches = [];

        if (ctx.ftsMod && ctx.ftsMod.ftsClient && typeof ctx.ftsMod.ftsClient.search === "function") {
          try {
            const ftsRes = await ctx.ftsMod.ftsClient.search(opts.query, {
              page: 1,
              pageSize: Math.max(opts.limit * 4, 100),
            });
            if (ftsRes && Array.isArray(ftsRes.messages)) {
              for (const m of ftsRes.messages) {
                const key = m && m.id ? ctx.widToStr(m.id) : "";
                if (key && !seenIds.has(key)) {
                  seenIds.add(key);
                  rawMatches.push(m);
                }
              }
            }
          } catch {}
        }

        // Also scan loaded in-memory messages so brand-new unindexed arrivals match immediately
        const qLower = opts.query.toLowerCase();
        for (const m of ctx.col.Msg.getModelsArray()) {
          const key = m && m.id ? ctx.widToStr(m.id) : "";
          if (!key || seenIds.has(key)) continue;
          const rawBody = m.type === "chat" ? (m.body || "") : "";
          const body = `${rawBody}\n${m.caption || ""}\n${m.filename || ""}`.toLowerCase();
          if (body.includes(qLower)) {
            seenIds.add(key);
            rawMatches.push(m);
          }
        }

        const chatAliases = opts.chat ? ctx.parseTargetAliases(opts.chat) : null;
        const fromAliases = opts.from ? ctx.parseTargetAliases(opts.from) : null;
        const results = [];

        for (const m of rawMatches) {
          const fm = ctx.formatMessage(m, chatLookup);
          if (!fm.MsgID) continue;
          if (chatAliases && !chatAliases.has(fm.ChatJID)) {
            const rawRemote = m && m.id ? ctx.widToStr(m.id.remote) : "";
            if (!chatAliases.has(rawRemote)) continue;
          }
          if (fromAliases && !fromAliases.has(fm.SenderJID)) continue;
          if (opts.afterSec !== null && fm._ts < opts.afterSec) continue;
          if (opts.beforeSec !== null && fm._ts > opts.beforeSec) continue;
          if (opts.hasMedia && !fm.MediaType) continue;
          if (opts.starred && !fm.Starred) continue;
          if (opts.forwarded && !fm.IsForwarded) continue;
          if (opts.type) {
            const want = opts.type.toLowerCase();
            if (want === "text" && fm.MediaType) continue;
            if (want !== "text" && fm.MediaType !== want) continue;
          }
          results.push(fm);
        }

        results.sort((a, b) => b._ts - a._ts);
        return { ok: true, messages: results.slice(0, opts.limit).map(ctx.stripPrivateTs) };
      },
      {
        helperSrc: PAGE_HELPER_SRC,
        opts: {
          query: cleanQuery,
          limit,
          chat: flags.chat ? String(flags.chat) : null,
          from: flags.from ? String(flags.from) : null,
          afterSec,
          beforeSec,
          hasMedia: Boolean(flags["has-media"]),
          starred: Boolean(flags.starred),
          forwarded: Boolean(flags.forwarded),
          type: flags.type ? String(flags.type) : null,
        },
      }
    );

    if (!res.ok) emitError(res.err || "Failed to search messages", 69);
    emitJson({ success: true, data: { fts: true, messages: res.messages }, error: null });
  });
}

async function cmdMessagesContext(flags) {
  const chatTarget = flags.chat ? String(flags.chat) : "";
  const msgId = flags.id ? String(flags.id) : "";
  if (!chatTarget || !msgId) {
    emitError("Usage: messages context --chat <JID> --id <MSG_ID> [--before 5] [--after 5]", 2);
  }
  const beforeCount = Math.min(Math.max(parseInt(flags.before || "5", 10) || 5, 0), 100);
  const afterCount = Math.min(Math.max(parseInt(flags.after || "5", 10) || 5, 0), 100);

  return withWhatsAppPage(async (page) => {
    const res = await page.evaluate(
      async ({ helperSrc, opts }) => {
        const h = eval(helperSrc);
        h.dismissBenignModals();
        const ctx = h.buildIdentityMaps();
        if (!ctx.col || !ctx.col.Chat) {
          return { ok: false, err: "WAWebCollections unavailable in WhatsApp Web tab." };
        }
        const targetChat = ctx.col.Chat.getModelsArray().find((c) => ctx.matchesChat(c, opts.chat));
        if (!targetChat) {
          return { ok: false, err: `Chat not found: ${opts.chat}` };
        }
        const chatLookup = new Map([[ctx.widToStr(targetChat.id), targetChat]]);

        const findIdx = () => {
          const arr = targetChat.msgs ? targetChat.msgs.getModelsArray() : [];
          return arr.findIndex((m) => {
            const idObj = m && m.id ? m.id : {};
            return String(idObj.id || "") === opts.msgId || ctx.widToStr(idObj) === opts.msgId;
          });
        };

        let idx = findIdx();
        if (idx === -1 && ctx.loadMod && typeof ctx.loadMod.loadEarlierMsgs === "function") {
          for (let i = 0; i < 6 && idx === -1 && !targetChat.noEarlierMsgs; i += 1) {
            try {
              const loaded = await ctx.loadMod.loadEarlierMsgs(targetChat);
              if (!loaded || (Array.isArray(loaded) && loaded.length === 0)) break;
            } catch {
              break;
            }
            idx = findIdx();
          }
        }
        if (idx === -1) {
          return { ok: false, err: `Message ${opts.msgId} not found in synced history for ${opts.chat}` };
        }
        const arr = targetChat.msgs.getModelsArray();
        const start = Math.max(0, idx - opts.beforeCount);
        const end = Math.min(arr.length, idx + opts.afterCount + 1);
        const slice = arr
          .slice(start, end)
          .map((m) => ctx.stripPrivateTs(ctx.formatMessage(m, chatLookup)));
        return { ok: true, context: slice };
      },
      {
        helperSrc: PAGE_HELPER_SRC,
        opts: { chat: chatTarget, msgId, beforeCount, afterCount },
      }
    );

    if (!res.ok) emitError(res.err || "Failed to load message context", 66);
    emitJson({ success: true, data: res.context, error: null });
  });
}

async function cmdMessagesExport(flags) {
  const limit = Math.min(Math.max(parseInt(flags.limit || "100", 10) || 100, 1), 1000);
  const outPath = flags.output ? String(flags.output) : "";
  return withWhatsAppPage(async (page) => {
    const res = await page.evaluate(
      ({ helperSrc, lim }) => {
        const h = eval(helperSrc);
        const ctx = h.buildIdentityMaps();
        if (!ctx.col || !ctx.col.Msg || !ctx.col.Chat) {
          return { ok: false, err: "WAWebCollections unavailable." };
        }
        const chatLookup = new Map();
        for (const c of ctx.col.Chat.getModelsArray()) {
          chatLookup.set(ctx.widToStr(c.id), c);
        }
        const msgs = ctx.col.Msg.getModelsArray()
          .filter((m) => m && m.id && m.type !== "Ciphertext")
          .map((m) => ctx.formatMessage(m, chatLookup))
          .sort((a, b) => b._ts - a._ts)
          .slice(0, lim)
          .map(ctx.stripPrivateTs);
        return { ok: true, messages: msgs };
      },
      { helperSrc: PAGE_HELPER_SRC, lim: limit }
    );
    if (!res.ok) emitError(res.err || "Export failed", 69);
    const payload = { success: true, data: { messages: res.messages }, error: null };
    if (outPath) {
      fs.writeFileSync(outPath, `${JSON.stringify(payload, null, 2)}\n`, { mode: 0o600 });
    }
    emitJson(payload);
  });
}

async function cmdSend(flags) {
  if (!flags.approved || !flags.to) {
    emitError(
      "Usage: channel-gpu-whatsapp send --approved --to <JID_OR_E164_OR_self> < message.txt",
      2
    );
  }
  if (process.stdin.isTTY) {
    emitError("Refusing interactive TTY stdin; pipe message body from a private file or stdin.", 2);
  }
  const rawBody = fs.readFileSync(0, "utf8");
  if (rawBody.includes("\0")) {
    emitError("Message text must not contain NUL bytes.", 64);
  }
  const text = rawBody.replace(/\r\n/g, "\n").replace(/\n+$/, "");
  if (!text.trim()) {
    emitError("Message text must be non-empty.", 64);
  }

  const recipient = String(flags.to).trim();
  const validRecipient =
    /^(self|me)$/i.test(recipient) ||
    /^\+[1-9]\d{6,14}$/.test(recipient) ||
    /^[1-9]\d{6,14}@(s\.whatsapp\.net|c\.us)$/.test(recipient) ||
    /^\d+@lid$/.test(recipient) ||
    /^\d[\d-]*@g\.us$/.test(recipient);
  if (!validRecipient) {
    emitError(
      "Use an exact E.164 phone number (+1...), exact WhatsApp JID (@s.whatsapp.net / @lid / @g.us), or `self`.",
      2
    );
  }

  return withWhatsAppPage(async (page) => {
    const prep = await page.evaluate(
      async ({ helperSrc, target }) => {
        const h = eval(helperSrc);
        h.dismissBenignModals();
        const ctx = h.buildIdentityMaps();
        const hasQr = Boolean(
          document.querySelector('canvas[aria-label*="Scan" i], [data-testid="qrcode"]')
        );
        const sockState =
          ctx.sockMod && ctx.sockMod.Socket && ctx.sockMod.Socket.state
            ? String(ctx.sockMod.Socket.state)
            : "UNKNOWN";
        if (hasQr || sockState !== "CONNECTED") {
          return {
            ok: false,
            code: 69,
            err: `WhatsApp Web is not ready to send (hasQr=${hasQr}, socket=${sockState}). No send attempted.`,
          };
        }
        if (!ctx.col || !ctx.col.Chat || !ctx.cmdMod || !ctx.cmdMod.Cmd) {
          return { ok: false, code: 69, err: "WAWebCollections / WAWebCmd unavailable. No send attempted." };
        }
        const matches = ctx.col.Chat.getModelsArray().filter((c) => ctx.matchesChat(c, target));
        if (matches.length !== 1) {
          return {
            ok: false,
            code: 66,
            err:
              matches.length === 0
                ? `No synced chat matched ${target}. No send attempted.`
                : `Ambiguous chat match (${matches.length}) for ${target}. No send attempted.`,
          };
        }
        const chat = matches[0];
        const expectedRawId = ctx.widToStr(chat.id);
        const canonicalJid = ctx.canonicalChatJid(chat);
        const priorIds = (chat.msgs ? chat.msgs.getModelsArray() : [])
          .slice(-25)
          .map((m) => (m && m.id ? String(m.id.id || "") : ""))
          .filter(Boolean);

        // Open exact target chat via official WAWebCmd
        try {
          await ctx.cmdMod.Cmd.openChatBottom({ chat });
        } catch {
          await ctx.cmdMod.Cmd.openChatBottom(chat);
        }

        return { ok: true, expectedRawId, canonicalJid, priorIds };
      },
      { helperSrc: PAGE_HELPER_SRC, target: recipient }
    );

    if (!prep.ok) {
      emitError(prep.err, prep.code || 69);
    }

    const composerSelector = '#main footer [contenteditable="true"]';
    await page.waitForSelector(composerSelector, { state: "visible", timeout: 10000 });

    // Strict active-chat invariant before typing a single character
    const activeVerified = await page.evaluate(
      ({ helperSrc, expectedRawId }) => {
        const h = eval(helperSrc);
        const ctx = h.buildIdentityMaps();
        const active =
          ctx.col && ctx.col.Chat && typeof ctx.col.Chat.getActive === "function"
            ? ctx.col.Chat.getActive()
            : ctx.col.Chat.getModelsArray().find((c) => Boolean(c.active));
        const activeRaw = active ? ctx.widToStr(active.id) : "";
        const composer = document.querySelector('#main footer [contenteditable="true"]');
        const existingDraft = composer ? (composer.textContent || "").trim() : "";
        return {
          matches: activeRaw === expectedRawId,
          activeRaw,
          hasExistingDraft: existingDraft.length > 0,
        };
      },
      { helperSrc: PAGE_HELPER_SRC, expectedRawId: prep.expectedRawId }
    );

    if (!activeVerified.matches) {
      emitError(
        `Active chat mismatch (${activeVerified.activeRaw} !== ${prep.expectedRawId}). Aborted before typing.`,
        78
      );
    }
    if (activeVerified.hasExistingDraft) {
      emitError(
        "Target chat composer already has an unsent draft in the browser window. Clear or inspect it first; no send attempted.",
        78
      );
    }

    const composer = page.locator(composerSelector).first();
    await composer.click();
    const lines = text.split("\n");
    for (let i = 0; i < lines.length; i += 1) {
      if (lines[i].length > 0) {
        await page.keyboard.insertText(lines[i]);
      }
      if (i + 1 < lines.length) {
        await page.keyboard.press("Shift+Enter");
      }
    }

    const sendBtn = page
      .locator('#main footer button[aria-label="Send"], #main footer [data-testid="compose-btn-send"]')
      .first();
    if (await sendBtn.isVisible().catch(() => false)) {
      await sendBtn.click();
    } else {
      await page.keyboard.press("Enter");
    }

    // Poll up to 15s for outgoing message creation and server ack >= 1
    const deadline = Date.now() + 15000;
    let delivery = null;
    while (Date.now() < deadline) {
      delivery = await page.evaluate(
        ({ helperSrc, expectedRawId, priorIds }) => {
          const h = eval(helperSrc);
          const ctx = h.buildIdentityMaps();
          const chat = ctx.col.Chat.get(expectedRawId);
          if (!chat || !chat.msgs) return null;
          const priorSet = new Set(priorIds);
          const recent = chat.msgs.getModelsArray().slice(-15);
          for (let i = recent.length - 1; i >= 0; i -= 1) {
            const m = recent[i];
            const idObj = m && m.id ? m.id : {};
            const mid = String(idObj.id || "");
            if (mid && Boolean(idObj.fromMe) && !priorSet.has(mid)) {
              const ack = Number(m.ack ?? 0);
              const ts = Number(m.t || 0);
              return {
                msg_id: mid,
                ack,
                timestamp: ts > 0 ? new Date(ts * 1000).toISOString().replace(/\.000Z$/, "Z") : "",
              };
            }
          }
          return null;
        },
        {
          helperSrc: PAGE_HELPER_SRC,
          expectedRawId: prep.expectedRawId,
          priorIds: prep.priorIds,
        }
      );
      if (delivery && delivery.ack >= 1) break;
      await page.waitForTimeout(400);
    }

    if (!delivery) {
      emitError(
        "Send outcome unknown (no outgoing message observed in chat model within 15s). Inspect the conversation before retrying.",
        75
      );
    }

    emitJson({
      success: true,
      data: {
        recipient_jid: prep.canonicalJid,
        msg_id: delivery.msg_id,
        ack: delivery.ack,
        ack_state:
          delivery.ack >= 3
            ? "read"
            : delivery.ack === 2
              ? "delivered"
              : delivery.ack === 1
                ? "server_ack"
                : "pending_clock",
        timestamp: delivery.timestamp,
      },
      error: null,
    });
  });
}

async function main() {
  const { positional, flags } = parseFlags(process.argv.slice(2));
  const cmd = positional[0] || "health";
  const sub = positional[1] || "";

  try {
    if (cmd === "health" || cmd === "status" || (cmd === "auth" && sub === "status")) {
      await cmdAuthStatus(flags);
    } else if (cmd === "maintain" || cmd === "doctor") {
      await cmdMaintain(flags);
    } else if (cmd === "chats" && (!sub || sub === "list")) {
      await cmdChatsList(flags);
    } else if (cmd === "messages" && sub === "list") {
      await cmdMessagesList(flags);
    } else if (cmd === "messages" && sub === "search") {
      const q = positional.slice(2).join(" ") || flags.query || "";
      await cmdMessagesSearch(q, flags);
    } else if (cmd === "search") {
      const q = positional.slice(1).join(" ") || flags.query || "";
      await cmdMessagesSearch(q, flags);
    } else if (cmd === "messages" && sub === "context") {
      await cmdMessagesContext(flags);
    } else if (cmd === "messages" && sub === "export") {
      await cmdMessagesExport(flags);
    } else if (cmd === "send") {
      await cmdSend(flags);
    } else {
      emitError(
        `Unsupported subcommand: ${positional.join(" ") || "(empty)"}`,
        2
      );
    }
  } catch (err) {
    if (err instanceof CliExit) {
      await writeStdoutAndExit(err.payload, err.exitCode);
    }
    await writeStdoutAndExit(
      {
        success: false,
        data: null,
        error: err && err.message ? err.message : String(err),
      },
      1
    );
  }
}

main();
