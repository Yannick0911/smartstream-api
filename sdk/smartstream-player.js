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
    
    this.skipButton = null;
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
    if (!this.videoElement || !skipData || !skipData.playback_features) {
      return;
    }
    
    const intro = skipData.playback_features.skip_markers?.intro;
    
    this.videoElement.addEventListener("timeupdate", () => {
      const currentTime = this.videoElement.currentTime;
      
      if (intro && currentTime >= intro.start && currentTime < intro.end) {
        this.showSkipButton(intro.end);
      } else {
        this.hideSkipButton();
      }
    });
  }

  showSkipButton(skipToTime) {
    if (this.skipButton) return;
    
    const container = this.videoElement.parentElement;
    if (getComputedStyle(container).position === "static") {
      container.style.position = "relative";
    }

    this.skipButton = document.createElement("button");
    this.skipButton.textContent = "Skip Intro";
    this.skipButton.style.position = "absolute";
    this.skipButton.style.bottom = "10%";
    this.skipButton.style.right = "5%";
    this.skipButton.style.padding = "8px 16px";
    this.skipButton.style.backgroundColor = "rgba(0, 0, 0, 0.8)";
    this.skipButton.style.color = "#ffffff";
    this.skipButton.style.border = "1px solid #333333";
    this.skipButton.style.borderRadius = "4px";
    this.skipButton.style.fontFamily = "sans-serif";
    this.skipButton.style.fontSize = "14px";
    this.skipButton.style.cursor = "pointer";
    this.skipButton.style.zIndex = "10";
    
    this.skipButton.addEventListener("click", () => {
      this.videoElement.currentTime = skipToTime;
      this.hideSkipButton();
    });
    
    container.appendChild(this.skipButton);
  }
  
  hideSkipButton() {
    if (this.skipButton && this.skipButton.parentElement) {
      this.skipButton.parentElement.removeChild(this.skipButton);
      this.skipButton = null;
    }
  }
}
