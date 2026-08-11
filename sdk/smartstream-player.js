class SmartStreamSDK {
  constructor(apiKey, videoElementId, videoId, apiUrl) {
    this.apiKey = apiKey;
    this.videoElementId = videoElementId;
    this.videoId = videoId;
    this.apiUrl = apiUrl;
    
    this.videoElement = document.getElementById(this.videoElementId);
    if (!this.videoElement) {
      console.error("SmartStreamSDK: Video element not found.");
    }
    
    this.skipIntroButton = null;
    this.skipCreditsButton = null;
    this.nextEpisodeEncart = null;
    this.countdownInterval = null;
    
    this.onNextEpisode = () => {
      console.log("SmartStreamSDK: Transitioning to next episode.");
    };
  }

  async init() {
    try {
      const response = await fetch(this.apiUrl, {
        method: "GET",
        headers: {
          "X-API-Key": this.apiKey,
          "Content-Type": "application/json"
        }
      });
      
      if (!response.ok) {
        throw new Error("Failed to fetch video data");
      }
      
      const data = await response.json();
      return data;
    } catch (error) {
      console.error("SmartStreamSDK Init Error:", error);
      throw error;
    }
  }

  attachTimeUpdate(skipData) {
    if (!this.videoElement || !skipData || !skipData.timestamps) {
      return;
    }
    
    const { skip_intro, skip_credits } = skipData.timestamps;
    const nextEpisodeTrigger = skipData.next_episode_trigger;
    
    const container = this.videoElement.parentElement;
    if (getComputedStyle(container).position === "static") {
      container.style.position = "relative";
    }
    
    this.videoElement.addEventListener("timeupdate", () => {
      const currentTime = this.videoElement.currentTime;
      
      // 1. Skip Intro Logic
      if (skip_intro && skip_intro.available && currentTime >= skip_intro.start && currentTime < skip_intro.end) {
        this.showSkipButton('skipIntro', skip_intro.label, skip_intro.end, "10%");
      } else {
        this.hideElement('skipIntroButton');
      }
      
      // 2. Skip Credits Logic (Optional, but good UX)
      if (skip_credits && skip_credits.available && currentTime >= skip_credits.start && currentTime < skip_credits.end) {
        this.showSkipButton('skipCredits', skip_credits.label, skip_credits.end, "15%");
      } else {
        this.hideElement('skipCreditsButton');
      }
      
      // 3. Next Episode Logic
      if (nextEpisodeTrigger && nextEpisodeTrigger > 0 && currentTime >= nextEpisodeTrigger) {
        this.showNextEpisodeEncart();
      } else {
        this.hideNextEpisodeEncart();
      }
    });
  }

  showSkipButton(type, label, skipToTime, bottomPos) {
    const btnKey = type + 'Button';
    if (this[btnKey]) return;
    
    const container = this.videoElement.parentElement;

    const btn = document.createElement("div");
    btn.className = "smartstream-skip-btn";
    btn.textContent = label;
    btn.style.position = "absolute";
    btn.style.bottom = bottomPos;
    btn.style.right = "5%";
    btn.style.padding = "10px 20px";
    btn.style.backgroundColor = "rgba(0, 0, 0, 0.7)";
    btn.style.color = "#fff";
    btn.style.border = "1px solid rgba(255, 255, 255, 0.4)";
    btn.style.borderRadius = "4px";
    btn.style.fontFamily = "sans-serif";
    btn.style.fontSize = "16px";
    btn.style.cursor = "pointer";
    btn.style.zIndex = "10";
    btn.style.transition = "background-color 0.2s";
    
    btn.addEventListener("mouseenter", () => btn.style.backgroundColor = "rgba(255, 255, 255, 0.9)");
    btn.addEventListener("mouseenter", () => btn.style.color = "#000");
    btn.addEventListener("mouseleave", () => btn.style.backgroundColor = "rgba(0, 0, 0, 0.7)");
    btn.addEventListener("mouseleave", () => btn.style.color = "#fff");
    
    btn.addEventListener("click", () => {
      this.videoElement.currentTime = skipToTime;
      this.hideElement(btnKey);
    });
    
    container.appendChild(btn);
    this[btnKey] = btn;
  }
  
  showNextEpisodeEncart() {
    if (this.nextEpisodeEncart) return;
    
    const container = this.videoElement.parentElement;
    
    const encart = document.createElement("div");
    encart.className = "smartstream-next-episode";
    encart.style.position = "absolute";
    encart.style.bottom = "25%";
    encart.style.right = "5%";
    encart.style.padding = "15px 25px";
    encart.style.backgroundColor = "rgba(0, 0, 0, 0.85)";
    encart.style.color = "#fff";
    encart.style.borderRadius = "8px";
    encart.style.fontFamily = "sans-serif";
    encart.style.fontSize = "18px";
    encart.style.zIndex = "10";
    encart.style.display = "flex";
    encart.style.flexDirection = "column";
    encart.style.alignItems = "center";
    encart.style.gap = "10px";
    
    const textNode = document.createElement("span");
    textNode.innerHTML = `Épisode suivant dans <span>5</span>...`;
    
    const actionBtn = document.createElement("button");
    actionBtn.textContent = "Lancer maintenant";
    actionBtn.style.padding = "8px 16px";
    actionBtn.style.border = "none";
    actionBtn.style.borderRadius = "4px";
    actionBtn.style.backgroundColor = "#E50914";
    actionBtn.style.color = "#fff";
    actionBtn.style.fontWeight = "bold";
    actionBtn.style.cursor = "pointer";
    
    actionBtn.addEventListener("click", () => {
      this.triggerNextEpisode();
    });
    
    encart.appendChild(textNode);
    encart.appendChild(actionBtn);
    container.appendChild(encart);
    this.nextEpisodeEncart = encart;
    
    let countdown = 5;
    const spanNode = textNode.querySelector("span");
    
    this.countdownInterval = setInterval(() => {
      countdown -= 1;
      if (countdown > 0) {
        spanNode.textContent = countdown;
      } else {
        this.triggerNextEpisode();
      }
    }, 1000);
  }
  
  triggerNextEpisode() {
    this.hideNextEpisodeEncart();
    if (typeof this.onNextEpisode === 'function') {
      this.onNextEpisode();
    }
  }

  hideElement(elementKey) {
    const el = this[elementKey];
    if (el && el.parentElement) {
      el.parentElement.removeChild(el);
      this[elementKey] = null;
    }
  }
  
  hideNextEpisodeEncart() {
    if (this.countdownInterval) {
      clearInterval(this.countdownInterval);
      this.countdownInterval = null;
    }
    this.hideElement('nextEpisodeEncart');
  }
  
  destroy() {
    // Memory leak prevention when unmounting player
    this.hideElement('skipIntroButton');
    this.hideElement('skipCreditsButton');
    this.hideNextEpisodeEncart();
    // In a real framework context, we should also removeEventListener,
    // but timeupdate is tied to video element which is generally destroyed.
  }
}
