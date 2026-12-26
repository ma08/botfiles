#!/usr/bin/env node
"use strict";

/**
 * Read-only loopback CDP adapter for X/Twitter on research-gpu-01 (127.0.0.1:9226).
 *
 * Implements the BIRDCLAW_BIRD_COMMAND read-only CLI contract (`whoami`, `read`,
 * `thread`, `search`, `bookmarks`, `likes`, `home`, `mentions`, `followers`,
 * `following`, `profiles`) plus `health`, `open-login`, and `--as-xurl-json`.
 *
 * Safety & Anti-Bot Rules:
 * - Strict single-flight lock (`x-web.lock`) prevents concurrent tab collisions.
 * - Never reads, logs, or outputs cookie values or credentials.
 * - Hard fail-stop (`exit 78`) if an unauthenticated login wall, CAPTCHA, or
 *   anti-bot challenge appears; never attempts to solve, click through, or bypass.
 * - Strictly read-only: zero write/social actions implemented.
 */

const fs = require("fs");
const os = require("os");
const path = require("path");

const rootDir =
  process.env.ZONE_CHANNEL_ROOT ||
  path.join(os.homedir(), "pro/lab/zone-channel-ingest");
const pwModuleRoot =
  process.env.ZONE_GPU_X_NODE_MODULES ||
  path.join(rootDir, "tools/playwright-cli/0.1.24/node_modules");

let chromium;
try {
  ({ chromium } = require(path.join(pwModuleRoot, "playwright-core")));
} catch (_err) {
  ({ chromium } = require("playwright-core"));
}

const endpoint = process.env.ZONE_GPU_X_CDP || "http://127.0.0.1:9226";
const lockPath = path.join(rootDir, "x-web.lock");

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function parseArgs(argv) {
  const positional = [];
  const flags = {};
  const boolFlags = new Set([
    "json",
    "json-full",
    "all",
    "all-pages",
    "following",
    "as-xurl-json",
    "help",
  ]);
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "-n" && i + 1 < argv.length) {
      flags.n = Number(argv[i + 1]);
      i += 1;
      continue;
    }
    if (!arg.startsWith("--")) {
      positional.push(arg);
      continue;
    }
    const eq = arg.indexOf("=");
    if (eq !== -1) {
      flags[arg.slice(2, eq)] = arg.slice(eq + 1);
      continue;
    }
    const key = arg.slice(2);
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

function extractTweetId(raw) {
  const s = String(raw || "").trim();
  if (/^\d{1,20}$/.test(s)) return s;
  const m = s.match(/status\/(\d{1,20})/);
  if (m && m[1]) return m[1];
  throw new Error(`Invalid tweet ID or URL: ${raw}`);
}

async function withSingleFlightLock(fn, timeoutMs = 45000) {
  fs.mkdirSync(rootDir, { recursive: true, mode: 0o700 });
  const deadline = Date.now() + timeoutMs;
  let fd = null;
  while (Date.now() < deadline) {
    try {
      fd = fs.openSync(lockPath, "wx", 0o600);
      fs.writeSync(fd, `${process.pid}\n`);
      break;
    } catch (err) {
      if (err && err.code === "EEXIST") {
        try {
          const holderPid = Number(fs.readFileSync(lockPath, "utf8").trim());
          if (holderPid > 0) {
            try {
              process.kill(holderPid, 0);
            } catch (killErr) {
              if (killErr && killErr.code === "ESRCH") {
                fs.unlinkSync(lockPath);
                continue;
              }
            }
          }
        } catch (_ignore) {}
        await sleep(250);
        continue;
      }
      throw err;
    }
  }
  if (fd === null) {
    throw new Error(`Timed out waiting for X browser lock: ${lockPath}`);
  }
  try {
    return await fn();
  } finally {
    try {
      fs.closeSync(fd);
    } catch (_e) {}
    try {
      fs.unlinkSync(lockPath);
    } catch (_e) {}
  }
}

function getObj(v) {
  return v && typeof v === "object" && !Array.isArray(v) ? v : null;
}

