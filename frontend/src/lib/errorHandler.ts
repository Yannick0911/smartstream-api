import { toast } from "sonner";

/**
 * Handle API errors safely and uniformly.
 */
export function handleApiError(error: unknown) {
  if (error instanceof Error) {
    toast.error(error.message);
  } else {
    toast.error("An unexpected error occurred");
  }
}
