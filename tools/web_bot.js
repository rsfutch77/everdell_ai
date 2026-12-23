/*
 * A simple bot that plays one seat of the forked web Everdell from inside that seat's browser tab.
 * It runs in the page, so the player secret never leaves the browser. Load web_bot_data.js first,
 * then this file (the dev server does both, see plans1_project/web-recording.md). With the recorder
 * installed the bot's moves are logged like a human's.
 *
 * Add &bot=1 to the seat link to start with the page, or use the console:
 *   __everdellBot.start()   begin playing this seat whenever it is this seat's turn
 *   __everdellBot.stop()    stop (the bot also stops by itself when it meets an input it cannot answer)
 *
 * The web game lists input types, not legal moves, so the bot proposes moves best first and the server
 * refuses illegal ones without changing the game. It pays printed costs only.
 */
(function () {
  if (window.__everdellBot) return;
  const CARDS = window.__everdellCards || {};
  const PAUSE_MS = 1500;
  const RES = ["TWIG", "RESIN", "PEBBLE", "BERRY"];
  // Gains of the places the bot uses; every other place is tried only as a last resort.
  const PLACES = {
    ONE_BERRY: { BERRY: 1 }, ONE_STONE: { PEBBLE: 1 }, THREE_TWIGS: { TWIG: 3 }, TWO_RESIN: { RESIN: 2 },
    ONE_BERRY_AND_ONE_CARD: { BERRY: 1, CARD: 1 }, ONE_RESIN_AND_ONE_CARD: { RESIN: 1, CARD: 1 },
    TWO_TWIGS_AND_ONE_CARD: { TWIG: 2, CARD: 1 }, TWO_CARDS_AND_ONE_VP: { CARD: 2, VP: 1 },
    TWO_BERRY_ONE_CARD: { BERRY: 2, CARD: 1 }, THREE_BERRY: { BERRY: 3 },
    TWO_RESIN_ONE_TWIG: { RESIN: 2, TWIG: 1 }, ONE_TWIG_RESIN_BERRY: { TWIG: 1, RESIN: 1, BERRY: 1 },
    ONE_PEBBLE_THREE_CARD: { PEBBLE: 1, CARD: 3 }, TWO_CARDS_ONE_WILD: { CARD: 2, ANY: 1 }, TWO_WILD: { ANY: 2 },
  };
  const JOURNEY = { JOURNEY_TWO: 2, JOURNEY_THREE: 3, JOURNEY_FOUR: 4, JOURNEY_FIVE: 5 };
  const props = JSON.parse(document.getElementById("__NEXT_DATA__").textContent).props.pageProps;
  if (!props.gameJSON || !props.viewingPlayerJSON) return; // not a seat's game page
  const gameId = props.gameJSON.gameId;
  const me = props.viewingPlayerJSON && props.viewingPlayerJSON.playerId;
  const secret = new URLSearchParams(location.search).get("playerSecret") ||
    props.viewingPlayerJSON.playerSecretUNSAFE || props.playerSecret;
  let running = false;
  let busy = false;
  let lastId = 0;
  let current = null;
  let stateTried = { id: -1, keys: new Set() };

  const cost = (name) => CARDS[name] || { twig: 9, resin: 9, pebble: 9, berry: 9, points: 0, category: "", kind: "" };
  const value = (name) => cost(name).points * 2 + (cost(name).category === "production" ? 2 : 0) - total(cost(name)) * 0.2;
  const total = (c) => c.twig + c.resin + c.pebble + c.berry;
  const stock = (p) => ({ TWIG: p.resources.TWIG, RESIN: p.resources.RESIN, PEBBLE: p.resources.PEBBLE, BERRY: p.resources.BERRY });
  const afford = (name, have) => {
    const c = cost(name);
    return have.TWIG >= c.twig && have.RESIN >= c.resin && have.PEBBLE >= c.pebble && have.BERRY >= c.berry;
  };
  const labelText = (g) => JSON.stringify(g.label || "").toLowerCase();

  async function fetchState() {
    const q = `gameId=${gameId}&playerId=${me}&playerSecret=${secret}&gameStateId=${lastId}`;
    const response = await fetch(`/api/game-updates?${q}`, { cache: "no-cache" });
    if (response.status !== 200) return;
    current = await response.json();
    lastId = current.game.gameState.gameStateId;
  }

  async function send(gameInput) {
    const response = await fetch("/api/game-action", {
      method: "POST", cache: "no-cache", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ gameId, playerId: me, playerSecret: secret, gameInput }),
    });
    const json = await response.json();
    return !!json.success;
  }

  function followUp(input, player) {
    const t = input.inputType;
    const o = Object.assign({}, input.clientOptions);
    const low = labelText(input).includes("discard") || labelText(input).includes("give");
    if (t === "SELECT_CARDS" || t === "DISCARD_CARDS") {
      const options = (input.cardOptions || player.cardsInHand || []).slice();
      options.sort((a, b) => (low || t === "DISCARD_CARDS" ? value(a) - value(b) : value(b) - value(a)));
      const min = input.minToSelect != null ? input.minToSelect : input.minCards;
      const max = input.maxToSelect != null ? input.maxToSelect : input.maxCards;
      const count = low || t === "DISCARD_CARDS" ? min : max;
      const picked = options.slice(0, Math.min(count, options.length));
      if (t === "DISCARD_CARDS") o.cardsToDiscard = picked; else o.selectedCards = picked;
    } else if (t === "SELECT_PLAYED_CARDS") {
      // Options are cards in cities: keep the best ones, or give up the worst when the label takes them away.
      const lose = low || /remove|destroy|ruin/.test(labelText(input));
      const options = (input.cardOptions || []).slice();
      options.sort((a, b) => (lose ? value(a.cardName) - value(b.cardName) : value(b.cardName) - value(a.cardName)));
      const count = lose ? Math.max(input.minToSelect, 1) : input.maxToSelect;
      o.selectedCards = options.slice(0, Math.min(count, options.length));
    } else if (t === "SELECT_CARDS_WITH_SOURCE") {
      o.selectedCards = (input.cardOptions || []).slice(0, input.maxToSelect);
    } else if (t === "SELECT_LOCATION") {
      o.selectedLocation = input.locationOptions[0];
    } else if (t === "SELECT_OPTION_GENERIC") {
      o.selectedOption = input.options[0];
    } else if (t === "SELECT_PLAYER") {
      o.selectedPlayer = input.playerOptions[0];
    } else if (t === "SELECT_WORKER_PLACEMENT") {
      o.selectedOption = input.mustSelectOne ? input.options[0] : null;
    } else if (t === "SELECT_RESOURCES") {
      const have = stock(player);
      const resources = {};
      let left = input.toSpend ? input.minResources : input.maxResources;
      const order = input.toSpend ? RES.slice().sort((a, b) => have[b] - have[a]) : RES.slice().sort((a, b) => have[a] - have[b]);
      for (const r of input.specificResource ? [input.specificResource] : order) {
        const n = input.toSpend ? Math.min(left, have[r]) : left;
        if (n > 0) { resources[r] = n; left -= n; }
        if (left <= 0) break;
      }
      o.resources = resources;
    } else {
      return null;
    }
    return Object.assign({}, input, { clientOptions: o });
  }

  function candidates(game, player, inputs) {
    const types = new Set(inputs.map((i) => i.inputType));
    const have = stock(player);
    const gs = game.gameState;
    const list = [];
    const hand = player.cardsInHand || [];
    const cityNames = Object.keys(player.playedCards || {});
    const free = Math.max(0, player.numWorkers - (player.placedWorkers || []).length);
    if (types.has("PLAY_CARD")) {
      const pools = hand.map((n) => ({ n, source: "HAND" })).concat(gs.meadowCards.map((n, i) => ({ n, source: "MEADOW", i })));
      for (const { n, source, i } of pools) {
        const base = { card: n, source, paymentOptions: { cardToUse: null, cardToDungeon: null, useAssociatedCard: false, resources: {} } };
        if (source === "MEADOW") base.sourceIdx = i;
        const pair = cost(n).pair;
        if (pair && cityNames.includes(pair)) {
          const f = JSON.parse(JSON.stringify(base));
          f.paymentOptions.useAssociatedCard = true;
          f.paymentOptions.resources = { BERRY: 0, TWIG: 0, RESIN: 0, PEBBLE: 0 };
          list.push({ score: 30 + value(n), input: { inputType: "PLAY_CARD", clientOptions: f } });
        }
        if (afford(n, have)) {
          const c = cost(n);
          base.paymentOptions.resources = { BERRY: c.berry, TWIG: c.twig, RESIN: c.resin, PEBBLE: c.pebble };
          list.push({ score: 10 + value(n) + (source === "MEADOW" ? 0.5 : 0), input: { inputType: "PLAY_CARD", clientOptions: base } });
        }
      }
    }
    if (types.has("CLAIM_EVENT")) {
      for (const e of Object.keys(gs.eventsMap)) {
        if (!gs.eventsMap[e]) list.push({ score: 25, input: { inputType: "CLAIM_EVENT", clientOptions: { event: e } } });
      }
    }
    if (types.has("PLACE_WORKER") && free > 0) {
      let want = { TWIG: 0, RESIN: 0, PEBBLE: 0, BERRY: 0 };
      const best = hand.concat(gs.meadowCards).sort((a, b) => value(b) - value(a)).find((n) => !afford(n, have));
      if (best) for (const r of RES) want[r] = Math.max(0, cost(best)[r.toLowerCase()] - have[r]);
      for (const [loc, users] of Object.entries(gs.locationsMap)) {
        const gain = PLACES[loc];
        let score = -5;
        if (gain) {
          score = 1;
          for (const r of RES) score += Math.min(gain[r] || 0, want[r]) * 2 + (gain[r] || 0) * 0.5;
          score += (gain.CARD || 0) * (hand.length < 6 ? 1.5 : 0.2) + (gain.VP || 0) * 1.5 + (gain.ANY || 0);
        } else if (JOURNEY[loc] && player.currentSeason === "Autumn" && hand.length >= JOURNEY[loc] + 3) {
          score = JOURNEY[loc] * 1.2;
        }
        list.push({ score: score + Math.random() * 0.3, input: { inputType: "PLACE_WORKER", clientOptions: { location: loc } } });
      }
    }
    if (types.has("PREPARE_FOR_SEASON")) {
      list.push({ score: free === 0 ? 40 : -10, input: { inputType: "PREPARE_FOR_SEASON" } });
    }
    if (types.has("GAME_END")) list.push({ score: -20, input: { inputType: "GAME_END" } }); // nothing else left
    return list.sort((a, b) => b.score - a.score);
  }

  async function step() {
    if (!running || busy) return;
    busy = true;
    try {
      await fetchState();
      if (!current) return;
      const game = current.game;
      const gs = game.gameState;
      if (gs.activePlayerId !== me || gs.gameStateId === undefined) return;
      const inputs = current.gameInputs || [];
      if (!inputs.length) return;
      const player = Object.assign({}, current.viewingPlayer);
      const mine = gs.players.find((p) => p.playerId === me);
      player.resources = mine.resources; player.numWorkers = mine.numWorkers;
      player.placedWorkers = mine.placedWorkers; player.playedCards = mine.playedCards;
      player.currentSeason = mine.currentSeason;
      if (stateTried.id !== gs.gameStateId) stateTried = { id: gs.gameStateId, keys: new Set() };
      const multi = inputs.find((i) => !["PLACE_WORKER", "PLAY_CARD", "CLAIM_EVENT", "PREPARE_FOR_SEASON", "VISIT_DESTINATION_CARD", "GAME_END"].includes(i.inputType));
      if (multi) {
        const answer = followUp(multi, player);
        if (!answer) { console.warn("Everdell bot: cannot answer", multi.inputType, "- stopping"); running = false; return; }
        const key = JSON.stringify(answer);
        if (stateTried.keys.has(key)) { console.warn("Everdell bot: the server refused its answer to", multi.inputType, "- stopping"); running = false; return; }
        stateTried.keys.add(key);
        if (await send(answer)) lastId = 0;
        return;
      }
      for (const c of candidates(game, player, inputs)) {
        const key = JSON.stringify(c.input);
        if (stateTried.keys.has(key)) continue;
        stateTried.keys.add(key);
        if (await send(c.input)) { lastId = 0; console.log("Everdell bot played", c.input.inputType, JSON.stringify(c.input.clientOptions || "")); return; }
      }
      console.warn("Everdell bot: no move was accepted at state", gs.gameStateId, "- stopping");
      running = false;
    } catch (e) {
      console.warn("Everdell bot error", e);
    } finally {
      busy = false;
    }
  }

  setInterval(step, PAUSE_MS);
  window.__everdellBot = {
    start() { running = true; console.log("Everdell bot started for", me); },
    stop() { running = false; console.log("Everdell bot stopped"); },
  };
  const button = document.createElement("button");
  button.style.cssText = "position:fixed;right:12px;bottom:12px;z-index:9999;padding:8px 14px;font-size:15px";
  const paint = () => { button.textContent = running ? "Bot is playing this seat (stop)" : "Let the bot play this seat"; };
  button.onclick = () => { running = !running; paint(); };
  setInterval(paint, 1000);
  paint();
  document.body.appendChild(button);
  // A seat link ending in &bot=1 starts the bot with the page.
  if (new URLSearchParams(location.search).get("bot") === "1") window.__everdellBot.start();
  else console.log("Everdell bot loaded: run __everdellBot.start() in the bot's seat tab");
})();