function extractUserFromGraphql(userResult) {
  let node = getObj(userResult);
  if (!node) return null;
  if (node.__typename === "UserResults" && getObj(node.result)) {
    node = getObj(node.result);
  }
  if (!node) return null;
  if (node.__typename === "UserUnavailable") return null;

  const restId = String(node.rest_id || node.id_str || "").trim();
  const core = getObj(node.core) || {};
  const legacy = getObj(node.legacy) || {};
  const avatar = getObj(node.avatar) || {};
  const locationObj = getObj(node.location) || {};

  const username = String(
    core.screen_name || legacy.screen_name || ""
  ).trim();
  if (!/^\d+$/.test(restId) || !username) return null;

  const name = String(core.name || legacy.name || username).trim();
  const profileImageUrl = String(
    avatar.image_url || legacy.profile_image_url_https || ""
  ).trim();
  const createdAtRaw = core.created_at || legacy.created_at;
  let createdAt;
  if (typeof createdAtRaw === "string" && createdAtRaw) {
    const ms = Date.parse(createdAtRaw);
    if (Number.isFinite(ms)) createdAt = new Date(ms).toISOString();
  }

  return {
    id: restId,
    username,
    name,
    description:
      typeof legacy.description === "string" ? legacy.description : "",
    location:
      typeof locationObj.location === "string"
        ? locationObj.location
        : typeof legacy.location === "string"
          ? legacy.location
          : undefined,
    verified: Boolean(node.is_blue_verified || legacy.verified),
    profileImageUrl: profileImageUrl || undefined,
    createdAt,
    followersCount: Number(legacy.followers_count ?? 0),
    followingCount: Number(legacy.friends_count ?? 0),
    tweetCount: Number(legacy.statuses_count ?? 0),
    listedCount: Number(legacy.listed_count ?? 0),
  };
}

function extractTweetFromGraphql(rawNode, depth = 0) {
  if (depth > 3) return null;
  let node = getObj(rawNode);
  if (!node) return null;
  if (node.tweet && getObj(node.tweet)) {
    node = getObj(node.tweet);
  }
  if (!node) return null;
  if (
    node.__typename === "TweetTombstone" ||
    node.__typename === "TweetUnavailable"
  ) {
    return null;
  }

  const legacy = getObj(node.legacy);
  const restId = String(node.rest_id || legacy?.id_str || "").trim();
  if (!/^\d{1,20}$/.test(restId) || !legacy) return null;
  if (typeof legacy.full_text !== "string") return null;

  const userRes =
    node.core?.user_results?.result ||
    node.core?.user_result?.result ||
    node.author_results?.result;
  const user = extractUserFromGraphql(userRes);
  const authorId = String(user?.id || legacy.user_id_str || "").trim();

  // Prefer full long-form Note Tweet text when present
  const noteText =
    node.note_tweet?.note_tweet_results?.result?.text ||
    node.note_tweet?.note_tweet_results?.result?.richtext?.text;
  const text =
    typeof noteText === "string" && noteText.length > 0
      ? noteText
      : legacy.full_text;

  const ms = Date.parse(legacy.created_at || "");
  const createdAt = Number.isFinite(ms)
    ? new Date(ms).toISOString()
    : new Date().toISOString();

  let quotedTweet = null;
  const quotedRaw = node.quoted_status_result?.result;
  if (quotedRaw) {
    quotedTweet = extractTweetFromGraphql(quotedRaw, depth + 1);
  }

  let retweetedTweet = null;
  const retweetedRaw = legacy.retweeted_status_result?.result;
  if (retweetedRaw) {
    retweetedTweet = extractTweetFromGraphql(retweetedRaw, depth + 1);
  }

  const mediaList = [];
  const extMedia =
    legacy.extended_entities?.media || legacy.entities?.media || [];
  if (Array.isArray(extMedia)) {
    for (const m of extMedia) {
      if (m && typeof m === "object") {
        const mediaUrl = m.media_url_https || m.expanded_url || m.url;
        if (typeof mediaUrl === "string" && mediaUrl) {
          mediaList.push({
            type: String(m.type || "photo"),
            url: mediaUrl,
          });
        }
      }
    }
  }

  const expandedUrls = [];
  if (Array.isArray(legacy.entities?.urls)) {
    for (const u of legacy.entities.urls) {
      if (u && typeof u.expanded_url === "string" && u.expanded_url) {
        expandedUrls.push({
          url: String(u.url || u.expanded_url),
          expanded_url: u.expanded_url,
          display_url: String(u.display_url || u.expanded_url),
        });
      }
    }
  }

  return {
    id: restId,
    text,
    noteText: typeof noteText === "string" && noteText ? noteText : undefined,
    createdAt,
    conversationId: String(legacy.conversation_id_str || restId),
    authorId: /^\d+$/.test(authorId) ? authorId : undefined,
    author: user
      ? {
          id: user.id,
          username: user.username,
          name: user.name,
          profileImageUrl: user.profileImageUrl,
          followersCount: user.followersCount,
          followingCount: user.followingCount,
          tweetCount: user.tweetCount,
          listedCount: user.listedCount,
          description: user.description,
        }
      : undefined,
    inReplyToStatusId:
      typeof legacy.in_reply_to_status_id_str === "string" &&
      /^\d{1,20}$/.test(legacy.in_reply_to_status_id_str)
        ? legacy.in_reply_to_status_id_str
        : undefined,
    quotedStatusId:
      quotedTweet?.id ||
      (typeof legacy.quoted_status_id_str === "string" &&
      /^\d{1,20}$/.test(legacy.quoted_status_id_str)
        ? legacy.quoted_status_id_str
        : undefined),
    quotedTweet: quotedTweet || undefined,
    retweetedStatusId: retweetedTweet?.id || undefined,
    retweetedTweet: retweetedTweet || undefined,
    replyCount: Number(legacy.reply_count ?? 0),
    retweetCount: Number(legacy.retweet_count ?? 0),
    likeCount: Number(legacy.favorite_count ?? 0),
    quoteCount: Number(legacy.quote_count ?? 0),
    bookmarkCount: Number(legacy.bookmark_count ?? 0),
    media: mediaList.length > 0 ? mediaList : undefined,
    expandedUrls: expandedUrls.length > 0 ? expandedUrls : undefined,
  };
}

