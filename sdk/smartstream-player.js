/**
 * SmartStream player overlay: "Skip intro", "Skip credits" and "Next episode" UI.
 *
 * The SDK never sees an API key. Your backend fetches the markers with its secret key
 * (GET /api/v1/videos/{video_id}/markers) and hands the JSON to the page:
 *
 *   const player = new SmartStreamPlayer(videoElement, markers, { onNextEpisode: () => playNext() });
 *   // later: player.destroy();
 */
class SmartStreamPlayer {
  constructor(video, markers, { onNextEpisode = () => {}, countdownSeconds = 5 } = {}) {
    if (!(video instanceof HTMLVideoElement)) throw new TypeError("SmartStreamPlayer: a <video> element is required.");
    this.video = video;
    this.markers = markers?.timestamps ?? {};
    this.nextTrigger = markers?.next_episode_trigger ?? 0;
    this.onNextEpisode = onNextEpisode;
    this.countdownSeconds = countdownSeconds;
    this.nodes = {};
    this.timer = null;
    this.dismissedNext = false;

    const container = video.parentElement;
    if (getComputedStyle(container).position === "static") container.style.position = "relative";
    this.container = container;
    this.onTimeUpdate = () => this.render(video.currentTime);
    video.addEventListener("timeupdate", this.onTimeUpdate);
  }

  render(t) {
    const inside = (m) => m?.available && t >= m.start && t < m.end;
    this.toggle("intro", inside(this.markers.skip_intro), () => this.skipButton(this.markers.skip_intro, "10%"));
    // Credits button and next-episode card would overlap: the card wins once it is due.
    const nextDue = this.nextTrigger > 0 && t >= this.nextTrigger && !this.dismissedNext;
    this.toggle("credits", inside(this.markers.skip_credits) && !nextDue, () =>
      this.skipButton(this.markers.skip_credits, "15%"),
    );
    this.toggle("next", nextDue, () => this.nextCard());
  }

  toggle(key, visible, build) {
    if (visible && !this.nodes[key]) {
      this.nodes[key] = build();
      this.container.appendChild(this.nodes[key]);
    } else if (!visible && this.nodes[key]) {
      this.remove(key);
    }
  }

  remove(key) {
    this.nodes[key]?.remove();
    delete this.nodes[key];
    if (key === "next" && this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }

  skipButton(marker, bottom) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = marker.label; // textContent: labels are never parsed as HTML
    Object.assign(btn.style, {
      position: "absolute", bottom, right: "5%", padding: "10px 20px", zIndex: "10", cursor: "pointer",
      background: "rgba(0,0,0,.7)", color: "#fff", border: "1px solid rgba(255,255,255,.4)", borderRadius: "4px",
      font: "16px sans-serif",
    });
    btn.addEventListener("click", () => {
      this.video.currentTime = marker.end;
    });
    return btn;
  }

  nextCard() {
    const card = document.createElement("div");
    Object.assign(card.style, {
      position: "absolute", bottom: "25%", right: "5%", padding: "15px 25px", zIndex: "10", display: "flex",
      flexDirection: "column", gap: "10px", alignItems: "center", background: "rgba(0,0,0,.85)", color: "#fff",
      borderRadius: "8px", font: "18px sans-serif",
    });
    const text = document.createElement("span");
    let remaining = this.countdownSeconds;
    text.textContent = `Épisode suivant dans ${remaining}…`;
    const play = document.createElement("button");
    play.type = "button";
    play.textContent = "Lancer maintenant";
    play.addEventListener("click", () => this.next());
    card.append(text, play);

    this.timer = setInterval(() => {
      remaining -= 1;
      if (remaining <= 0) this.next();
      else text.textContent = `Épisode suivant dans ${remaining}…`;
    }, 1000);
    return card;
  }

  next() {
    this.dismissedNext = true;
    this.remove("next");
    this.onNextEpisode();
  }

  destroy() {
    this.video.removeEventListener("timeupdate", this.onTimeUpdate);
    Object.keys(this.nodes).forEach((key) => this.remove(key));
  }
}

if (typeof module !== "undefined") module.exports = { SmartStreamPlayer };
