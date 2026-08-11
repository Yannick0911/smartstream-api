const API_BASE_URL = "http://localhost:8000/api/v1";

/**
 * Mocks generating an API key
 */
export async function generateApiKey(): Promise<string> {
  const response = await fetch(`${API_BASE_URL}/clients/register`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    }
  });

  if (!response.ok) {
    throw new Error("Failed to generate API key");
  }

  const data = await response.json();
  return data.api_key;
}

/**
 * Updates the webhook URL for a given API key
 */
export async function updateWebhook(apiKey: string, webhookUrl: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/clients/webhook`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": apiKey
    },
    body: JSON.stringify({ webhook_url: webhookUrl })
  });

  if (!response.ok) {
    let errorMessage = "Failed to update webhook";
    try {
      const errorData = await response.json();
      errorMessage = errorData.error || errorData.detail || errorMessage;
    } catch {
      // Ignore
    }
    throw new Error(errorMessage);
  }
}

/**
 * Creates a checkout session for a given plan
 */
export async function createCheckoutSession(apiKey: string, planId: string): Promise<string> {
  const response = await fetch(`${API_BASE_URL}/billing/checkout`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": apiKey
    },
    body: JSON.stringify({ plan_id: planId })
  });

  if (!response.ok) {
    throw new Error("Failed to create checkout session");
  }

  const data = await response.json();
  return data.checkout_url;
}

/**
 * Submits a video URL for analysis
 */
export async function submitVideoForAnalysis(videoUrl: string, apiKey: string, previousVideoUrl?: string): Promise<any> {
  const body: any = { video_url: videoUrl, video_id: `vid_${Date.now()}` };
  if (previousVideoUrl) {
    body.previous_video_url = previousVideoUrl;
  }

  const response = await fetch(`${API_BASE_URL}/analyze`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": apiKey
    },
    body: JSON.stringify(body)
  });

  if (!response.ok) {
    let errorMessage = "Failed to submit video";
    try {
      const errorData = await response.json();
      errorMessage = errorData.error || errorData.detail || errorMessage;
    } catch {
      // Ignore JSON parse error if response is not JSON
    }
    throw new Error(errorMessage);
  }

  return response.json();
}

/**
 * Queries the status/result of an analysis task
 */
export async function checkTaskStatus(taskId: string, apiKey?: string): Promise<any> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json"
  };
  if (apiKey) {
    headers["X-API-Key"] = apiKey;
  }

  const response = await fetch(`${API_BASE_URL}/analyze/${taskId}`, {
    method: "GET",
    headers
  });

  if (!response.ok) {
    throw new Error("Failed to fetch task result");
  }

  return response.json();
}
