const API_BASE_URL = "http://localhost:8000/api/v1";

/**
 * Mocks generating an API key
 */
export async function generateApiKey(): Promise<string> {
  // Simulate network request
  await new Promise(resolve => setTimeout(resolve, 500));
  return "sk_test_" + Math.random().toString(36).substring(2, 15);
}

/**
 * Submits a video URL for analysis
 */
export async function submitVideoForAnalysis(videoUrl: string, apiKey: string): Promise<any> {
  const response = await fetch(`${API_BASE_URL}/analyze`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": apiKey
    },
    body: JSON.stringify({ video_url: videoUrl, video_id: `vid_${Date.now()}` })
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