function harvestGraphqlPayload(json, tweetMap, userMap, cursorRef, mode) {
  const stack = [json];
  const seen = new Set();
  while (stack.length > 0) {
    const cur = stack.pop();
    const obj = getObj(cur);
    if (!obj) {
      if (Array.isArray(cur)) {
        for (let i = cur.length - 1; i >= 0; i -= 1) stack.push(cur[i]);
      }
      continue;
    }
    if (seen.has(obj)) continue;
    seen.add(obj);

    // Bottom cursor detection
    if (
      (typeof obj.entryId === "string" &&
        obj.entryId.startsWith("cursor-bottom")) ||
      obj.cursorType === "Bottom"
    ) {
      const val = obj.value || obj.content?.value;
      if (typeof val === "string" && val.length > 0) {
        cursorRef.bottom = val;
      }
    }

    // Timeline user item (for followers / following / profiles)
    if (
      mode === "users" &&
      (obj.__typename === "TimelineUser" || obj.itemType === "TimelineUser") &&
      obj.user_results?.result
    ) {
      const u = extractUserFromGraphql(obj.user_results.result);
      if (u && !userMap.has(u.id)) {
        userMap.set(u.id, u);
      }
    } else if (mode === "profiles" && obj.__typename === "User" && obj.rest_id) {
      const u = extractUserFromGraphql(obj);
      if (u && !userMap.has(u.id)) {
        userMap.set(u.id, u);
      }
    }

    // Tweet extraction
    if (
      mode === "tweets" &&
      (obj.__typename === "Tweet" ||
        obj.__typename === "TweetWithVisibilityResults" ||
        (obj.rest_id && obj.legacy && typeof obj.legacy.full_text === "string"))
    ) {
      const t = extractTweetFromGraphql(obj);
      if (t && !tweetMap.has(t.id)) {
        tweetMap.set(t.id, t);
      }
      if (t?.author?.id && !userMap.has(t.author.id)) {
        userMap.set(t.author.id, t.author);
      }
      continue;
    }

    for (const val of Object.values(obj)) {
      if (val && typeof val === "object") stack.push(val);
    }
  }
}

