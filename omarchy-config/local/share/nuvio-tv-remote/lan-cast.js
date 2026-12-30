(function () {
  "use strict";
  var HOST_URL = "http://192.168.8.102:11479/next";
  var POLL_MS = 1500;
  var lastCmdId = null;
  var inFlight = false;
  var activeRunId = 0;

  function pressEnter() {
    var types = ["keydown", "keyup"];
    for (var i = 0; i < types.length; i++) {
      var ev;
      try {
        ev = new KeyboardEvent(types[i], {
          key: "Enter",
          code: "Enter",
          keyCode: 13,
          which: 13,
          bubbles: true,
          cancelable: true
        });
      } catch (_) {
        ev = document.createEvent("Event");
        ev.initEvent(types[i], true, true);
      }
      try {
        Object.defineProperty(ev, "keyCode", { value: 13 });
        Object.defineProperty(ev, "which", { value: 13 });
      } catch (_) {}
      document.dispatchEvent(ev);
    }
  }

  function triggerAutoPlay(runId) {
    // 1. Wait specifically for the Detail screen's primary Play/Resume button
    var detailAttempts = 0;
    var detailTimer = setInterval(function () {
      if (runId !== activeRunId) {
        clearInterval(detailTimer);
        return;
      }
      detailAttempts++;
      var playBtn = document.querySelector(".series-primary-btn.focused") || document.querySelector(".series-primary-btn");
      if (playBtn) {
        clearInterval(detailTimer);
        setTimeout(function () {
          if (runId !== activeRunId) return;
          pressEnter();
          // 2. Wait for stream/torrent list to load, then press Enter to play top stream
          var streamAttempts = 0;
          var streamTimer = setInterval(function () {
            if (runId !== activeRunId) {
              clearInterval(streamTimer);
              return;
            }
            streamAttempts++;
            var streamItem = document.querySelector(".stream-route-card, .series-stream-card, .player-episode-stream-card");
            if (streamItem) {
              clearInterval(streamTimer);
              setTimeout(function () {
                if (runId !== activeRunId) return;
                pressEnter();
              }, 500);
              return;
            }
            if (streamAttempts >= 45) {
              clearInterval(streamTimer);
            }
          }, 400);
        }, 450);
        return;
      }
      if (detailAttempts >= 35) {
        clearInterval(detailTimer);
      }
    }, 350);
  }

  function handleCommand(cmd) {
    if (!cmd || !cmd.url || cmd.id === lastCmdId) return;
    lastCmdId = cmd.id || String(Date.now());
    activeRunId++;
    var myRun = activeRunId;

    window.__NUVIO_LAN_URL__ = String(cmd.url);
    try {
      window.dispatchEvent(new Event("appcontrol"));
    } catch (_) {
      try {
        var ev = document.createEvent("Event");
        ev.initEvent("appcontrol", false, false);
        window.dispatchEvent(ev);
      } catch (__) {}
    }

    setTimeout(function () {
      if (activeRunId === myRun) {
        window.__NUVIO_LAN_URL__ = null;
      }
    }, 5000);

    if (cmd.autoPlay) {
      setTimeout(function () {
        if (activeRunId === myRun) {
          triggerAutoPlay(myRun);
        }
      }, 900);
    }
  }

  function pollOnce() {
    if (inFlight) return;
    inFlight = true;
    try {
      var xhr = new XMLHttpRequest();
      xhr.open("GET", HOST_URL + "?t=" + Date.now(), true);
      xhr.timeout = 1200;
      xhr.onreadystatechange = function () {
        if (xhr.readyState !== 4) return;
        inFlight = false;
        if (xhr.status === 200 && xhr.responseText) {
          try {
            var data = JSON.parse(xhr.responseText);
            if (data && data.url) {
              handleCommand(data);
            }
          } catch (_) {}
        }
      };
      xhr.ontimeout = function () { inFlight = false; };
      xhr.onerror = function () { inFlight = false; };
      xhr.send();
    } catch (_) {
      inFlight = false;
    }
  }

  setInterval(pollOnce, POLL_MS);
  setTimeout(pollOnce, 600);
})();
