/*
 * Records a game played in the forked web Everdell so it can be imported (src/game/webimport.py).
 *
 * Use: either let the dev server load it (copy this file to public/web_recorder.js in the web game and
 * add a script tag for it to pages/_document.tsx, after NextScript), or paste the whole file into the
 * browser console before taking any action. With the script tag it records every page automatically.
 * When the game is over, run  __everdellDownload()  in the console to save the log file.
 *
 * It logs, with every player secret removed:
 *   initial  the game and viewing-player state the page was first loaded with
 *   load     the same, when the page is reloaded or you switch back to a seat
 *   update   each /api/game-updates response that changed the state (public game state, your private hand, legal inputs); the page state has keys gameJSON, viewingPlayerJSON, gameInputs
 *   action   each game input the server accepted, in order, with the time
 * The log is also kept in localStorage under "everdellLog:<player id>" (one key per seat, so two tabs
 * never overwrite each other) in case the tab is closed. Repeated polls of an unchanged state are skipped.
 */
(function () {
  if (window.__everdellRecorder) {
    console.log("Everdell recorder already installed");
    return;
  }
  const SECRET_KEYS = new Set(["playerSecret", "playerSecretUNSAFE"]);
  const log = [];
  let storageKey = "everdellLog";
  let lastStateId = null;

  function clean(value) {
    if (Array.isArray(value)) return value.map(clean);
    if (value && typeof value === "object") {
      const out = {};
      for (const key of Object.keys(value)) {
        if (!SECRET_KEYS.has(key)) out[key] = clean(value[key]);
      }
      return out;
    }
    return value;
  }

  function add(kind, body) {
    log.push({ kind, t: Date.now(), ...clean(body) });
    try {
      localStorage.setItem(storageKey, JSON.stringify(log));
    } catch (e) {
      /* storage full: the in-memory log is still complete */
    }
  }

  function pageProps() {
    const node = document.getElementById("__NEXT_DATA__");
    if (!node) return null;
    try {
      return JSON.parse(node.textContent).props.pageProps;
    } catch (e) {
      return null;
    }
  }

  const props = pageProps();
  if (props) {
    const viewer = props.viewingPlayerJSON && props.viewingPlayerJSON.playerId;
    const gameId = props.gameJSON && props.gameJSON.gameId;
    storageKey = "everdellLog:" + (viewer || "spectator") + ":" + gameId;
    // A reload keeps what was logged before it: the saved log is loaded first.
    let saved = [];
    try {
      saved = JSON.parse(localStorage.getItem(storageKey) || "[]");
    } catch (e) {
      saved = [];
    }
    log.push(...saved);
    lastStateId = props.gameJSON && props.gameJSON.gameState && props.gameJSON.gameState.gameStateId;
    add(saved.length ? "load" : "initial", { pageProps: props });
  } else {
    console.warn("Everdell recorder: no initial page state found; the first state will be missing");
  }

  const originalFetch = window.fetch.bind(window);
  window.fetch = async function (input, init) {
    const url = typeof input === "string" ? input : input.url;
    let sent = null;
    if (url.includes("/api/game-action") && init && init.body) {
      try {
        const body = JSON.parse(init.body);
        sent = { gameId: body.gameId, gameInput: body.gameInput };
      } catch (e) {
        console.warn("Everdell recorder: could not read an action body", e);
      }
    }
    const response = await originalFetch(input, init);
    // Only actions the server accepted are logged; refused ones change nothing.
    if (sent && response.status === 200) add("action", sent);
    if (url.includes("/api/game-updates") && response.status === 200) {
      response.clone().json().then(
        (json) => {
          const game = json.game || json.gameJSON;
          const id = game && game.gameState && game.gameState.gameStateId;
          if (id !== lastStateId) {
            lastStateId = id;
            add("update", { response: json });
          }
        },
        () => {}
      );
    }
    return response;
  };

  window.__everdellRecorder = { log };
  window.__everdellDownload = function () {
    const blob = new Blob([JSON.stringify(log)], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "everdell-game-" + new Date().toISOString().replace(/[:.]/g, "-") + ".json";
    link.click();
    console.log("Saved " + log.length + " entries");
  };
  console.log("Everdell recorder installed: play, then run __everdellDownload()");
})();