function toXurlTweetsResponse(tweets) {
  const users = new Map();
  const includedTweets = new Map();

  function addAuthor(a) {
    if (!a || !/^\d+$/.test(String(a.id || "")) || !a.username) return;
    if (!users.has(a.id)) {
      users.set(a.id, {
        id: String(a.id),
        username: String(a.username).replace(/^@/, ""),
        name: String(a.name || a.username),
        ...(typeof a.description === "string"
          ? { description: a.description }
          : {}),
        ...(a.profileImageUrl ? { profile_image_url: a.profileImageUrl } : {}),
        public_metrics: {
          followers_count: Math.max(0, Math.trunc(Number(a.followersCount ?? 0))),
          following_count: Math.max(0, Math.trunc(Number(a.followingCount ?? 0))),
          tweet_count: Math.max(0, Math.trunc(Number(a.tweetCount ?? 0))),
          listed_count: Math.max(0, Math.trunc(Number(a.listedCount ?? 0))),
        },
      });
    }
  }

  function convertTweet(t, includeSub = true) {
    addAuthor(t.author);
    const refs = [];
    if (t.inReplyToStatusId && /^\d{1,20}$/.test(t.inReplyToStatusId)) {
      refs.push({ type: "replied_to", id: t.inReplyToStatusId });
    }
    if (t.quotedStatusId && /^\d{1,20}$/.test(t.quotedStatusId)) {
      refs.push({ type: "quoted", id: t.quotedStatusId });
      if (includeSub && t.quotedTweet && t.quotedTweet.id !== t.id) {
        includedTweets.set(t.quotedTweet.id, convertTweet(t.quotedTweet, false));
      }
    }
    if (t.retweetedStatusId && /^\d{1,20}$/.test(t.retweetedStatusId)) {
      refs.push({ type: "retweeted", id: t.retweetedStatusId });
      if (includeSub && t.retweetedTweet && t.retweetedTweet.id !== t.id) {
        includedTweets.set(
          t.retweetedTweet.id,
          convertTweet(t.retweetedTweet, false)
        );
      }
    }

    const entities = {};
    if (Array.isArray(t.expandedUrls) && t.expandedUrls.length > 0) {
      entities.urls = t.expandedUrls;
    }

    const rec = {
      id: String(t.id),
      ...(t.authorId && /^\d+$/.test(t.authorId)
        ? { author_id: String(t.authorId) }
        : {}),
      text: String(t.text || ""),
      ...(t.noteText ? { note_tweet: { text: t.noteText } } : {}),
      created_at: t.createdAt,
      conversation_id: String(t.conversationId || t.id),
      ...(Object.keys(entities).length > 0 ? { entities } : {}),
      ...(refs.length > 0 ? { referenced_tweets: refs } : {}),
      public_metrics: {
        reply_count: Math.max(0, Math.trunc(Number(t.replyCount ?? 0))),
        retweet_count: Math.max(0, Math.trunc(Number(t.retweetCount ?? 0))),
        like_count: Math.max(0, Math.trunc(Number(t.likeCount ?? 0))),
        quote_count: Math.max(0, Math.trunc(Number(t.quoteCount ?? 0))),
        bookmark_count: Math.max(0, Math.trunc(Number(t.bookmarkCount ?? 0))),
      },
    };
    return rec;
  }

  const data = tweets.map((t) => convertTweet(t, true));
  for (const d of data) {
    includedTweets.delete(d.id);
  }
  return {
    data,
    includes: {
      users: Array.from(users.values()),
      ...(includedTweets.size > 0
        ? { tweets: Array.from(includedTweets.values()) }
        : {}),
    },
  };
}

async function inspectAuthAndGate(context, page) {
  // Check cookie NAMES only (zero cookie values logged or returned!)
  const cookies = await context.cookies(["https://x.com", "https://twitter.com"]);
  const cookieNames = new Set(cookies.map((c) => c.name));
  const hasAuthCookies =
    cookieNames.has("auth_token") && cookieNames.has("ct0");
  let twidNumeric = null;
  const twidCookie = cookies.find((c) => c.name === "twid");
  if (twidCookie && typeof twidCookie.value === "string") {
    const decoded = decodeURIComponent(twidCookie.value);
    const m = decoded.match(/u=(\d+)/);
    if (m && m[1]) twidNumeric = m[1];
  }

  const url = page.url();
  const gateCheck = await page
    .evaluate(() => {
      const u = location.href;
      const loginFlow =
        u.includes("/i/flow/login") ||
        u.endsWith("/login") ||
        u.includes("/account/access");
      const challengeFrame = Boolean(
        document.querySelector(
          'iframe[src*="arkose"], iframe[src*="turnstile"], iframe[src*="recaptcha"], iframe[src*="hcaptcha"]'
        )
      );
      const bodyText = (document.body?.innerText || "").slice(0, 2000);
      const challengeText =
        /verify you are human|authenticate your account|suspicious login prevented/i.test(
          bodyText
        );
      const profileLink = document.querySelector(
        'a[data-testid="AppTabBar_Profile_Link"]'
      );
      let handle = null;
      if (profileLink) {
        const href = profileLink.getAttribute("href") || "";
        const m = href.match(/^\/([A-Za-z0-9_]{1,15})$/);
        if (m && m[1]) handle = m[1];
      }
      const switcher = document.querySelector(
        '[data-testid="SideNav_AccountSwitcher_Button"]'
      );
      let displayName = null;
      if (switcher) {
        const lines = (switcher.innerText || "")
          .split(/\r?\n/)
          .map((s) => s.trim())
          .filter(Boolean);
        for (const line of lines) {
          if (line.startsWith("@") && !handle) {
            handle = line.slice(1).replace(/[^A-Za-z0-9_]/g, "");
          } else if (!line.startsWith("@") && !displayName) {
            displayName = line;
          }
        }
      }
      return {
        loginFlow,
        challengeFrame,
        challengeText,
        handle,
        displayName,
      };
    })
    .catch(() => ({
      loginFlow: url.includes("/i/flow/login"),
      challengeFrame: false,
      challengeText: false,
      handle: null,
      displayName: null,
    }));

  const challengeDetected = Boolean(
    gateCheck.challengeFrame ||
      gateCheck.challengeText ||
      url.includes("/account/access")
  );
  const authenticated = Boolean(
    hasAuthCookies && !gateCheck.loginFlow && !challengeDetected
  );

  return {
    endpoint,
    url,
    authenticated,
    hasAuthCookies,
    loginRequired: !hasAuthCookies || gateCheck.loginFlow,
    challengeDetected,
    handle: gateCheck.handle,
    displayName: gateCheck.displayName,
    userId: twidNumeric,
  };
}

function failGate(status) {
  const reason = status.challengeDetected
    ? "anti_bot_or_account_challenge_detected"
    : "x_browser_not_signed_in";
  process.stderr.write(
    `${JSON.stringify({
      error: "needs_human_login_or_challenge",
      reason,
      url: status.url,
      action:
        "Open GPU Desktop (:15) and complete X sign-in or challenge manually in the dedicated channel-gpu-x Chrome window. Never bypass CAPTCHAs.",
    })}\n`
  );
  process.exit(78);
}

async function extractDomFallbackTweets(page) {
  return page
    .evaluate(() => {
      const cards = Array.from(
        document.querySelectorAll('article[data-testid="tweet"]')
      );
      const out = [];
      for (const card of cards) {
        const timeEl = card.querySelector("time[datetime]");
        const linkEl = timeEl ? timeEl.closest('a[href*="/status/"]') : null;
        const anyStatusLink =
          linkEl || card.querySelector('a[href*="/status/"]');
        const href = anyStatusLink ? anyStatusLink.getAttribute("href") || "" : "";
        const m = href.match(/\/([A-Za-z0-9_]{1,15})\/status\/(\d{1,20})/);
        if (!m) continue;
        const username = m[1];
        const id = m[2];
        const textEl = card.querySelector('[data-testid="tweetText"]');
        const text = textEl ? textEl.innerText : "";
        const createdAt = timeEl
          ? timeEl.getAttribute("datetime")
          : new Date().toISOString();
        const userNameEl = card.querySelector('[data-testid="User-Name"]');
        let name = username;
        if (userNameEl) {
          const firstLine = (userNameEl.innerText || "")
            .split(/\r?\n/)
            .map((s) => s.trim())
            .find((s) => s && !s.startsWith("@"));
          if (firstLine) name = firstLine;
        }
        out.push({
          id,
          text,
          createdAt,
          conversationId: id,
          author: {
            username,
            name,
          },
          replyCount: 0,
          retweetCount: 0,
          likeCount: 0,
        });
      }
      return out;
    })
    .catch(() => []);
}

async function collectFromRoute(page, context, opts) {
  const {
    targetUrl,
    urlPattern,
    mode = "tweets",
    maxResults = 30,
    maxPages = 1,
    requireAuth = true,
  } = opts;

  const tweetMap = new Map();
  const userMap = new Map();
  const cursorRef = { bottom: null };
  let graphqlResponses = 0;

  const onResponse = async (res) => {
    try {
      const u = res.url();
      if (!u.includes("/i/api/graphql/")) return;
      if (urlPattern && !urlPattern.test(u)) return;
      if (res.status() !== 200) return;
      const ct = res.headers()["content-type"] || "";
      if (!ct.includes("json")) return;
      const body = await res.json();
      graphqlResponses += 1;
      harvestGraphqlPayload(body, tweetMap, userMap, cursorRef, mode);
    } catch (_ignore) {}
  };

  page.on("response", onResponse);
  try {
    await page.goto(targetUrl, {
      waitUntil: "domcontentloaded",
      timeout: 25000,
    });
    // Give initial GraphQL calls up to 4.5s to arrive
    const waitStart = Date.now();
    while (Date.now() - waitStart < 4500) {
      if (
        (mode === "tweets" && tweetMap.size > 0) ||
        (mode !== "tweets" && userMap.size > 0)
      ) {
        await sleep(600);
        break;
      }
      await sleep(250);
    }

    const status = await inspectAuthAndGate(context, page);
    if (status.challengeDetected || (requireAuth && !status.authenticated)) {
      failGate(status);
    }

    const pagesCap = Math.max(1, Math.min(Number(maxPages) || 1, 25));
    for (let p = 1; p < pagesCap; p += 1) {
      const currentSize = mode === "tweets" ? tweetMap.size : userMap.size;
      if (currentSize >= maxResults) break;
      if (!cursorRef.bottom) break;
      const prevCursor = cursorRef.bottom;
      const prevResponses = graphqlResponses;

      await page.evaluate(() => {
        window.scrollTo(0, document.body.scrollHeight);
      });

      const stepStart = Date.now();
      while (Date.now() - stepStart < 4000) {
        if (graphqlResponses > prevResponses) {
          await sleep(500);
          break;
        }
        await sleep(250);
      }
      // Gentle human-paced pause between scroll pages
      await sleep(900);

      const nextSize = mode === "tweets" ? tweetMap.size : userMap.size;
      if (nextSize === currentSize && cursorRef.bottom === prevCursor) {
        cursorRef.bottom = null;
        break;
      }
    }

    if (mode === "tweets" && tweetMap.size === 0) {
      const domTweets = await extractDomFallbackTweets(page);
      for (const dt of domTweets) {
        if (!tweetMap.has(dt.id)) tweetMap.set(dt.id, dt);
      }
    }

    return {
      tweets: Array.from(tweetMap.values()),
      users: Array.from(userMap.values()),
      nextCursor: cursorRef.bottom,
      status,
    };
  } finally {
    page.off("response", onResponse);
  }
}

async function main() {
  const { positional, flags } = parseArgs(process.argv.slice(2));
  const cmd = positional[0] || "health";

  if (flags.help || cmd === "help") {
    process.stdout.write(
      "Usage: channel-x-bird <health|open-login|whoami|read|thread|search|bookmarks|likes|home|mentions|followers|following|profiles> [args]\n"
    );
    return;
  }

  await withSingleFlightLock(async () => {
    let browser;
    try {
      browser = await chromium.connectOverCDP(endpoint, { timeout: 10000 });
    } catch (err) {
      process.stderr.write(
        `${JSON.stringify({
          error: "cdp_unreachable",
          endpoint,
          message: String(err?.message || err),
        })}\n`
      );
      process.exit(69);
    }

    try {
      const context = browser.contexts()[0];
      if (!context) {
        throw new Error("No browser context found on GPU X Chrome.");
      }
      let page =
        context.pages().find((p) => p.url().includes("x.com")) ||
        context.pages()[0];
      if (!page) {
        page = await context.newPage();
      }

      if (cmd === "open-login") {
        if (!page.url().includes("x.com")) {
          await page.goto("https://x.com/home", {
            waitUntil: "domcontentloaded",
            timeout: 25000,
          });
          await sleep(1500);
        }
        await page.bringToFront().catch(() => {});
        const st = await inspectAuthAndGate(context, page);
        process.stdout.write(`${JSON.stringify(st, null, 2)}\n`);
        return;
      }

      if (cmd === "health") {
        if (!page.url().includes("x.com")) {
          await page
            .goto("https://x.com/home", {
              waitUntil: "domcontentloaded",
              timeout: 20000,
            })
            .catch(() => {});
          await sleep(1200);
        }
        const st = await inspectAuthAndGate(context, page);
        process.stdout.write(`${JSON.stringify(st, null, 2)}\n`);
        return;
      }

      if (cmd === "whoami") {
        if (!page.url().includes("x.com") || page.url().includes("/status/")) {
          await page.goto("https://x.com/home", {
            waitUntil: "domcontentloaded",
            timeout: 25000,
          });
          await sleep(2000);
        }
        let st = await inspectAuthAndGate(context, page);
        if (!st.authenticated) {
          await page.goto("https://x.com/home", {
            waitUntil: "domcontentloaded",
            timeout: 25000,
          });
          await sleep(2200);
          st = await inspectAuthAndGate(context, page);
        }
        if (!st.authenticated) failGate(st);

        const handle =
          st.handle || process.env.ZONE_X_DEFAULT_HANDLE || "curious_queue";
        const display = st.displayName || handle;
        const lines = [`🙋 @${handle} (${display})`];
        if (st.userId) lines.push(`user_id: ${st.userId}`);
        process.stdout.write(`${lines.join("\n")}\n`);
        return;
      }

      const maxResults = Number(flags.n || flags.limit || 40);
      const maxPages =
        flags["max-pages"] !== undefined
          ? Number(flags["max-pages"])
          : flags.all || flags["all-pages"]
            ? 5
            : 1;

      if (cmd === "read") {
        const tweetId = extractTweetId(positional[1]);
        const res = await collectFromRoute(page, context, {
          targetUrl: `https://x.com/i/status/${tweetId}`,
          urlPattern: /TweetDetail|TweetResultByRestId/i,
          mode: "tweets",
          maxResults: 20,
          maxPages: 1,
          requireAuth: false,
        });
        const target =
          res.tweets.find((t) => t.id === tweetId) || res.tweets[0];
        if (!target) {
          throw new Error(`Tweet ${tweetId} not found in browser response`);
        }
        if (flags["as-xurl-json"]) {
          process.stdout.write(
            `${JSON.stringify(toXurlTweetsResponse([target]))}\n`
          );
        } else {
          process.stdout.write(`${JSON.stringify(target)}\n`);
        }
        return;
      }

      if (cmd === "thread") {
        const tweetId = extractTweetId(positional[1]);
        const res = await collectFromRoute(page, context, {
          targetUrl: `https://x.com/i/status/${tweetId}`,
          urlPattern: /TweetDetail|TweetResultByRestId/i,
          mode: "tweets",
          maxResults: Math.max(maxResults, 60),
          maxPages: Math.max(maxPages, 2),
          requireAuth: false,
        });
        if (res.tweets.length === 0) {
          throw new Error(`Thread ${tweetId} returned 0 tweets in browser`);
        }
        if (flags["as-xurl-json"]) {
          process.stdout.write(
            `${JSON.stringify(toXurlTweetsResponse(res.tweets))}\n`
          );
        } else {
          process.stdout.write(
            `${JSON.stringify({
              tweets: res.tweets,
              nextCursor: res.nextCursor || null,
            })}\n`
          );
        }
        return;
      }

      if (cmd === "search") {
        const query = String(positional[1] || "").trim();
        if (!query) throw new Error("search requires a query");
        const feedParam = flags.top ? "" : "&f=live";
        const res = await collectFromRoute(page, context, {
          targetUrl: `https://x.com/search?q=${encodeURIComponent(
            query
          )}&src=typed_query${feedParam}`,
          urlPattern: /SearchTimeline/i,
          mode: "tweets",
          maxResults,
          maxPages,
          requireAuth: true,
        });
        const sliced = res.tweets.slice(0, maxResults);
        if (flags["as-xurl-json"]) {
          process.stdout.write(
            `${JSON.stringify(toXurlTweetsResponse(sliced))}\n`
          );
        } else {
          process.stdout.write(
            `${JSON.stringify({
              tweets: sliced,
              nextCursor: null,
            })}\n`
          );
        }
        return;
      }

      if (cmd === "bookmarks") {
        const res = await collectFromRoute(page, context, {
          targetUrl: "https://x.com/i/bookmarks",
          urlPattern: /Bookmarks/i,
          mode: "tweets",
          maxResults,
          maxPages,
          requireAuth: true,
        });
        const sliced = res.tweets.slice(0, maxResults);
        if (flags["as-xurl-json"]) {
          process.stdout.write(
            `${JSON.stringify(toXurlTweetsResponse(sliced))}\n`
          );
        } else {
          process.stdout.write(
            `${JSON.stringify({
              tweets: sliced,
              nextCursor: res.nextCursor || null,
            })}\n`
          );
        }
        return;
      }

      if (cmd === "home") {
        const res = await collectFromRoute(page, context, {
          targetUrl: "https://x.com/home",
          urlPattern: /HomeLatestTimeline|HomeTimeline/i,
          mode: "tweets",
          maxResults,
          maxPages,
          requireAuth: true,
        });
        const sliced = res.tweets.slice(0, maxResults);
        process.stdout.write(
          `${JSON.stringify({
            tweets: sliced,
            nextCursor: res.nextCursor || null,
          })}\n`
        );
        return;
      }

      if (cmd === "mentions") {
        const res = await collectFromRoute(page, context, {
          targetUrl: "https://x.com/notifications/mentions",
          urlPattern: /NotificationsTimeline|Mentions/i,
          mode: "tweets",
          maxResults,
          maxPages,
          requireAuth: true,
        });
        const sliced = res.tweets.slice(0, maxResults);
        process.stdout.write(
          `${JSON.stringify({
            tweets: sliced,
            nextCursor: res.nextCursor || null,
          })}\n`
        );
        return;
      }

      if (cmd === "likes") {
        let st = await inspectAuthAndGate(context, page);
        if (!st.authenticated) {
          await page.goto("https://x.com/home", {
            waitUntil: "domcontentloaded",
            timeout: 25000,
          });
          await sleep(1800);
          st = await inspectAuthAndGate(context, page);
        }
        if (!st.authenticated) failGate(st);
        const handle = st.handle || "curious_queue";
        const res = await collectFromRoute(page, context, {
          targetUrl: `https://x.com/${handle}/likes`,
          urlPattern: /Likes/i,
          mode: "tweets",
          maxResults,
          maxPages,
          requireAuth: true,
        });
        process.stdout.write(
          `${JSON.stringify({
            tweets: res.tweets.slice(0, maxResults),
            nextCursor: res.nextCursor || null,
          })}\n`
        );
        return;
      }

      if (cmd === "followers" || cmd === "following") {
        let st = await inspectAuthAndGate(context, page);
        if (!st.authenticated || !st.handle) {
          await page.goto("https://x.com/home", {
            waitUntil: "domcontentloaded",
            timeout: 25000,
          });
          await sleep(2000);
          st = await inspectAuthAndGate(context, page);
        }
        if (!st.authenticated) failGate(st);
        const rawTarget = String(flags.user || st.handle || "curious_queue")
          .trim()
          .replace(/^@/, "");
        const handle = /^\d+$/.test(rawTarget)
          ? st.handle || "curious_queue"
          : rawTarget;
        const routeRegex =
          cmd === "followers" ? /Followers/i : /Following/i;
        const res = await collectFromRoute(page, context, {
          targetUrl: `https://x.com/${handle}/${cmd}`,
          urlPattern: routeRegex,
          mode: "users",
          maxResults,
          maxPages,
          requireAuth: true,
        });
        // Preserve non-null nextCursor whenever we stopped due to maxPages/maxResults cap
        // so Birdclaw marks partial scans as incomplete rather than generating false unfollows!
        const hitCap =
          res.users.length >= maxResults || Boolean(res.nextCursor);
        const nextCursor = hitCap
          ? res.nextCursor || "partial_browser_cap"
          : null;
        process.stdout.write(
          `${JSON.stringify({
            users: res.users.slice(0, maxResults),
            nextCursor,
          })}\n`
        );
        return;
      }

      if (cmd === "profiles") {
        const targets = positional
          .slice(1)
          .map((t) => String(t).trim().replace(/^@/, ""))
          .filter(Boolean);
        const found = [];
        for (const h of targets) {
          const res = await collectFromRoute(page, context, {
            targetUrl: `https://x.com/${h}`,
            urlPattern: /UserByScreenName|UserTweets/i,
            mode: "profiles",
            maxResults: 5,
            maxPages: 1,
            requireAuth: false,
          });
          const match =
            res.users.find(
              (u) => u.username.toLowerCase() === h.toLowerCase()
            ) || res.users[0];
          if (match) found.push(match);
        }
        process.stdout.write(`${JSON.stringify({ users: found })}\n`);
        return;
      }

      throw new Error(`Unsupported channel-x-bird command: ${cmd}`);
    } finally {
      await browser.close().catch(() => {});
    }
  });
}

main().catch((err) => {
  process.stderr.write(
    `${JSON.stringify({
      error: "channel_x_bird_error",
      message: String(err?.message || err),
    })}\n`
  );
  process.exit(1);
});
